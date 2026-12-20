"""Cotações e fundamentos de ações, FIIs e ETFs da B3.

- Histórico diário: yfinance (sufixo .SA), sem chave.
- Cotação atual e fundamentos: brapi.dev (BRAPI_TOKEN opcional; sem token só alguns tickers de teste).
- Índices e câmbio: yfinance (^BVSP, USDBRL=X).
"""

from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import yfinance as yf

from analyzer import db
from analyzer.config import app_config, secret
from analyzer.market import cotahist
from analyzer.market.http import get

log = logging.getLogger(__name__)
INDICES = {"IBOV": "^BVSP", "USDBRL": "USDBRL=X", "SP500": "^GSPC"}


def watchlist() -> dict[str, list[str]]:
    return app_config()["market"]["watchlist"]


def asset_class_of(symbol: str) -> str:
    for cls, symbols in watchlist().items():
        if symbol in symbols:
            return {"acoes": "acao", "fiis": "fii", "etfs": "etf"}[cls]
    return "indice" if symbol in INDICES else "acao"


def yahoo_symbol(symbol: str) -> str:
    return INDICES.get(symbol, f"{symbol}.SA")


def history(symbol: str, period: str = "5y") -> pd.DataFrame:
    df = yf.Ticker(yahoo_symbol(symbol)).history(period=period, interval="1d", auto_adjust=False)
    if df.empty:
        return df
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def save_history(symbol: str, df: pd.DataFrame, source: str = "yfinance") -> int:
    rows = [(symbol, ts.to_pydatetime(), _n(r.open), _n(r.high), _n(r.low), float(r.close), _n(r.volume), source)
            for ts, r in df.iterrows() if pd.notna(r.close)]
    return db.execute_many(
        "INSERT INTO quotes (symbol, interval, ts, open, high, low, close, volume, source) "
        "VALUES (%s, '1d', %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (symbol, interval, ts) DO UPDATE SET "
        "close = EXCLUDED.close, high = EXCLUDED.high, low = EXCLUDED.low, volume = EXCLUDED.volume", rows)


def _n(v) -> float | None:
    return None if pd.isna(v) else float(v)


def brapi_quote(symbols: list[str]) -> list[dict]:
    """Cotação atual pela brapi. O plano grátis aceita um ativo por consulta."""
    base = app_config()["market"]["brapi_base_url"]
    token = secret("BRAPI_TOKEN")
    out = []
    for s in symbols:
        params = {"fundamental": "true", "dividends": "false"}
        if token:
            params["token"] = token
        try:
            data = get(f"{base}/quote/{s}", params=params, retries=2).json()
            out.extend(data.get("results", []))
        except Exception as exc:  # sem token, a maioria dos tickers responde 401
            log.info("brapi sem dados para %s: %s", s, exc)
    return out


def fundamentals(symbol: str) -> dict:
    """Fundamentos básicos via yfinance (P/L, P/VP, DY). Melhor esforço."""
    try:
        info = yf.Ticker(yahoo_symbol(symbol)).info
    except Exception as exc:
        log.info("fundamentos indisponíveis para %s: %s", symbol, exc)
        return {}
    keys = {"trailingPE": "pl", "priceToBook": "pvp", "dividendYield": "dy", "trailingAnnualDividendYield": "dy_12m",
            "marketCap": "market_cap", "sector": "setor", "longName": "nome", "returnOnEquity": "roe"}
    return {v: info.get(k) for k, v in keys.items() if info.get(k) is not None}


def update_quotes(period: str = "5y") -> int:
    n = 0
    symbols = [s for group in watchlist().values() for s in group] + list(INDICES)
    for s in symbols:
        try:
            df = history(s, period)
            n += save_history(s, df)
        except Exception as exc:
            log.warning("histórico falhou para %s: %s", s, exc)
    return n


def validate_with_b3(year: int | None = None) -> int:
    """Compara o histórico salvo do ano com o COTAHIST oficial e corrige os pontos errados."""
    year = year or date.today().year
    symbols = {s for group in watchlist().values() for s in group}
    official = cotahist.load(year, symbols)
    fixed_total = 0
    for symbol, grp in official.groupby("symbol"):
        rows = db.fetch_all("SELECT ts, close FROM quotes WHERE symbol = %s AND interval = '1d' "
                            "AND ts >= %s ORDER BY ts", (symbol, date(year, 1, 1)))
        if not rows:
            continue
        yahoo = pd.Series([float(r["close"]) for r in rows],
                          index=pd.to_datetime([r["ts"].date() for r in rows]))
        stamps = dict(zip(yahoo.index, [r["ts"] for r in rows], strict=True))
        fixed, bad = cotahist.fix_outliers(yahoo, grp.set_index("date")["close"])
        for day in bad:
            log.warning("%s %s: Yahoo %.2f corrigido pela B3 para %.2f", symbol, day.date(), yahoo[day], fixed[day])
            # o OHLC do dia também é suspeito: zera e deixa só o fechamento
            db.execute("UPDATE quotes SET open = %s, high = %s, low = %s, close = %s, source = 'b3' "
                       "WHERE symbol = %s AND interval = '1d' AND ts = %s",
                       (*[float(fixed[day])] * 4, symbol, stamps[day]))
        fixed_total += len(bad)
    return fixed_total


def update_fundamentals() -> int:
    n = 0
    for group in ("acoes", "fiis", "etfs"):
        for s in watchlist().get(group, []):
            data = fundamentals(s)
            if data:
                db.execute("INSERT INTO fundamentals (symbol, as_of, data, source) VALUES (%s, %s, %s, 'yfinance') "
                           "ON CONFLICT (symbol, as_of) DO UPDATE SET data = EXCLUDED.data",
                           (s, date.today(), db.json(data)))
                n += 1
    return n


def load_closes(symbol: str, days: int = 1900) -> pd.Series:
    rows = db.fetch_all("SELECT ts, close FROM quotes WHERE symbol = %s AND interval = '1d' "
                        "AND ts >= now() - make_interval(days => %s) ORDER BY ts", (symbol, days))
    return pd.Series([float(r["close"]) for r in rows], index=pd.to_datetime([r["ts"] for r in rows]),
                     name=symbol, dtype=float)
