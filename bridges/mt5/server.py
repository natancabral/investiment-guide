"""Ponte MetaTrader 5 → HTTP, para o Investiment Guide mandar ordens de ações e FIIs da B3.

Roda no Windows onde o terminal MT5 da corretora está aberto e logado (comece por uma conta DEMO).
Só ordens limitadas, válidas no dia. O app manda o próprio id (ig-o-<n>) no comentário da ordem, que serve para
achá-la de novo se a resposta se perder.

    set MT5_BRIDGE_TOKEN=<um texto longo e aleatório>
    python server.py            (escuta em 127.0.0.1:8765; MT5_BRIDGE_HOST=0.0.0.0 para a rede local)
"""

from __future__ import annotations

import hmac
import os
from datetime import datetime, timedelta
from decimal import Decimal

import MetaTrader5 as mt5
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

TOKEN = os.environ.get("MT5_BRIDGE_TOKEN", "")
MAGIC = 774411  # marca as ordens desta ponte

app = FastAPI(title="Ponte MT5 do Investiment Guide")


def auth(authorization: str = Header("")) -> None:
    if not TOKEN or not hmac.compare_digest(authorization, f"Bearer {TOKEN}"):
        raise HTTPException(401, "token inválido")


def terminal() -> None:
    if mt5.terminal_info() is None and not mt5.initialize():
        raise HTTPException(503, f"terminal MT5 indisponível: {mt5.last_error()}")


def _window():
    now = datetime.now()
    return now - timedelta(days=7), now + timedelta(days=1)


_STATE = {mt5.ORDER_STATE_STARTED: "placed", mt5.ORDER_STATE_PLACED: "placed", mt5.ORDER_STATE_PARTIAL: "partial",
          mt5.ORDER_STATE_FILLED: "filled", mt5.ORDER_STATE_CANCELED: "canceled", mt5.ORDER_STATE_REJECTED: "rejected",
          mt5.ORDER_STATE_EXPIRED: "canceled", mt5.ORDER_STATE_REQUEST_ADD: "placed",
          mt5.ORDER_STATE_REQUEST_MODIFY: "placed", mt5.ORDER_STATE_REQUEST_CANCEL: "placed"}


def _deals(ticket: int) -> tuple[Decimal, Decimal | None, Decimal]:
    """Quantidade executada, preço médio e custos (comissão + taxas) pelas execuções (deals) da ordem."""
    deals = [d for d in (mt5.history_deals_get(*_window()) or []) if d.order == ticket]
    volume = sum((Decimal(str(d.volume)) for d in deals), Decimal(0))
    if not volume:
        return Decimal(0), None, Decimal(0)
    avg = sum(Decimal(str(d.price)) * Decimal(str(d.volume)) for d in deals) / volume
    fee = sum(abs(Decimal(str(d.commission))) + abs(Decimal(str(getattr(d, "fee", 0) or 0))) for d in deals)
    return volume, avg.quantize(Decimal("0.0001")), fee


def describe(ticket: int) -> dict | None:
    live = mt5.orders_get(ticket=ticket)
    order = live[0] if live else None
    if order is None:
        hist = mt5.history_orders_get(ticket=ticket)
        order = hist[0] if hist else None
    if order is None:
        return None
    filled, avg, fee = _deals(ticket)
    status = _STATE.get(order.state, "placed")
    if status == "placed" and filled:
        status = "partial"
    return {"ticket": str(ticket), "status": status, "symbol": order.symbol, "client_order_id": order.comment,
            "filled": str(filled) if filled else None, "avg_price": str(avg) if avg else None,
            "fee": str(fee) if fee else None, "message": ""}


@app.get("/health", dependencies=[Depends(auth)])
def health() -> dict:
    terminal()
    acc = mt5.account_info()
    return {"ok": True, "connected": bool(mt5.terminal_info().connected),
            "demo": acc is not None and acc.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO}


@app.get("/account", dependencies=[Depends(auth)])
def account() -> dict:
    terminal()
    acc = mt5.account_info()
    if acc is None:
        raise HTTPException(503, "nenhuma conta logada no terminal")
    return {"login": acc.login, "server": acc.server, "currency": acc.currency, "balance": str(acc.balance),
            "free": str(acc.margin_free), "demo": acc.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO}


@app.get("/quote/{symbol}", dependencies=[Depends(auth)])
def quote(symbol: str) -> dict:
    terminal()
    if not mt5.symbol_select(symbol, True):
        raise HTTPException(404, f"{symbol} não existe nesta corretora")
    tick, info = mt5.symbol_info_tick(symbol), mt5.symbol_info(symbol)
    return {"symbol": symbol, "bid": str(tick.bid), "ask": str(tick.ask), "last": str(tick.last),
            "volume_min": info.volume_min, "volume_step": info.volume_step, "tick_size": str(info.trade_tick_size)}


class OrderIn(BaseModel):
    symbol: str = Field(pattern=r"^[A-Z0-9]{4,12}$")
    side: str = Field(pattern="^(buy|sell)$")
    volume: int = Field(gt=0)
    price: Decimal = Field(gt=0)
    client_order_id: str = Field(pattern=r"^ig-o-\d+$")


@app.post("/orders", dependencies=[Depends(auth)])
def place(body: OrderIn) -> dict:
    terminal()
    if found := by_client(body.client_order_id, missing_ok=True):
        return found  # já entrou (o app repetiu depois de perder a resposta)
    if not mt5.symbol_select(body.symbol, True):
        raise HTTPException(400, f"{body.symbol} não existe nesta corretora")
    info = mt5.symbol_info(body.symbol)
    step = Decimal(str(info.volume_step or 1))
    if body.volume < info.volume_min or Decimal(body.volume) % step:
        hint = f" Para menos que {info.volume_min:g}, use o fracionário ({body.symbol}F)." if not body.symbol.endswith("F") else ""
        raise HTTPException(400, f"quantidade fora do lote de {body.symbol}: mínimo {info.volume_min:g}, "
                                 f"de {step} em {step}.{hint}")
    tick = Decimal(str(info.trade_tick_size or "0.01"))
    if body.price % tick:
        raise HTTPException(400, f"preço fora do passo de {tick}")
    req = {"action": mt5.TRADE_ACTION_PENDING, "symbol": body.symbol, "volume": float(body.volume),
           "type": mt5.ORDER_TYPE_BUY_LIMIT if body.side == "buy" else mt5.ORDER_TYPE_SELL_LIMIT,
           "price": float(body.price), "type_time": mt5.ORDER_TIME_DAY, "type_filling": mt5.ORDER_FILLING_RETURN,
           "magic": MAGIC, "comment": body.client_order_id}
    result = mt5.order_send(req)
    if result is None:
        raise HTTPException(502, f"o terminal não respondeu: {mt5.last_error()}")
    if result.retcode not in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED, mt5.TRADE_RETCODE_DONE_PARTIAL):
        return {"ticket": str(result.order or ""), "status": "rejected", "message": f"{result.retcode}: {result.comment}"}
    return describe(result.order) or {"ticket": str(result.order), "status": "placed", "message": result.comment}


@app.get("/orders/by-client/{client_order_id}", dependencies=[Depends(auth)])
def by_client(client_order_id: str, missing_ok: bool = False) -> dict | None:
    terminal()
    pool = list(mt5.orders_get() or []) + list(mt5.history_orders_get(*_window()) or [])
    hit = next((o for o in pool if o.comment == client_order_id and o.magic == MAGIC), None)
    if hit:
        return describe(hit.ticket)
    if missing_ok:
        return None
    raise HTTPException(404, "ordem não encontrada")


@app.get("/orders/{ticket}", dependencies=[Depends(auth)])
def get_order(ticket: int) -> dict:
    terminal()
    out = describe(ticket)
    if not out:
        raise HTTPException(404, "ordem não encontrada")
    return out


@app.delete("/orders/{ticket}", dependencies=[Depends(auth)])
def cancel(ticket: int) -> dict:
    terminal()
    result = mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": ticket})
    out = describe(ticket) or {"ticket": str(ticket), "status": "canceled"}
    if result is not None and result.retcode != mt5.TRADE_RETCODE_DONE:
        out["message"] = f"{result.retcode}: {result.comment}"
    return out


if __name__ == "__main__":
    if len(TOKEN) < 16:
        raise SystemExit("defina MT5_BRIDGE_TOKEN com pelo menos 16 caracteres antes de abrir a ponte")
    uvicorn.run(app, host=os.environ.get("MT5_BRIDGE_HOST", "127.0.0.1"), port=int(os.environ.get("MT5_BRIDGE_PORT", "8765")))
