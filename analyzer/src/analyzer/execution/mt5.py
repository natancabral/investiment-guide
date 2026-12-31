"""Ações e FIIs da B3 pela ponte MetaTrader 5 (bridges/mt5), que roda num Windows com o terminal da corretora.

O pacote MetaTrader5 só existe para Windows; a ponte expõe uma API HTTP pequena e este adaptador fala com ela.
Preços vão e voltam como texto decimal ("12.34"); aqui viram centavos. O token da ponte fica no cofre do sistema.
"""

from __future__ import annotations

from decimal import Decimal

import httpx

from analyzer.execution.base import BrokerError, Fill, qty
from analyzer.execution.money import to_decimal, to_minor

_STATUS = {"placed": "enviada", "partial": "parcial", "filled": "executada", "canceled": "cancelada",
           "rejected": "rejeitada"}


def fill_from(body: dict) -> Fill:
    status = _STATUS.get(body.get("status", ""))
    if not status:
        raise BrokerError(f"a ponte devolveu um estado desconhecido: {body.get('status')!r}")
    filled = Decimal(str(body["filled"])) if body.get("filled") else None
    avg = to_minor(body["avg_price"]) if body.get("avg_price") else None
    fee = to_minor(body["fee"]) if body.get("fee") else None
    return Fill(status, broker_ref=str(body.get("ticket") or "") or None, filled_qty=filled, avg_price_minor=avg,
                fee_minor=fee, message=body.get("message") or "")


class Mt5Broker:
    route = "mt5"

    def __init__(self, url: str, token: str, http: httpx.Client | None = None):
        if not url:
            raise BrokerError("informe o endereço da ponte MetaTrader 5 em Ajustes → Ordens")
        self.http = http or httpx.Client(base_url=url.rstrip("/"), timeout=20)
        self.headers = {"Authorization": f"Bearer {token}"}

    def _call(self, method: str, path: str, **kw) -> dict | None:
        try:
            r = self.http.request(method, path, headers=self.headers, **kw)
        except httpx.HTTPError as exc:
            raise BrokerError(f"a ponte MetaTrader 5 não respondeu: {exc}") from exc
        if r.status_code == 404:
            return None
        if r.status_code == 401:
            raise BrokerError("a ponte recusou o token: confira o token em Ajustes → Ordens")
        if r.status_code >= 400:
            raise BrokerError(f"a ponte recusou: {r.text[:300]}")
        return r.json()

    def check(self) -> dict:
        health = self._call("GET", "/health") or {}
        account = self._call("GET", "/account") or {}
        return {**health, "account": account}

    def cash_minor(self, currency: str) -> int | None:
        acc = self._call("GET", "/account") or {}
        if acc.get("currency") and acc["currency"] != currency:
            return None
        return to_minor(acc["free"]) if acc.get("free") is not None else None

    def place(self, order: dict) -> Fill:
        quantity = qty(order.get("quantity"))
        if not quantity or quantity != quantity.to_integral_value():
            raise BrokerError("na B3 a quantidade é inteira")
        if not order.get("limit_price_minor"):
            raise BrokerError("ordem na B3 pede preço-limite")
        body = {"symbol": order["symbol"], "side": "buy" if order["side"] == "compra" else "sell",
                "volume": int(quantity), "price": f"{to_decimal(order['limit_price_minor']):.2f}",
                "client_order_id": order["client_order_id"]}
        try:
            return fill_from(self._call("POST", "/orders", json=body) or {})
        except BrokerError:
            found = self._find(order)  # pode ter entrado mesmo com erro na volta
            if found:
                return found
            raise

    def _find(self, order: dict) -> Fill | None:
        try:
            body = self._call("GET", f"/orders/by-client/{order['client_order_id']}")
        except BrokerError:
            return None
        return fill_from(body) if body else None

    def refresh(self, order: dict) -> Fill:
        if order.get("broker_ref"):
            body = self._call("GET", f"/orders/{order['broker_ref']}")
            if body:
                return fill_from(body)
        return self._find(order) or Fill("enviada", message="a ponte ainda não mostra a ordem")

    def cancel(self, order: dict) -> Fill:
        if not order.get("broker_ref"):
            raise BrokerError("a ordem ainda não tem número na corretora")
        return fill_from(self._call("DELETE", f"/orders/{order['broker_ref']}") or {})
