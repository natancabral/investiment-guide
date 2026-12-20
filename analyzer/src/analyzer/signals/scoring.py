"""Escore de zona (−100 caro … +100 barato) para ações/FIIs/ETFs e para BTC/ETH.

O escore é uma régua de preço relativo ao próprio histórico. Não prevê retorno, não
olha fundamento de negócio e não é recomendação. Cada componente vira uma frase de
explicação para o dashboard.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from analyzer.signals import indicators as ind

BARATO, CARO = 25.0, -25.0
HALVINGS = [pd.Timestamp("2012-11-28"), pd.Timestamp("2016-07-09"), pd.Timestamp("2020-05-11"),
            pd.Timestamp("2024-04-20")]


def zone_of(score: float) -> str:
    return "barato" if score >= BARATO else "caro" if score <= CARO else "neutro"


def _lin(x: pd.Series, at_plus: float, at_minus: float) -> pd.Series:
    """Mapeia x linearmente: x=at_plus → +100, x=at_minus → −100, com saturação."""
    return ((x - (at_plus + at_minus) / 2) / ((at_plus - at_minus) / 2) * 100).clip(-100, 100)


def stock_score_series(close: pd.Series) -> pd.DataFrame:
    mm200 = ind.sma(close, 200)
    dev = close / mm200 - 1
    r = ind.rsi(close)
    dd = ind.drawdown(close)
    pct = ind.range_percentile(close)
    parts = pd.DataFrame({
        "mm200": _lin(dev, -0.20, 0.20),   # 20% abaixo da MM200 = +100
        "rsi": _lin(r, 30, 70),            # RSI 30 = +100, 70 = −100
        "faixa5a": _lin(pct, 0.0, 1.0),    # na mínima de 5 anos = +100
        "drawdown": _lin(dd, -0.35, 0.0),  # 35% abaixo da máxima de 12m = +100
    })
    weights = {"mm200": 0.35, "rsi": 0.25, "faixa5a": 0.20, "drawdown": 0.20}
    score = sum(parts[k].fillna(0) * w for k, w in weights.items())
    out = parts.assign(score=score, close=close, mm200_value=mm200, dev=dev, rsi_value=r, drawdown_value=dd,
                       pct_value=pct, vol=ind.volatility(close))
    return out[mm200.notna()]


def crypto_score_series(close: pd.Series, fear_greed: pd.Series | None = None) -> pd.DataFrame:
    mm200w = ind.sma(close, 1400)              # ~200 semanas
    mm200d = ind.sma(close, 200)
    mayer = close / mm200d
    ratio_200w = close / mm200w
    rsi_w = ind.rsi(ind.weekly(close)).reindex(close.index, method="ffill")
    parts = pd.DataFrame({
        "mm200s": _lin(ratio_200w, 1.0, 3.0),   # na MM de 200 semanas = +100; 3× acima = −100
        "mayer": _lin(mayer, 0.8, 2.4),         # faixas clássicas do Mayer Multiple
        "rsi_semanal": _lin(rsi_w, 30, 80),
    })
    weights = {"mm200s": 0.4, "mayer": 0.35, "rsi_semanal": 0.25}
    if fear_greed is not None and not fear_greed.empty:
        fg = fear_greed.reindex(close.index, method="ffill")
        parts["fear_greed"] = _lin(fg, 15, 85)  # medo extremo = +100
        weights = {"mm200s": 0.35, "mayer": 0.30, "rsi_semanal": 0.15, "fear_greed": 0.20}
    score = sum(parts[k].fillna(0) * w for k, w in weights.items())
    out = parts.assign(score=score, close=close, mayer_value=mayer, ratio_200w=ratio_200w, rsi_w_value=rsi_w,
                       mm200d_value=mm200d, mm200w_value=mm200w)
    return out[mm200d.notna()]


def halving_phase(ts: pd.Timestamp) -> dict:
    last = max(h for h in HALVINGS if h <= ts)
    months = (ts - last).days / 30.44
    return {"ultimo_halving": last.date().isoformat(), "meses_desde": round(months, 1),
            "fase": "pós-halving (0–18m)" if months < 18 else "meio do ciclo (18–36m)" if months < 36
            else "pré-halving (36m+)"}


DCA_MULTIPLIER = {"barato": 1.5, "neutro": 1.0, "caro": 0.5}


@dataclass
class Signal:
    symbol: str
    asset_class: str
    zone: str
    score: float
    indicators: dict
    explanation: str
    dca_hint: str | None = None


def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%".replace(".", ",")


def _br(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def stock_signal(symbol: str, asset_class: str, close: pd.Series, fundamentals: dict | None = None) -> Signal | None:
    df = stock_score_series(close)
    if df.empty:
        return None
    last = df.iloc[-1]
    score = float(last.score)
    zone = zone_of(score)
    lines = [
        f"Preço {_pct(last.dev)} em relação à média de 200 dias.",
        f"RSI(14) em {last.rsi_value:.0f} ({'sobrevendido' if last.rsi_value < 30 else 'sobrecomprado' if last.rsi_value > 70 else 'faixa neutra'}).",
        f"{_pct(last.drawdown_value)} da máxima de 12 meses.",
    ]
    if not np.isnan(last.pct_value):
        lines.append(f"Na faixa de 5 anos, está em {last.pct_value * 100:.0f}% (0% = mínima, 100% = máxima).")
    f = fundamentals or {}
    if f.get("pl"):
        lines.append(f"P/L {_br(f['pl'], 1)}" + (f", P/VP {_br(f['pvp'])}" if f.get("pvp") else "")
                     + (f", DY 12m {_br(f['dy_12m'] * 100, 1)}%" if f.get("dy_12m") else "") + ".")
    indicators = {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in last.items()}
    indicators["fundamentos"] = f
    return Signal(symbol, asset_class, zone, round(score, 2), indicators, " ".join(lines),
                  dca_hint=_dca_text(zone))


def crypto_signal(symbol: str, close: pd.Series, fear_greed: pd.Series | None = None) -> Signal | None:
    df = crypto_score_series(close, fear_greed)
    if df.empty:
        return None
    last = df.iloc[-1]
    score = float(last.score)
    zone = zone_of(score)
    phase = halving_phase(df.index[-1])
    lines = [f"Mayer Multiple em {_br(last.mayer_value)} (abaixo de 0,8 historicamente barato; acima de 2,4 caro)."]
    if not np.isnan(last.ratio_200w):
        lines.append(f"Preço {_br(last.ratio_200w)}× a média de 200 semanas.")
    if not np.isnan(last.rsi_w_value):
        lines.append(f"RSI semanal em {last.rsi_w_value:.0f}.")
    if "fear_greed" in df.columns and fear_greed is not None and not fear_greed.empty:
        lines.append(f"Fear & Greed em {fear_greed.iloc[-1]:.0f}/100.")
    lines.append(f"Ciclo: {phase['meses_desde']:.0f} meses desde o halving de {phase['ultimo_halving']} "
                 f"({phase['fase']}).")
    indicators = {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in last.items()}
    indicators["halving"] = phase
    return Signal(symbol, "cripto", zone, round(score, 2), indicators, " ".join(lines), dca_hint=_dca_text(zone))


def _dca_text(zone: str) -> str:
    m = DCA_MULTIPLIER[zone]
    if m > 1:
        return f"Regra de DCA da plataforma: zona barata → {m:g}× o aporte padrão que você definir."
    if m < 1:
        return f"Regra de DCA da plataforma: zona cara → {m:g}× o aporte padrão (ou só manter)."
    return "Regra de DCA da plataforma: zona neutra → aporte padrão."
