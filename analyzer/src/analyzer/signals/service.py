"""Gera e grava sinais. Cada sinal só é publicado junto com um backtest salvo."""

from __future__ import annotations

import logging

import pandas as pd

from analyzer import db
from analyzer.backtest import dca
from analyzer.config import app_config
from analyzer.crypto.market import symbol_key
from analyzer.market import b3
from analyzer.signals import scoring

log = logging.getLogger(__name__)


def _fundamentals(symbol: str) -> dict:
    row = db.fetch_one("SELECT data FROM fundamentals WHERE symbol = %s ORDER BY as_of DESC LIMIT 1", (symbol,))
    return row["data"] if row else {}


def _fear_greed() -> pd.Series:
    rows = db.fetch_all("SELECT date, value FROM macro_series WHERE code = 'fear_greed' ORDER BY date")
    return pd.Series([float(r["value"]) for r in rows], index=pd.to_datetime([r["date"] for r in rows]),
                     dtype=float)


def _save(sig: scoring.Signal, score_series: pd.Series, close: pd.Series) -> bool:
    stats = dca.run(close, score_series)
    if not stats:
        log.info("sem histórico suficiente para backtest de %s; sinal não publicado", sig.symbol)
        return False
    bt = db.fetch_one("INSERT INTO backtests (rule, symbol, params, stats) VALUES (%s, %s, %s, %s) RETURNING id",
                      ("dca_por_zona_v1", sig.symbol, db.json({"multiplicadores": scoring.DCA_MULTIPLIER}),
                       db.json(stats)))
    db.execute("INSERT INTO signals (symbol, asset_class, zone, score, indicators, explanation, dca_hint, "
               "backtest_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
               (sig.symbol, sig.asset_class, sig.zone, sig.score, db.json(sig.indicators), sig.explanation,
                sig.dca_hint, bt["id"] if bt else None))
    return True


def update_signals() -> int:
    n = 0
    for group in ("acoes", "fiis", "etfs"):
        for symbol in b3.watchlist().get(group, []):
            close = b3.load_closes(symbol)
            if close.size < 260:
                continue
            sig = scoring.stock_signal(symbol, b3.asset_class_of(symbol), close, _fundamentals(symbol))
            if sig and _save(sig, scoring.stock_score_series(close)["score"], close):
                n += 1
    fg = _fear_greed()
    for pair in app_config()["market"]["crypto"]:
        symbol = symbol_key(pair)
        close = b3.load_closes(symbol, days=4000)
        if close.size < 260:
            continue
        close.index = close.index.tz_localize(None) if close.index.tz is not None else close.index
        sig = scoring.crypto_signal(symbol, close, fg)
        if sig and _save(sig, scoring.crypto_score_series(close, fg)["score"], close):
            n += 1
    return n


def latest_signals() -> list[dict]:
    rows = db.fetch_all("""
        SELECT DISTINCT ON (s.symbol) s.symbol, s.asset_class, s.zone, s.score, s.indicators, s.explanation,
               s.dca_hint, s.created_at, b.stats AS backtest
        FROM signals s LEFT JOIN backtests b ON b.id = s.backtest_id
        ORDER BY s.symbol, s.created_at DESC""")
    return [{**r, "score": float(r["score"]), "created_at": r["created_at"].isoformat()} for r in rows]
