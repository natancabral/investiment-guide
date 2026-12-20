"""Desvio da carteira real contra a alocação-alvo (config/app.yaml: portfolio_target)."""

from __future__ import annotations


def deviations(values_by_class: dict[str, float], target: dict[str, float], band: float = 0.05) -> list[dict]:
    total = sum(values_by_class.values())
    classes = sorted(set(target) | set(values_by_class))
    out = []
    for c in classes:
        actual = values_by_class.get(c, 0.0) / total if total else 0.0
        goal = target.get(c, 0.0)
        diff = actual - goal
        out.append({
            "asset_class": c,
            "value": round(values_by_class.get(c, 0.0), 2),
            "actual": round(actual, 4),
            "target": goal,
            "diff": round(diff, 4),
            "out_of_band": abs(diff) > band,
            # quanto do próximo aporte iria para esta classe para reduzir o desvio (só informativo)
            "gap_value": round(max(goal * total - values_by_class.get(c, 0.0), 0), 2),
        })
    return sorted(out, key=lambda r: abs(r["diff"]), reverse=True)
