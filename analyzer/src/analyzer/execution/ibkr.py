"""Exterior pela Interactive Brokers: TWS ou IB Gateway aberto neste computador, API ligada.

Precisa do extra `trading` (uv sync --extra trading), que instala o ib_async. Porta 4002 = conta paper do
IB Gateway, 4001 = conta real; 7497/7496 no TWS. Ordens limitadas em US$, validade de um dia, com orderRef = id do app.
"""

from __future__ import annotations

from decimal import Decimal

from analyzer.execution.base import BrokerError, Fill, qty
from analyzer.execution.money import to_float, to_minor

_STATUS = {"PendingSubmit": "enviada", "PreSubmitted": "enviada", "Submitted": "enviada", "ApiPending": "enviada",
           "Filled": "executada", "Cancelled": "cancelada", "ApiCancelled": "cancelada", "Inactive": "rejeitada"}


def _lib():
    try:
        import ib_async
    except ImportError as exc:
        raise BrokerError("falta o ib_async: rode `uv sync --extra trading` na pasta analyzer") from exc
    return ib_async


def fill_from(trade) -> Fill:
    st = trade.orderStatus
    status = _STATUS.get(st.status, "enviada")
    filled = Decimal(str(st.filled)) if st.filled else None
    if status == "enviada" and filled:
        status = "parcial"
    fee = sum(f.commissionReport.commission for f in trade.fills if f.commissionReport) if trade.fills else 0
    log = trade.log[-1].message if trade.log and trade.log[-1].message else ""
    return Fill(status, broker_ref=str(trade.order.permId or trade.order.orderId or "") or None, filled_qty=filled,
                avg_price_minor=to_minor(st.avgFillPrice, "USD") if st.avgFillPrice else None,
                fee_minor=to_minor(fee, "USD") if fee else None, message=log)


class IbkrBroker:
    route = "ibkr"

    def __init__(self, host: str = "127.0.0.1", port: int = 4002, client_id: int = 17, account: str | None = None,
                 ib=None):
        self.host, self.port, self.client_id, self.account = host, int(port), int(client_id), account
        self._ib = ib

    def _connect(self):
        if self._ib is not None:
            return self._ib
        ib = _lib().IB()
        try:
            ib.connect(self.host, self.port, clientId=self.client_id, timeout=10)
        except Exception as exc:
            raise BrokerError(f"não conectou no TWS/IB Gateway em {self.host}:{self.port}: {exc}") from exc
        self._ib = ib
        return ib

    def close(self) -> None:
        if self._ib is not None and hasattr(self._ib, "disconnect"):
            self._ib.disconnect()
        self._ib = None

    def check(self) -> dict:
        ib = self._connect()
        accounts = ib.managedAccounts()
        return {"accounts": accounts, "paper": any(a.startswith("D") for a in accounts),
                "cash_usd": to_float(self.cash_minor("USD") or 0, "USD")}

    def cash_minor(self, currency: str) -> int | None:
        ib = self._connect()
        for v in ib.accountSummary(self.account or ""):
            if v.tag == "AvailableFunds" and v.currency == currency:
                return to_minor(v.value, currency)
        return None

    def _trade(self, order: dict):
        ib = self._connect()
        trades = [t for t in ib.trades() if t.order.orderRef == order["client_order_id"]]
        if not trades:
            ib.reqCompletedOrders(apiOnly=True)
            trades = [t for t in ib.trades() if t.order.orderRef == order["client_order_id"]]
        return trades[-1] if trades else None

    def place(self, order: dict) -> Fill:
        lib = self._lib_or_fake()
        quantity = qty(order.get("quantity"))
        if not quantity or not order.get("limit_price_minor"):
            raise BrokerError("informe quantidade e preço-limite em US$")
        ib = self._connect()
        contract = lib.Stock(order["symbol"], "SMART", "USD")
        if not ib.qualifyContracts(contract):
            raise BrokerError(f"a IBKR não encontrou {order['symbol']}")
        o = lib.LimitOrder("BUY" if order["side"] == "compra" else "SELL", float(quantity),
                           to_float(order["limit_price_minor"], "USD"), orderRef=order["client_order_id"], tif="DAY")
        if self.account:
            o.account = self.account
        trade = ib.placeOrder(contract, o)
        ib.sleep(2)
        return fill_from(trade)

    def _lib_or_fake(self):
        return getattr(self._ib, "lib", None) or _lib()  # nos testes o IB falso traz Stock/LimitOrder

    def refresh(self, order: dict) -> Fill:
        trade = self._trade(order)
        return fill_from(trade) if trade else Fill("enviada", message="a IBKR ainda não mostra a ordem")

    def cancel(self, order: dict) -> Fill:
        trade = self._trade(order)
        if not trade:
            raise BrokerError("ordem não encontrada na IBKR")
        self._connect().cancelOrder(trade.order)
        self._connect().sleep(1)
        return fill_from(trade)
