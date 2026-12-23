"""Motor da compra recorrente: decide o valor, confere os limites, manda a ordem (ou simula) e lança no livro.

Ordem dos passos de uma execução:
1. grava a linha em dca_executions ANTES de falar com a corretora (trava única por plano + horário);
2. calcula o valor (fixo, ou base x multiplicador da zona do sinal) e aplica o teto por ordem;
3. confere pausa geral, teto do mês, mínimo da corretora e saldo em BRL;
4. simulação: grava o preço de agora e para aí. Real: ordem a mercado pelo valor em R$, confere o que foi executado
   e grava uma compra no livro (ledger) com a taxa em R$.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from analyzer.dca import schedule, store
from analyzer.signals.scoring import DCA_MULTIPLIER

log = logging.getLogger(__name__)
SIGNAL_SYMBOL = {"BTC/BRL": "BTCUSDT", "ETH/BRL": "ETHUSDT"}  # o sinal da plataforma é calculado no par em USDT
SOURCE_NAME = {"binance": "Binance", "mercado": "Mercado Bitcoin"}


class Client(Protocol):
    def price(self, symbol: str) -> float: ...
    def balance(self, currency: str) -> float: ...
    def min_cost(self, symbol: str) -> float: ...
    def market_buy(self, symbol: str, cost: float, client_order_id: str) -> dict: ...
    def find_order(self, symbol: str, client_order_id: str) -> dict | None: ...


@dataclass
class Decision:
    amount: float
    zone: str | None
    multiplier: float
    status: str | None = None  # None = pode comprar; senão bloqueada | sem_saldo
    message: str = ""


def brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def amount_for(plan: dict, zone: str | None) -> tuple[float, float]:
    """(valor em R$, multiplicador). Sem sinal, o modo por zona usa 1x."""
    mult = DCA_MULTIPLIER.get(zone or "", 1.0) if plan["amount_mode"] == "zona" else 1.0
    amount = float(plan["base_amount"]) * mult
    if plan.get("max_per_order"):
        amount = min(amount, float(plan["max_per_order"]))
    return round(amount, 2), mult


def decide(plan: dict, zone: str | None, spent_month: float, paused: bool, min_cost: float | None,
           balance: float | None) -> Decision:
    amount, mult = amount_for(plan, zone)
    d = Decision(amount, zone, mult)
    if paused:
        d.status, d.message = "bloqueada", "pausa geral ligada"
    elif plan.get("max_per_month") and spent_month + amount > float(plan["max_per_month"]) + 1e-9:
        left = max(float(plan["max_per_month"]) - spent_month, 0)
        d.status, d.message = "bloqueada", f"teto do mês: já foram {brl(spent_month)}, sobra {brl(left)}"
    elif min_cost is not None and amount < min_cost:
        d.status, d.message = "bloqueada", f"abaixo do mínimo da corretora ({brl(min_cost)})"
    elif balance is not None and balance < amount:
        d.status, d.message = "sem_saldo", f"saldo em BRL {brl(balance)}, a compra pede {brl(amount)}"
    return d


def client_order_id(plan_id: int, scheduled_for: datetime) -> str:
    return f"ig-{plan_id}-{scheduled_for.astimezone(UTC):%Y%m%d%H%M}"


def ledger_row(plan: dict, exchange: str, order: dict, day) -> dict:
    """Compra para o livro. Taxa na própria moeda: sai da quantidade e entra em R$ nas taxas (custo total igual)."""
    base, quote = plan["symbol"].split("/")
    qty = float(order["filled"])
    price = float(order["average"])
    fee = order.get("fee") or {}
    fee_cost, fee_cur = float(fee.get("cost") or 0), fee.get("currency")
    fees_brl, origin = 0.0, f"compra recorrente #{plan['id']} ({SOURCE_NAME.get(exchange, exchange)})"
    if fee_cost and fee_cur == base:
        qty -= fee_cost
        fees_brl = fee_cost * price
    elif fee_cost and fee_cur == quote:
        fees_brl = fee_cost
    elif fee_cost:
        origin += f"; taxa paga em {fee_cur}: {fee_cost}"
    return {"date": day, "symbol": base, "kind": "compra", "quantity": qty, "price": price,
            "fees": round(fees_brl, 2), "asset_class": "cripto", "broker": SOURCE_NAME.get(exchange, exchange),
            "source": exchange, "origin": origin}


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:  # saldo/mínimo indisponíveis não impedem a simulação
        log.warning("corretora: %s falhou: %s", getattr(fn, "__name__", fn), exc)
        return None


def run_plan(plan: dict, scheduled_for: datetime, client: Client, now: datetime | None = None,
             force_mode: str | None = None) -> dict | None:
    """Executa um agendamento. Devolve a execução gravada, ou None se esse horário já tinha sido tratado."""
    now = now or datetime.now(UTC)
    mode = force_mode or plan["mode"]
    coid = client_order_id(plan["id"], scheduled_for)
    exe_id = store.claim(plan["id"], scheduled_for, mode, coid)
    if exe_id is None:
        return None
    try:
        zone = store.zone_for(SIGNAL_SYMBOL.get(plan["symbol"], ""))
        spent = store.spent_in_month(plan["id"], mode, schedule.month_start(now))
        quote = plan["symbol"].split("/")[1]
        d = decide(plan, zone, spent, store.paused(), _safe(client.min_cost, plan["symbol"]),
                   _safe(client.balance, quote))
        base = {"zone": d.zone, "multiplier": d.multiplier, "amount_brl": d.amount}
        if d.status:
            return store.finish(exe_id, status=d.status, message=d.message, **base)
        if mode == "simulacao":
            price = client.price(plan["symbol"])
            return store.finish(exe_id, status="simulada", avg_price=price, filled_qty=round(d.amount / price, 8),
                                message=f"simulação: compraria {brl(d.amount)} a {brl(price)}", **base)
        try:
            order = client.market_buy(plan["symbol"], d.amount, coid)
        except Exception as exc:  # a ordem pode ter chegado mesmo com erro de rede: procura pelo id próprio
            order = _safe(client.find_order, plan["symbol"], coid)
            if not order:
                raise exc
        if not order.get("filled"):
            order = client.find_order(plan["symbol"], coid) or order
        fee = order.get("fee") or {}
        fields = {**base, "exchange_order_id": str(order.get("id") or ""), "filled_qty": order.get("filled"),
                  "avg_price": order.get("average"), "fee": fee.get("cost"), "fee_currency": fee.get("currency")}
        if not order.get("filled") or not order.get("average"):
            return store.finish(exe_id, status="enviada", message="ordem enviada; execução ainda não confirmada",
                                **fields)
        ledger_id = store.add_ledger(ledger_row(plan, plan["exchange"], order, scheduled_for.astimezone(schedule.TZ).date()))
        return store.finish(exe_id, status="executada", ledger_id=ledger_id,
                            message=f"comprou {order['filled']} {plan['symbol'].split('/')[0]}", **fields)
    except Exception as exc:
        log.exception("compra recorrente #%s falhou", plan["id"])
        return store.finish(exe_id, status="erro", message=str(exc)[:500])


def tick(now: datetime | None = None, client_for=None) -> int:
    """Roda os planos vencidos. `client_for(account)` monta o cliente da corretora (padrão: exchanges.client)."""
    from analyzer.dca import exchanges

    now = now or datetime.now(UTC)
    client_for = client_for or exchanges.client
    done = 0
    for plan in store.due_plans(now):
        run_at, skip_at, missed = schedule.pending(plan, now)
        if skip_at is not None:
            store.skip(plan["id"], skip_at, plan["mode"], f"{missed} horário(s) perdido(s) com o app fechado")
        if run_at is not None:
            try:
                client = client_for(plan["account_id"])
            except Exception as exc:
                store.skip(plan["id"], run_at, plan["mode"], f"corretora indisponível: {exc}", status="erro")
            else:
                run_plan(plan, run_at, client, now)
                done += 1
        store.set_next_run(plan["id"], schedule.next_run(plan, now))
    return done
