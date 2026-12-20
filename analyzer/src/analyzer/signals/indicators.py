"""Indicadores técnicos vetorizados (pandas). Sem lookahead: cada valor usa só dados até a data."""

from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """RSI de Wilder."""
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def drawdown(s: pd.Series, window: int = 252) -> pd.Series:
    """Queda em relação à máxima da janela (0 a -1)."""
    return s / s.rolling(window, min_periods=20).max() - 1


def range_percentile(s: pd.Series, window: int = 1260) -> pd.Series:
    """Posição do preço no intervalo mín–máx da janela (0 = mínima, 1 = máxima)."""
    lo = s.rolling(window, min_periods=250).min()
    hi = s.rolling(window, min_periods=250).max()
    return (s - lo) / (hi - lo).replace(0, np.nan)


def volatility(s: pd.Series, n: int = 63) -> pd.Series:
    return s.pct_change().rolling(n).std() * np.sqrt(252)


def weekly(s: pd.Series) -> pd.Series:
    return s.resample("W").last().dropna()
