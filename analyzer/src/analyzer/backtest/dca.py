"""Backtest da regra de DCA ponderado pela zona contra o DCA fixo.

Aporte no primeiro pregão de cada mês. O multiplicador usa o escore da véspera
(sem lookahead). Mede custo médio e valor final por real investido. Não inclui
custos, impostos nem câmbio.
"""

from __future__ import annotations

import pandas as pd

from analyzer.signals.scoring import DCA_MULTIPLIER, zone_of


def run(close: pd.Series, score: pd.Series, base: float = 1000.0) -> dict:
    df = pd.DataFrame({"close": close, "score": score.shift(1)}).dropna()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    if len(df) < 300:
        return {}
    first_days = df.groupby(df.index.to_period("M")).head(1)
    fixed_units = weighted_units = fixed_cash = weighted_cash = 0.0
    zones = {"barato": 0, "neutro": 0, "caro": 0}
    for _, row in first_days.iterrows():
        z = zone_of(row.score)
        zones[z] += 1
        amount = base * DCA_MULTIPLIER[z]
        fixed_units += base / row.close
        fixed_cash += base
        weighted_units += amount / row.close
        weighted_cash += amount
    last = float(df.close.iloc[-1])
    fixed_value, weighted_value = fixed_units * last, weighted_units * last
    return {
        "inicio": first_days.index[0].date().isoformat(),
        "fim": df.index[-1].date().isoformat(),
        "meses": len(first_days),
        "zonas": zones,
        "dca_fixo": {"investido": round(fixed_cash, 2), "valor_final": round(fixed_value, 2),
                     "custo_medio": round(fixed_cash / fixed_units, 4),
                     "multiplo": round(fixed_value / fixed_cash, 4)},
        "dca_por_zona": {"investido": round(weighted_cash, 2), "valor_final": round(weighted_value, 2),
                         "custo_medio": round(weighted_cash / weighted_units, 4),
                         "multiplo": round(weighted_value / weighted_cash, 4)},
        "melhora_custo_medio": round(1 - (weighted_cash / weighted_units) / (fixed_cash / fixed_units), 4),
    }
