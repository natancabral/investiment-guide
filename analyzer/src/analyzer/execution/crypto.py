"""Cripto: as mesmas contas e clientes da compra recorrente (dca/exchanges.py), compra a mercado pelo valor em R$.

A compra a mercado "por valor" tem o gasto limitado pelo próprio valor, por isso aqui não se pede preço-limite.
Venda não é feita pelo app (os clientes só sabem comprar): faça na corretora.
"""

from __future__ import annotations

import logging
from decimal import Decimal

import ccxt

from analyzer.execution.base import BrokerError, Fill
from analyzer.execution.money import times, to_float, to_minor

log = logging.getLogger(__name__)

_STATUS = {"closed": "executada", "filled": "executada", "canceled": "cancelada", "cancelled": "cancelada",
           "rejected": "rejeitada", "expired": "cancelada"}


def public_price_minor(symbol: str) -> int | None:
    """Cotação pública (Binance) em centavos de R$, para a simulação sem conta conectada."""
    try:
        return to_minor(ccxt.binance({"enableRateLimit": True}).fetch_ticker(symbol)["last"])
    except Exception as exc:
        log.warning("cotação de %s indisponível: %s", symbol, exc)
        return None


def fill_from(order: dict, symbol: str) -> Fill:
    """Ordem no formato do ccxt (os dois clientes devolvem assim) para Fill, taxa convertida para R$."""
    filled = Decimal(str(order["filled"])) if order.get("filled") else None
    avg = to_minor(order["average"]) if order.get("average") else None
    fee = order.get("fee") or {}
    base, quote = symbol.split("/")
    fee_minor = 0
    if fee.get("cost") and filled and avg:
        cost = Decimal(str(fee["cost"]))
        if fee.get("currency") == quote:
            fee_minor = to_minor(cost)
        elif fee.get("currency") == base:  # taxa no cripto: sai da quantidade e entra em R$ nas taxas
            filled -= cost
            fee_minor = times(avg, cost)
    status = _STATUS.get(str(order.get("status") or "").lower())
    if not status:
        status = "executada" if filled and avg else "enviada"
    return Fill(status, broker_ref=str(order.get("id") or ""), filled_qty=filled, avg_price_minor=avg,
                fee_minor=fee_minor, message=f"{filled or 0} {base} a preço médio {order.get('average') or '—'}")


class CryptoBroker:
    route = "cripto"

    def __init__(self, client):
        self.c = client  # dca.exchanges.Binance | MercadoBitcoin

    @classmethod
    def for_account(cls, account_id: int) -> CryptoBroker:
        from analyzer.dca import exchanges

        return cls(exchanges.client(account_id))

    def price_minor(self, symbol: str) -> int | None:
        return to_minor(self.c.price(symbol))

    def cash_minor(self, currency: str) -> int | None:
        return to_minor(self.c.balance(currency))

    def place(self, order: dict) -> Fill:
        if order["side"] != "compra":
            raise BrokerError("venda de cripto não é feita pelo app: venda direto na corretora")
        coid = order["client_order_id"]
        try:
            raw = self.c.market_buy(order["symbol"], to_float(order["amount_minor"]), coid)
        except Exception as exc:  # a ordem pode ter chegado mesmo com erro de rede: procura pelo id do app
            raw = self._find(order)
            if not raw:
                raise BrokerError(f"a corretora recusou ou não respondeu: {exc}") from exc
        return fill_from(raw, order["symbol"])

    def _find(self, order: dict) -> dict | None:
        try:
            return self.c.find_order(order["symbol"], order["client_order_id"])
        except Exception as exc:
            log.warning("procura da ordem %s falhou: %s", order["client_order_id"], exc)
            return None

    def refresh(self, order: dict) -> Fill:
        raw = self._find(order)
        if not raw:
            return Fill("enviada", broker_ref=order.get("broker_ref"), message="a corretora ainda não mostra a ordem")
        return fill_from(raw, order["symbol"])

    def cancel(self, order: dict) -> Fill:
        raise BrokerError("ordem a mercado de cripto executa na hora; não há o que cancelar")
