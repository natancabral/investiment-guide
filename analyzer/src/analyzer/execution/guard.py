"""Regras que barram uma ordem antes do envio. Função pura: recebe a ordem e o contexto, devolve o motivo ou None."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from analyzer.execution.money import fmt, times


@dataclass
class Context:
    limits: dict[str, dict[str, int]]          # {"BRL": {"order": centavos, "day": centavos}, ...}
    real_routes: list[str]
    allowed_symbols: list[str] = field(default_factory=list)
    spent_today_minor: int = 0                 # ordens reais de hoje na mesma moeda, sem esta
    paused: bool = False


def amount_of(order: dict) -> int | None:
    """Com quantidade e limite, o valor é a conta deles (não o que veio da tela)."""
    q, limit = order.get("quantity"), order.get("limit_price_minor")
    if q and limit:
        return times(limit, q if isinstance(q, Decimal) else Decimal(str(q)))
    return order.get("amount_minor")


def check(order: dict, ctx: Context) -> str | None:
    route, cur = order["route"], order["currency"]
    amount = amount_of(order)
    if route == "manual":
        return "renda fixa não é enviada pelo app: compre no banco ou na corretora e registre a compra aqui"
    if not amount or amount <= 0:
        return "informe o valor (ou quantidade e preço-limite)"
    if route in ("mt5", "ibkr"):
        q = order.get("quantity")
        if not q or not order.get("limit_price_minor"):
            return "esta rota pede quantidade e preço-limite"
        if route == "mt5" and Decimal(str(q)) != Decimal(str(q)).to_integral_value():
            return "na B3 a quantidade é inteira"
    if route == "cripto" and order["side"] != "compra":
        return "venda de cripto não é feita pelo app"
    if order["mode"] == "real" and not order.get("account_id"):  # simulação roda sem conta conectada
        return "escolha a conta da corretora"
    allowed = {s.upper() for s in ctx.allowed_symbols}
    if allowed and order["symbol"].upper() not in allowed:
        return f"{order['symbol']} não está na lista de ativos permitidos (Ajustes → Ordens)"
    if order["mode"] == "real":
        if ctx.paused:
            return "pausa geral ligada: nenhuma ordem real sai até desligar"
        if route not in ctx.real_routes:
            return "o envio real desta rota está desligado em Ajustes → Ordens"
    lim = ctx.limits.get(cur) or {}
    if lim.get("order") and amount > lim["order"]:
        return f"acima do teto por ordem ({fmt(lim['order'], cur)})"
    if order["mode"] == "real" and lim.get("day") and ctx.spent_today_minor + amount > lim["day"]:
        left = max(lim["day"] - ctx.spent_today_minor, 0)
        return f"teto do dia: já foram {fmt(ctx.spent_today_minor, cur)}, sobra {fmt(left, cur)}"
    return None


def echo_matches(order: dict, echo: dict) -> bool:
    """A tela repete símbolo, lado, valor e modo: confirma exatamente o que a pessoa viu."""
    return (echo.get("symbol") == order["symbol"] and echo.get("side") == order["side"]
            and echo.get("mode") == order["mode"] and echo.get("amount_minor") == amount_of(order))
