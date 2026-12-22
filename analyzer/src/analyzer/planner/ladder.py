"""Escada de Tesouro IPCA+: a parte de IPCA+ dividida em vencimentos escalonados até o fim do prazo.

Em vez de um título só, cada degrau vence numa data diferente. Isso reduz a duration média (o extrato oscila
menos com os juros), trava taxas de várias pontas da curva e devolve dinheiro aos poucos, que pode ser
reaplicado ou usado. O risco de cada degrau vem de valuation.bond_risk; o da escada é a média ponderada.
"""

from __future__ import annotations

from datetime import date, timedelta

from analyzer.planner import valuation

MAX_RUNGS = 4


def candidates(bonds: list[dict], horizon_end: date, today: date | None = None) -> list[dict]:
    today = today or date.today()
    return sorted((b for b in bonds if b["bond"].startswith("Tesouro IPCA+ ") and "Semestrais" not in b["bond"]
                   and b.get("buy_price") and b.get("buy_rate")
                   and today < date.fromisoformat(b["maturity"]) <= horizon_end),
                  key=lambda b: b["maturity"])


def pick(options: list[dict], horizon_end: date, rungs: int, today: date | None = None) -> list[dict]:
    """Vencimentos mais próximos de datas igualmente espaçadas até o fim do prazo, sem repetir."""
    today = today or date.today()
    span = (horizon_end - today).days
    chosen: list[dict] = []
    for i in range(1, rungs + 1):
        target = today + timedelta(days=span * i / rungs)
        left = [b for b in options if b not in chosen]
        if not left:
            break
        chosen.append(min(left, key=lambda b: abs((date.fromisoformat(b["maturity"]) - target).days)))
    return sorted(chosen, key=lambda b: b["maturity"])


def build(bonds: list[dict], amount: float, horizon_end: date, rungs: int = MAX_RUNGS,
          today: date | None = None) -> dict | None:
    """None quando não há pelo menos 2 vencimentos de IPCA+ dentro do prazo."""
    options = candidates(bonds, horizon_end, today)
    chosen = pick(options, horizon_end, min(rungs, len(options)), today)
    if len(chosen) < 2:
        return None
    w = 1 / len(chosen)
    steps = []
    for b in chosen:
        risk = valuation.bond_risk(b, today)
        steps.append({"bond": b["bond"], "maturity": b["maturity"], "rate": b["buy_rate"] / 100, "weight": round(w, 4),
                      "amount": round(amount * w, 2), "price": b["buy_price"], "duration": risk["duration"],
                      "modified_duration": risk["modified_duration"], "up_1pp": risk["up_1pp"]})
    longest = max(steps, key=lambda s: s["duration"])
    return {
        "rungs": steps,
        "amount": round(amount, 2),
        "rate": round(sum(s["rate"] * s["weight"] for s in steps), 4),
        "duration": round(sum(s["duration"] * s["weight"] for s in steps), 2),
        "up_1pp": round(sum(s["up_1pp"] * s["weight"] for s in steps), 4),
        "single": {"bond": longest["bond"], "duration": longest["duration"], "up_1pp": longest["up_1pp"],
                   "rate": longest["rate"]},
    }
