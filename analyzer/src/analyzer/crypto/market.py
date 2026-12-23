"""Cripto: OHLCV diário via ccxt (endpoints públicos) e índice Fear & Greed (alternative.me).

Só leitura. Nenhuma chave de API, nenhuma ordem.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

import ccxt
import pandas as pd

from analyzer import db
from analyzer.config import app_config
from analyzer.market.http import get

log = logging.getLogger(__name__)


def exchange() -> ccxt.Exchange:
    name = app_config()["market"].get("crypto_exchange", "binance")
    return getattr(ccxt, name)({"enableRateLimit": True})


def ohlcv(pair: str, days: int = 3000) -> pd.DataFrame:
    """Candles diários paginados (Binance devolve até 1000 por chamada)."""
    ex = exchange()
    since = ex.milliseconds() - days * 86_400_000
    rows: list[list] = []
    while True:
        batch = ex.fetch_ohlcv(pair, timeframe="1d", since=since, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        since = batch[-1][0] + 86_400_000
        if len(batch) < 1000:
            break
        time.sleep(ex.rateLimit / 1000)
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"]).drop_duplicates("ts")
    df.index = pd.to_datetime(df.pop("ts"), unit="ms")
    return df


def symbol_key(pair: str) -> str:
    return pair.replace("/", "")  # BTC/USDT -> BTCUSDT


def update_crypto() -> int:
    n = 0
    for pair in app_config()["market"]["crypto"]:
        df = ohlcv(pair)
        rows = [(symbol_key(pair), ts.to_pydatetime().replace(tzinfo=UTC), float(r.open), float(r.high),
                 float(r.low), float(r.close), float(r.volume)) for ts, r in df.iterrows()]
        n += db.execute_many(
            "INSERT INTO quotes (symbol, interval, ts, open, high, low, close, volume, source) "
            "VALUES (%s, '1d', %s, %s, %s, %s, %s, %s, 'ccxt') ON CONFLICT (symbol, interval, ts) DO UPDATE SET "
            "close = EXCLUDED.close, high = EXCLUDED.high, low = EXCLUDED.low, volume = EXCLUDED.volume", rows)
    try:
        n += update_brl_quotes()
    except Exception:  # sem par em BRL, a carteira só fica sem o valor atual do cripto
        log.warning("cotações de cripto em BRL falharam", exc_info=True)
    n += update_fear_greed()
    return n


BRL_PAIRS = {"BTC/BRL": "BTC", "ETH/BRL": "ETH"}  # gravadas com o símbolo do livro (compra recorrente)


def update_brl_quotes(days: int = 3000) -> int:
    """Candles diários em reais, para avaliar o cripto da carteira (ledger) pelas mesmas tabelas das ações."""
    last = {r["symbol"]: r["d"] for r in db.fetch_all(
        "SELECT symbol, max(ts) AS d FROM quotes WHERE interval = '1d' AND symbol = ANY(%s) GROUP BY symbol",
        (list(BRL_PAIRS.values()),))}
    n = 0
    for pair, sym in BRL_PAIRS.items():
        span = max((datetime.now(UTC) - last[sym]).days + 3, 3) if sym in last else days
        df = ohlcv(pair, min(span, days))
        rows = [(sym, ts.to_pydatetime().replace(tzinfo=UTC), float(r.open), float(r.high), float(r.low),
                 float(r.close), float(r.volume)) for ts, r in df.iterrows()]
        n += db.execute_many(
            "INSERT INTO quotes (symbol, interval, ts, open, high, low, close, volume, source) "
            "VALUES (%s, '1d', %s, %s, %s, %s, %s, %s, 'ccxt') ON CONFLICT (symbol, interval, ts) DO UPDATE SET "
            "close = EXCLUDED.close, high = EXCLUDED.high, low = EXCLUDED.low, volume = EXCLUDED.volume", rows)
    return n


def update_fear_greed(limit: int = 400) -> int:
    data = get("https://api.alternative.me/fng/", params={"limit": limit}).json()["data"]
    rows = [("fear_greed", datetime.fromtimestamp(int(d["timestamp"]), UTC).date(), float(d["value"]))
            for d in data]
    return db.execute_many("INSERT INTO macro_series (code, date, value) VALUES (%s, %s, %s) "
                           "ON CONFLICT (code, date) DO UPDATE SET value = EXCLUDED.value", rows)


def fear_greed_latest() -> dict | None:
    row = db.fetch_one("SELECT date, value FROM macro_series WHERE code = 'fear_greed' ORDER BY date DESC LIMIT 1")
    return {"date": row["date"].isoformat(), "value": float(row["value"])} if row else None
