"""O que todo adaptador de corretora oferece, e o resultado de um envio ou de uma consulta."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

ROUTES = ("cripto", "mt5", "ibkr", "manual")
OPEN = ("enviando", "enviada", "parcial")  # ainda podem mudar na corretora
DONE = ("executada", "cancelada", "rejeitada", "erro")


@dataclass
class Fill:
    """Estado da ordem na corretora. Preços e taxas em centavos da moeda da ordem."""

    status: str  # enviada | parcial | executada | cancelada | rejeitada
    broker_ref: str | None = None
    filled_qty: Decimal | None = None
    avg_price_minor: int | None = None
    fee_minor: int | None = None
    message: str = ""


class Broker(Protocol):
    route: str

    def cash_minor(self, currency: str) -> int | None:
        """Saldo livre para comprar; None quando a corretora não informa."""
        ...

    def place(self, order: dict) -> Fill: ...

    def refresh(self, order: dict) -> Fill: ...

    def cancel(self, order: dict) -> Fill: ...


class BrokerError(RuntimeError):
    """Erro com texto para mostrar na tela."""


def qty(value) -> Decimal | None:
    return None if value is None else value if isinstance(value, Decimal) else Decimal(str(value))
