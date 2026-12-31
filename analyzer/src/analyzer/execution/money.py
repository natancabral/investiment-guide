"""Dinheiro em inteiros: centavos (unidades mínimas da moeda). Decimal só ao entrar e ao sair."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

DIGITS = {"BRL": 2, "USD": 2}  # ISO 4217


def _scale(currency: str) -> int:
    try:
        return 10 ** DIGITS[currency]
    except KeyError:
        raise ValueError(f"moeda não suportada: {currency}") from None


def to_minor(value: Decimal | str | int | float, currency: str = "BRL") -> int:
    """Valor decimal (R$ 12,345 → 1235 centavos). float passa por str para não herdar o erro binário."""
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    return int((d * _scale(currency)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def to_decimal(minor: int, currency: str = "BRL") -> Decimal:
    return Decimal(minor) / _scale(currency)


def to_float(minor: int, currency: str = "BRL") -> float:
    """Só para tabelas antigas (purchases/ledger em NUMERIC de reais) e APIs de corretora que pedem número."""
    return float(to_decimal(minor, currency))


def times(price_minor: int, quantity: Decimal) -> int:
    """Preço × quantidade, arredondado uma vez só no fim."""
    return int((Decimal(price_minor) * quantity).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def fmt(minor: int, currency: str = "BRL") -> str:
    d = to_decimal(minor, currency)
    text = f"{d:,.{DIGITS[currency]}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("R$ " if currency == "BRL" else "US$ ") + text
