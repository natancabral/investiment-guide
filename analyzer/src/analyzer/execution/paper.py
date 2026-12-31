"""Simulação: executa pela cotação de agora, sem falar com corretora nenhuma. Nada vai para a carteira."""

from __future__ import annotations

from collections.abc import Callable
from decimal import ROUND_DOWN, Decimal

from analyzer.execution.base import Fill, qty
from analyzer.execution.money import fmt

PriceFn = Callable[[str], int | None]  # símbolo -> preço em centavos (None: sem cotação)


class PaperBroker:
    def __init__(self, route: str, price: PriceFn):
        self.route = route
        self._price = price

    def cash_minor(self, currency: str) -> int | None:
        return None  # sem saldo a conferir

    def _try_fill(self, order: dict) -> Fill:
        limit = order.get("limit_price_minor")
        price = self._price(order["symbol"]) or limit
        if not price:
            return Fill("enviada", message="simulação: sem cotação agora; tente de novo mais tarde")
        buy = order["side"] == "compra"
        if limit and ((buy and price > limit) or (not buy and price < limit)):
            return Fill("enviada", message=f"simulação: preço agora {fmt(price, order['currency'])}, "
                                           f"fora do limite {fmt(limit, order['currency'])}")
        price = min(price, limit) if limit and buy else max(price, limit) if limit else price
        amount = qty(order.get("quantity"))
        if amount is None:  # cripto: quanto o valor compra
            amount = (Decimal(order["amount_minor"]) / price).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
        return Fill("executada", broker_ref=f"sim-{order['id']}", filled_qty=amount, avg_price_minor=price,
                    fee_minor=0, message=f"simulação: executaria {amount} a {fmt(price, order['currency'])}")

    def place(self, order: dict) -> Fill:
        return self._try_fill(order)

    def refresh(self, order: dict) -> Fill:
        return self._try_fill(order)

    def cancel(self, order: dict) -> Fill:
        return Fill("cancelada", message="simulação cancelada")
