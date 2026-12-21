"""Histórico longo mensal (desde 2004): CDI, IPCA, Ibovespa, S&P 500 e dólar.

CDI e IPCA: Banco Central (SGS). Índices e câmbio: Yahoo. Guardado em disco por 7 dias.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from analyzer.config import ROOT
from analyzer.market.http import get

log = logging.getLogger(__name__)
CACHE = ROOT / "analyzer" / "data" / "history" / "monthly.json"
START = date(2004, 1, 1)


def _sgs(code: int) -> pd.Series:
    """Variação mensal (%) do SGS, como fração."""
    data = get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados",
               params={"formato": "json", "dataInicial": START.strftime("%d/%m/%Y"),
                       "dataFinal": date.today().strftime("%d/%m/%Y")}).json()
    return pd.Series({f"{d['data'][6:]}-{d['data'][3:5]}": float(d["valor"]) / 100 for d in data})


def _yahoo(symbol: str) -> pd.Series:
    """Fechamento de cada mês."""
    begin = datetime(START.year - 1, 12, 1, tzinfo=UTC)
    chart = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                params={"interval": "1mo", "period1": int(begin.timestamp()), "period2": int(time.time())},
                ).json()["chart"]["result"][0]
    # o carimbo pode cair nas últimas horas do mês anterior: soma 2 dias antes de tirar o mês
    months = [(datetime.fromtimestamp(t, UTC) + timedelta(days=2)).strftime("%Y-%m") for t in chart["timestamp"]]
    s = pd.Series(chart["indicators"]["quote"][0]["close"], index=months, dtype=float).dropna()
    return s[~s.index.duplicated(keep="last")]


def monthly_returns() -> pd.DataFrame:
    """Colunas cdi, ipca, ibov, sp500_brl; só meses completos e presentes em todas."""
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < 7 * 86400:
        return pd.DataFrame(json.loads(CACHE.read_text()))
    usd = _yahoo("BRL=X")
    df = pd.DataFrame({"cdi": _sgs(4391), "ipca": _sgs(433), "ibov": _yahoo("^BVSP").pct_change(),
                       "sp500_brl": (_yahoo("^GSPC") * usd).dropna().pct_change()}).sort_index()
    df = df[(df.index >= START.strftime("%Y-%m")) & (df.index < date.today().strftime("%Y-%m"))].dropna()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(df.to_dict()))
    return df


def stats(returns: pd.Series, ipca: pd.Series, window: int = 120) -> dict:
    """Retorno, oscilação, quedas e janelas móveis (padrão 10 anos) acima da inflação."""
    n = len(returns)
    wealth = (1 + returns).cumprod()
    peak = wealth.cummax().clip(lower=1)
    yearly = (1 + returns).rolling(12).apply(lambda x: x.prod(), raw=True).dropna() - 1
    real = (1 + returns) / (1 + ipca)
    w = min(window, n)
    windows = real.rolling(w).apply(lambda x: x.prod(), raw=True).dropna() ** (12 / w) - 1
    nominal = wealth.iloc[-1] ** (12 / n) - 1
    return {
        "since": returns.index[0], "until": returns.index[-1], "nominal": float(nominal),
        "real": float(real.prod() ** (12 / n) - 1), "volatility": float(returns.std() * 12 ** 0.5),
        "max_drop": float((wealth / peak - 1).min()), "worst_12m": float(yearly.min()), "best_12m": float(yearly.max()),
        "window_years": w // 12, "p10": float(windows.quantile(0.10)), "p50": float(windows.median()),
        "p90": float(windows.quantile(0.90)),
    }


def summary() -> dict[str, dict]:
    """Vazio se as fontes estiverem fora do ar: o plano usa então hipóteses fixas."""
    try:
        df = monthly_returns()
        return {k: stats(df[k], df["ipca"]) for k in ("cdi", "ibov", "sp500_brl")}
    except Exception as exc:
        log.warning("histórico longo indisponível: %s", exc)
        return {}


def monthly_columns() -> dict[str, list[float]]:
    """Retornos mensais por coluna (para a simulação do Plano de Ação); vazio se as fontes estiverem fora do ar."""
    try:
        df = monthly_returns()
        return {k: [float(x) for x in df[k]] for k in ("cdi", "ipca", "ibov", "sp500_brl")}
    except Exception as exc:
        log.warning("histórico mensal indisponível: %s", exc)
        return {}
