"""Ciclo de uma ordem: proposta (do plano ou à mão) → rascunho editável → confirmação na tela → envio → execução.

Execução real entra em Compras (plano × comprado) e, para o que tem cotação na B3 ou é cripto, no livro (ledger).
Simulação nunca toca na carteira.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from analyzer.execution import guard, pix, registry, store
from analyzer.execution.base import OPEN, BrokerError, Fill
from analyzer.execution.money import fmt, to_float, to_minor

log = logging.getLogger(__name__)
TZ = ZoneInfo("America/Sao_Paulo")
MANUAL_CLASSES = {"reserva", "selic", "ipca", "pre", "pgbl"}
LEDGER_KIND = {"acoes": "acao", "fiis": "fii", "exterior": "etf"}


class Blocked(Exception):
    """A ordem não pode sair agora; o texto vai para a tela."""


class NeedsDeposit(Exception):
    def __init__(self, missing_minor: int, deposit: dict):
        super().__init__(f"falta {fmt(missing_minor)} na corretora")
        self.missing_minor, self.deposit = missing_minor, deposit


def today() -> date:
    return datetime.now(TZ).date()


def context(order: dict) -> guard.Context:
    cfg = store.settings()
    return guard.Context(limits=cfg["limits"], real_routes=cfg["real_routes"], allowed_symbols=cfg["allowed_symbols"],
                         spent_today_minor=store.spent_today(order["currency"], order.get("id")),
                         paused=store.paused())


def default_mode(route: str) -> str:
    return "real" if route in store.settings()["real_routes"] else "simulacao"


def default_account(route: str) -> int | None:
    if route == "cripto":
        from analyzer.dca import store as dca_store

        accounts = dca_store.accounts()
        return accounts[0]["id"] if accounts else None
    if route in ("mt5", "ibkr"):
        conns = [c for c in store.connections() if c["kind"] == route]
        return conns[0]["id"] if conns else None
    return None


# ---------------------------------------------------------------- proposta a partir do plano do mês

def route_for(item: dict) -> tuple[str, str, str]:
    """(rota, símbolo, moeda) de um item da lista do aporte (planner/action_plan.shopping_list)."""
    from analyzer.portfolio.purchases import key

    cls, name = item["asset_class"], item["name"]
    if cls in MANUAL_CLASSES:
        return "manual", name, "BRL"
    if cls == "cripto":
        return "cripto", f"{name.split()[0].upper()}/BRL", "BRL"
    if cls == "exterior" and "exterior" in name.lower() and "corretora" in name.lower():
        return "ibkr", name.split()[0].upper(), "USD"  # "VT (ações do mundo todo), em corretora no exterior"
    return "mt5", key(name), "BRL"


def draft_from_item(item: dict, snapshot_id: int | None) -> tuple[dict | None, str | None]:
    """Rascunho para um item do plano, ou (None, motivo)."""
    route, symbol, currency = route_for(item)
    planned = to_minor(item["amount"])
    values = {"route": route, "symbol": symbol, "currency": currency, "asset_class": item["asset_class"],
              "side": "compra", "planned_minor": planned, "snapshot_id": snapshot_id,
              "account_id": default_account(route), "mode": default_mode(route) if route != "manual" else "simulacao",
              "note": item.get("note") or None}
    if route in ("manual", "cripto"):
        values["amount_minor"] = planned
    elif route == "mt5":
        quantity, price = item.get("quantity"), item.get("price")
        if not price:
            return None, "sem cotação de referência: crie a ordem à mão"
        if not quantity:
            return None, f"o valor ({fmt(planned)}) não compra uma unidade a {fmt(to_minor(price))}"
        values.update(quantity=Decimal(int(quantity)), limit_price_minor=to_minor(price))
        values["amount_minor"] = guard.amount_of(values)
    else:  # ibkr: quantidade e preço em US$ ficam para a pessoa preencher no rascunho
        values["note"] = f"O plano pede {fmt(planned)}. Preencha quantidade e preço-limite em US$."
    return values, None


def propose_from_plan() -> dict:
    from analyzer.portfolio import purchases

    snap = purchases.latest_snapshot()
    if not snap:
        raise Blocked("salve um plano do mês no Plano de Ação antes de gerar as ordens")
    existing = store.open_for_snapshot(snap["id"])
    created, skipped = [], []
    for item in snap["monthly"]:
        values, why = draft_from_item(item, snap["id"])
        if values and values["symbol"] in existing:
            why = "já tem ordem deste plano"
        if why:
            skipped.append({"name": item["name"], "reason": why})
            continue
        created.append(store.create(values))
        existing.add(values["symbol"])
    return {"snapshot_id": snap["id"], "created": created, "skipped": skipped}


def create(values: dict) -> dict:
    values = {**values}
    values.setdefault("account_id", default_account(values["route"]))
    values.setdefault("mode", default_mode(values["route"]) if values["route"] != "manual" else "simulacao")
    if values.get("quantity") is not None and values.get("limit_price_minor"):
        values["amount_minor"] = guard.amount_of(values)
    return store.create(values)


def edit(order_id: int, values: dict) -> dict:
    current = store.order(order_id)
    if not current:
        raise KeyError(order_id)
    merged = {**current, **values}
    if merged.get("quantity") is not None and merged.get("limit_price_minor"):
        values["amount_minor"] = guard.amount_of(merged)
    out = store.update_draft(order_id, values)
    if out is None:
        raise Blocked("só dá para mudar uma ordem que ainda é rascunho")
    return out


# ---------------------------------------------------------------- confirmação e envio

def deposit_info(route: str, account_id: int | None, amount_minor: int, currency: str = "BRL") -> dict:
    """Como pôr o dinheiro que falta na corretora. O app só mostra: o Pix é feito e confirmado no app do banco."""
    cfg = store.settings()["deposit"].get(f"{route}:{account_id}") or {}
    out = {"missing_minor": amount_minor, "currency": currency, "pix_code": None, "instructions": cfg.get("note") or ""}
    if currency != "BRL":
        out["instructions"] = out["instructions"] or "Envie dólares pela remessa da corretora (câmbio e IOF fora do app)."
        return out
    if cfg.get("pix_key"):
        out["pix_code"] = pix.brcode(cfg["pix_key"], amount_minor, cfg.get("name") or "CORRETORA",
                                     cfg.get("city") or "SAO PAULO")
    elif not out["instructions"]:
        out["instructions"] = ("Faça um Pix da sua conta (mesmo CPF) para a conta na corretora. Cadastre a chave Pix "
                               "dela em Ajustes → Ordens para o app montar o código com o valor.")
    return out


def _close(broker) -> None:
    if hasattr(broker, "close"):
        try:
            broker.close()
        except Exception:
            pass


def confirm(order_id: int, echo: dict) -> dict:
    o = store.order(order_id)
    if not o:
        raise KeyError(order_id)
    if o["status"] != "rascunho":
        raise Blocked("esta ordem já foi confirmada ou descartada")
    amount = guard.amount_of(o)
    o["amount_minor"] = amount
    if not guard.echo_matches(o, echo):
        raise Blocked("a ordem mudou desde que a tela abriu: confira os dados de novo")
    if why := guard.check(o, context(o)):
        store.event(order_id, "bloqueada", {"motivo": why})
        raise Blocked(why)
    try:
        broker = registry.for_order(o)
    except BrokerError as exc:
        raise Blocked(str(exc)) from exc
    try:
        if o["mode"] == "real" and o["side"] == "compra":
            try:
                cash = broker.cash_minor(o["currency"])
            except BrokerError as exc:
                raise Blocked(f"não deu para ler o saldo: {exc}") from exc
            if cash is not None and cash < amount:
                info = deposit_info(o["route"], o.get("account_id"), amount - cash, o["currency"])
                store.event(order_id, "aporte_pedido", {"falta_minor": amount - cash})
                raise NeedsDeposit(amount - cash, info)
        if not store.claim(order_id):
            raise Blocked("esta ordem já foi confirmada")
        store.finish(order_id, amount_minor=amount)
        store.event(order_id, "confirmada", {"modo": o["mode"], "valor_minor": amount})
        try:
            fill = broker.place(o)
        except BrokerError as exc:
            store.event(order_id, "erro", {"mensagem": str(exc)})
            return store.finish(order_id, status="erro", message=str(exc)[:500])
        except Exception as exc:  # resposta perdida: a sincronização procura pelo id do app
            log.exception("envio da ordem %s falhou", order_id)
            msg = f"sem resposta da corretora ({exc}); confira lá e use Atualizar"
            store.event(order_id, "erro", {"mensagem": msg})
            return store.finish(order_id, status="erro", message=msg[:500])
        return apply(store.order(order_id), fill)
    finally:
        _close(broker)


def apply(o: dict, fill: Fill) -> dict:
    out = store.finish(o["id"], status=fill.status, broker_ref=fill.broker_ref or o.get("broker_ref"),
                       filled_qty=fill.filled_qty, avg_price_minor=fill.avg_price_minor, fee_minor=fill.fee_minor,
                       message=fill.message[:500] if fill.message else None)
    if fill.status != o["status"]:
        store.event(o["id"], fill.status, {"mensagem": fill.message, "ref": fill.broker_ref})
    if fill.status == "executada" and o["mode"] == "real":
        record(out)
    return store.order(o["id"])


def record(o: dict, day: date | None = None) -> None:
    """Execução real → Compras (plano × comprado) e livro. Uma vez só por ordem."""
    from analyzer.dca import store as dca_store
    from analyzer.portfolio import ledger, purchases

    if o.get("recorded") or not o.get("filled_qty") or not o.get("avg_price_minor"):
        return
    cur, day = o["currency"], day or today()
    symbol = o["symbol"].split("/")[0] if o["route"] == "cripto" else o["symbol"]
    qty = float(o["filled_qty"])
    price, fees = to_float(o["avg_price_minor"], cur), to_float(o.get("fee_minor") or 0, cur)
    if not store.mark_recorded(o["id"], None):  # marca antes de lançar: dois caminhos juntos lançam uma vez só
        return
    ledger_id = None
    if o["route"] in ("cripto", "mt5"):  # papéis com cotação na B3 e cripto: o livro acompanha a posição
        cls = "cripto" if o["route"] == "cripto" else ledger.asset_class(symbol, LEDGER_KIND.get(o["asset_class"]))
        ledger_id = dca_store.add_ledger({"date": day, "symbol": symbol, "kind": o["side"], "quantity": qty,
                                          "price": price, "fees": fees, "asset_class": cls, "broker": o["route"],
                                          "source": "ordem", "origin": f"ordem #{o['id']} do app"})
        store.finish(o["id"], ledger_id=ledger_id)
    if o["side"] == "compra":
        note = f"ordem #{o['id']}" + (" (valores em US$)" if cur == "USD" else "")
        purchases.add([{"date": day, "symbol": symbol, "asset_class": o["asset_class"], "quantity": qty,
                        "price": price, "fees": fees, "note": note}], source="ordem", snapshot_id=o.get("snapshot_id"))
    store.event(o["id"], "lancada", {"ledger_id": ledger_id})


def record_manual(order_id: int, quantity: Decimal, price_minor: int, fee_minor: int, day: date) -> dict:
    """Renda fixa (ou qualquer rascunho) comprada fora do app: registra o que a pessoa fez."""
    o = store.order(order_id)
    if not o:
        raise KeyError(order_id)
    if o["status"] != "rascunho" or not store.claim(order_id):
        raise Blocked("só dá para registrar uma ordem que ainda é rascunho")
    from analyzer.execution.money import times

    amount = times(price_minor, quantity) + fee_minor
    out = store.finish(order_id, status="executada", mode="real", filled_qty=quantity, avg_price_minor=price_minor,
                       fee_minor=fee_minor, amount_minor=amount, message="comprada fora do app")
    store.event(order_id, "registrada", {"valor_minor": amount})
    record(out, day)
    return store.order(order_id)


def cancel(order_id: int) -> dict:
    o = store.order(order_id)
    if not o:
        raise KeyError(order_id)
    if o["status"] == "rascunho":
        store.event(order_id, "descartada")
        return store.finish(order_id, status="cancelada", message="rascunho descartado")
    if o["status"] not in OPEN:
        raise Blocked("esta ordem já terminou")
    broker = registry.for_order(o)
    try:
        fill = broker.cancel(o)
    except BrokerError as exc:
        raise Blocked(str(exc)) from exc
    finally:
        _close(broker)
    return apply(o, fill)


def sync() -> int:
    """Atualiza as ordens que ainda podem mudar (e as reais com erro de rede nos últimos 3 dias)."""
    pending = store.orders(list(OPEN) + ["erro"], limit=200)
    changed = 0
    cutoff = datetime.now(TZ).timestamp() - 3 * 86400
    for o in pending:
        if o["status"] == "erro" and (o["mode"] != "real" or not o.get("confirmed_at")
                                      or o["confirmed_at"].timestamp() < cutoff):
            continue
        try:
            broker = registry.for_order(o)
            try:
                fill = broker.refresh(o)
            finally:
                _close(broker)
        except BrokerError as exc:
            log.warning("ordem %s: %s", o["id"], exc)
            continue
        if o["status"] == "erro" and fill.status == "enviada" and not fill.broker_ref:
            continue  # a corretora não conhece a ordem: o erro continua valendo
        if fill.status != o["status"] or fill.filled_qty != o.get("filled_qty"):
            apply(o, fill)
            changed += 1
    return changed
