"""Rotas /api/orders, /api/execution e /api/broker-connections. Valores em centavos (inteiros) na entrada e na saída."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from analyzer import trace
from analyzer.execution import registry, service, store
from analyzer.execution.base import BrokerError

router = APIRouter(prefix="/api", tags=["ordens"])

Route = Literal["cripto", "mt5", "ibkr", "manual"]
Minor = Annotated[int, Field(gt=0, le=10**12)]  # centavos, até R$ 10 bi


def _out(o: dict) -> dict:
    return store.to_json(o)


def _blocked(fn, *args):
    try:
        return fn(*args)
    except KeyError as exc:
        raise HTTPException(404, "ordem não encontrada") from exc
    except service.NeedsDeposit as exc:
        raise HTTPException(409, {"code": "sem_saldo", "message": str(exc), "deposit": exc.deposit}) from exc
    except service.Blocked as exc:
        raise HTTPException(409, {"code": "bloqueada", "message": str(exc)}) from exc
    except BrokerError as exc:
        raise HTTPException(400, {"code": "corretora", "message": str(exc)}) from exc


# ---------------------------------------------------------------- configuração

class Limit(BaseModel):
    order: int = Field(gt=0, le=10**12)
    day: int = Field(gt=0, le=10**12)


class Deposit(BaseModel):
    pix_key: str | None = Field(None, max_length=77)
    name: str | None = Field(None, max_length=25)
    city: str | None = Field(None, max_length=15)
    note: str | None = Field(None, max_length=300)


class SettingsIn(BaseModel):
    limits: dict[Literal["BRL", "USD"], Limit]
    allowed_symbols: list[str] = Field(default_factory=list, max_length=200)
    real_routes: list[Literal["cripto", "mt5", "ibkr"]] = Field(default_factory=list)
    deposit: dict[str, Deposit] = Field(default_factory=dict)
    confirm_real: bool = False  # ligar envio real numa rota pede confirmação explícita da tela


@router.get("/execution/settings")
def settings_get() -> dict:
    return {**store.settings(), "paused": store.paused()}


@router.put("/execution/settings")
def settings_put(body: SettingsIn) -> dict:
    before = set(store.settings()["real_routes"])
    turned_on = set(body.real_routes) - before
    if turned_on and not body.confirm_real:
        raise HTTPException(409, {"code": "confirmar", "message": "confirme: a partir daqui o app manda ordens de "
                                                                 f"verdade em {', '.join(sorted(turned_on))}"})
    values = body.model_dump(exclude={"confirm_real"})
    values["allowed_symbols"] = sorted({s.strip().upper() for s in body.allowed_symbols if s.strip()})
    values["deposit"] = {k: {f: v for f, v in d.items() if v} for k, d in values["deposit"].items()}
    store.save_settings(values)
    trace.record("config", "ordens: limites e rotas alteradas", key="execution",
                 detail={"rotas reais": body.real_routes})
    return settings_get()


@router.get("/execution/routes")
def routes() -> dict:
    """Contas que cada rota pode usar, para os seletores da tela."""
    from analyzer.dca import store as dca_store

    return {"cripto": [{"id": a["id"], "label": a["label"], "exchange": a["exchange"]} for a in dca_store.accounts()],
            "mt5": [{"id": c["id"], "label": c["label"]} for c in store.connections() if c["kind"] == "mt5"],
            "ibkr": [{"id": c["id"], "label": c["label"]} for c in store.connections() if c["kind"] == "ibkr"]}


# ---------------------------------------------------------------- conexões MT5 / IBKR

class ConnectionIn(BaseModel):
    kind: Literal["mt5", "ibkr"]
    label: str = Field(min_length=1, max_length=60)
    url: str | None = Field(None, max_length=200, pattern=r"^https?://")
    token: str | None = Field(None, min_length=16, max_length=300)
    host: str = Field("127.0.0.1", max_length=100)
    port: int = Field(4002, ge=1, le=65535)
    client_id: int = Field(17, ge=0, le=10_000)
    account: str | None = Field(None, max_length=30)


def _conn(c: dict) -> dict:
    return store.to_json(c)


def _check(conn_id: int) -> dict:
    conn = store.connection(conn_id)
    if not conn:
        raise HTTPException(404, "conexão não encontrada")
    broker = registry.live(conn["kind"], conn_id)
    try:
        result = broker.check()
    finally:
        service._close(broker)
    store.set_check(conn_id, store.to_json(result) if isinstance(result, dict) else {"ok": True})
    return result


@router.get("/broker-connections")
def connections_list() -> list[dict]:
    return [_conn(c) for c in store.connections()]


@router.post("/broker-connections")
def connections_add(body: ConnectionIn) -> dict:
    if body.kind == "mt5" and not (body.url and body.token):
        raise HTTPException(400, "a ponte MetaTrader 5 pede endereço e token")
    cfg = {"url": body.url} if body.kind == "mt5" else {"host": body.host, "port": body.port,
                                                         "client_id": body.client_id, "account": body.account}
    conn_id = store.add_connection(body.kind, body.label.strip(), cfg)
    if body.token:
        registry.save_token(conn_id, body.token)
    try:
        check = _check(conn_id)
    except Exception as exc:  # conexão fica salva: a ponte ou o TWS podem só estar fechados agora
        return {"id": conn_id, "check": None, "error": str(exc)}
    return {"id": conn_id, "check": check}


@router.post("/broker-connections/{conn_id}/verify")
def connections_verify(conn_id: int) -> dict:
    try:
        return _check(conn_id)
    except BrokerError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/broker-connections/{conn_id}")
def connections_delete(conn_id: int) -> dict:
    registry.forget_token(conn_id)
    store.delete_connection(conn_id)
    return {"ok": True}


# ---------------------------------------------------------------- ordens

class OrderIn(BaseModel):
    route: Route
    account_id: int | None = None
    mode: Literal["simulacao", "real"] | None = None
    symbol: str = Field(min_length=1, max_length=120)
    asset_class: Literal["reserva", "selic", "ipca", "pre", "acoes", "fiis", "exterior", "cripto", "pgbl"]
    side: Literal["compra", "venda"] = "compra"
    currency: Literal["BRL", "USD"] = "BRL"
    amount_minor: Minor | None = None
    quantity: Decimal | None = Field(None, gt=0, le=10**9)
    limit_price_minor: Minor | None = None
    note: str | None = Field(None, max_length=300)


class OrderEdit(BaseModel):
    account_id: int | None = None
    mode: Literal["simulacao", "real"] | None = None
    amount_minor: Minor | None = None
    quantity: Decimal | None = Field(None, gt=0, le=10**9)
    limit_price_minor: Minor | None = None
    note: str | None = Field(None, max_length=300)


class Echo(BaseModel):
    symbol: str
    side: Literal["compra", "venda"]
    mode: Literal["simulacao", "real"]
    amount_minor: int


class RecordIn(BaseModel):
    date: date
    quantity: Decimal = Field(gt=0, le=10**9)
    price_minor: int = Field(gt=0, le=10**12)
    fee_minor: int = Field(0, ge=0, le=10**10)


@router.get("/orders")
def orders_list(status: str | None = None, limit: int = 300) -> list[dict]:
    wanted = [s for s in status.split(",") if s] if status else None
    return [_out(o) for o in store.orders(wanted, min(limit, 1000))]


@router.post("/orders")
def orders_add(body: OrderIn) -> dict:
    values = body.model_dump(exclude_none=True)
    if body.route == "cripto":
        values["symbol"] = body.symbol.upper()
        if "/" not in values["symbol"]:
            values["symbol"] += "/BRL"
    elif body.route in ("mt5", "ibkr"):
        values["symbol"] = body.symbol.strip().upper()
    if body.route == "ibkr":
        values["currency"] = "USD"
    if body.route == "manual":
        values["mode"] = "simulacao"
    return _out(service.create(values))


@router.post("/orders/propose")
def orders_propose() -> dict:
    out = _blocked(service.propose_from_plan)
    return {**out, "created": [_out(o) for o in out["created"]]}


@router.patch("/orders/{order_id}")
def orders_edit(order_id: int, body: OrderEdit) -> dict:
    return _out(_blocked(service.edit, order_id, body.model_dump(exclude_unset=True)))


@router.post("/orders/{order_id}/confirm")
def orders_confirm(order_id: int, body: Echo) -> dict:
    out = _blocked(service.confirm, order_id, body.model_dump())
    trace.record("ordens", f"ordem #{order_id} confirmada: {out['status']}", key=str(order_id))
    return _out(out)


@router.post("/orders/{order_id}/cancel")
def orders_cancel(order_id: int) -> dict:
    return _out(_blocked(service.cancel, order_id))


@router.post("/orders/{order_id}/record")
def orders_record(order_id: int, body: RecordIn) -> dict:
    return _out(_blocked(service.record_manual, order_id, body.quantity, body.price_minor, body.fee_minor, body.date))


@router.get("/orders/{order_id}/events")
def orders_events(order_id: int) -> list[dict]:
    return store.events(order_id)


@router.post("/orders/sync")
def orders_sync() -> dict:
    return {"changed": service.sync()}


@router.get("/orders/{order_id}/deposit")
def orders_deposit(order_id: int, amount_minor: int | None = None) -> dict:
    """Pix copia e cola para pôr na corretora o que falta para esta ordem (o pagamento é feito no app do banco)."""
    o = store.order(order_id)
    if not o:
        raise HTTPException(404, "ordem não encontrada")
    amount = amount_minor or o.get("amount_minor")
    if not amount:
        raise HTTPException(400, "informe o valor")
    store.event(order_id, "aporte_pedido", {"valor_minor": amount})
    try:
        return service.deposit_info(o["route"], o.get("account_id"), amount, o["currency"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
