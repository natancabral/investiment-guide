"""Banco e cotações do livro de movimentações (as regras ficam em portfolio/ledger.py)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, timedelta

import pandas as pd

from analyzer import db
from analyzer.portfolio import ledger

log = logging.getLogger(__name__)

Kinds = Callable[[set[str]], dict[str, str | None]]


def _row(r: dict) -> dict:
    return {**r, "quantity": float(r["quantity"]), "price": float(r["price"]), "fees": float(r["fees"])}


def rows() -> list[dict]:
    return [_row(r) for r in db.fetch_all("SELECT * FROM ledger ORDER BY date, id")]


def income_rows() -> list[dict]:
    out = db.fetch_all("SELECT * FROM ledger_income ORDER BY date DESC, id DESC")
    return [{**r, "date": r["date"].isoformat(), "value": float(r["value"]),
             "quantity": float(r["quantity"]) if r["quantity"] is not None else None,
             "unit_value": float(r["unit_value"]) if r["unit_value"] is not None else None,
             "created_at": r["created_at"].isoformat()} for r in out]


def insert(movs: list[dict]) -> int:
    return db.execute_many(
        "INSERT INTO ledger (date, symbol, kind, quantity, price, fees, asset_class, broker, source, origin) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [(m["date"], m["symbol"], m["kind"], m["quantity"], m.get("price") or 0, m.get("fees") or 0, m["asset_class"],
          m.get("broker"), m.get("source") or "manual", m.get("origin")) for m in movs])


def delete(ledger_id: int) -> None:
    db.execute("DELETE FROM ledger WHERE id = %s", (ledger_id,))


def clear() -> None:
    db.execute("DELETE FROM ledger")
    db.execute("DELETE FROM ledger_income")


def _with_class(movs: list[dict], kinds: Kinds) -> list[dict]:
    known = {r["symbol"]: r["asset_class"] for r in db.fetch_all("SELECT DISTINCT ON (symbol) symbol, asset_class "
                                                                  "FROM ledger ORDER BY symbol, id DESC")}
    todo = {m["symbol"] for m in movs} - set(known)
    found = kinds(todo) if todo else {}
    return [{**m, "asset_class": m.get("asset_class") or known.get(m["symbol"])
             or ledger.asset_class(m["symbol"], found.get(m["symbol"]))} for m in movs]


def import_statement(content: bytes, kinds: Kinds) -> dict:
    """Lê um extrato da B3 e grava o que é novo. Devolve o resumo para a tela."""
    parsed = ledger.interpret(ledger.read_rows(content))
    existing = rows()
    split_movs, problems = ledger.resolve_events(parsed["movs"], parsed["events"], existing)
    new, replaced = ledger.dedup(parsed["movs"] + split_movs, existing)
    if replaced:
        db.execute("DELETE FROM ledger WHERE id = ANY(%s)", (replaced,))
    added = insert(_with_class(new, kinds))
    income_before = db.fetch_one("SELECT count(*) AS n FROM ledger_income")["n"]
    db.execute_many(
        "INSERT INTO ledger_income (date, symbol, kind, quantity, unit_value, value, broker) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        [(i["date"], i["symbol"], i["kind"], i["quantity"], i["unit_value"], i["value"], i["broker"])
         for i in parsed["income"]])
    income_added = db.fetch_one("SELECT count(*) AS n FROM ledger_income")["n"] - income_before
    unpriced = sorted({m["symbol"] for m in new if m["kind"] in ("compra", "venda") and not m["price"]})
    if unpriced:
        problems.append("sem preço (confira e lance à mão): " + ", ".join(unpriced))
    return {"format": parsed["format"], "found": len(parsed["movs"]) + len(split_movs), "added": added,
            "skipped": len(parsed["movs"]) + len(split_movs) - len(new), "replaced_manual": len(replaced),
            "income_found": len(parsed["income"]), "income_added": income_added,
            "ignored": parsed["ignored"], "problems": problems}


# ---------------------------------------------------------------- cotações

def symbols() -> list[str]:
    return [r["symbol"] for r in db.fetch_all("SELECT DISTINCT symbol FROM ledger ORDER BY symbol")]


def update_quotes(only: list[str] | None = None) -> int:
    """Histórico diário (Yahoo) dos papéis do livro, desde a primeira linha de cada um, e os eventos que faltam."""
    import yfinance as yf

    from analyzer.market import b3

    # cripto (compra recorrente) não está no Yahoo/B3: o preço em BRL vem de crypto.market.update_brl_quotes
    firsts = {r["symbol"]: r["d"] for r in db.fetch_all(
        "SELECT symbol, min(date) AS d FROM ledger WHERE asset_class <> 'cripto' GROUP BY symbol")}
    lasts = {r["symbol"]: r["d"].date() for r in db.fetch_all(
        "SELECT symbol, max(ts) AS d FROM quotes WHERE interval = '1d' AND symbol = ANY(%s) GROUP BY symbol",
        (list(firsts),))}
    n = 0
    splits: dict[str, list[tuple[date, float]]] = {}
    for sym, first in firsts.items():
        if only and sym not in only:
            continue
        start = (lasts[sym] - timedelta(days=7)) if sym in lasts and lasts[sym] > first else first - timedelta(days=7)
        try:
            t = yf.Ticker(b3.yahoo_symbol(sym))
            df = t.history(start=start, interval="1d", auto_adjust=False)
            if not df.empty:
                df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
                df.index = pd.to_datetime(df.index).tz_localize(None)
                n += b3.save_history(sym, df)
            s = t.splits
            if s is not None and len(s):
                splits[sym] = [(pd.Timestamp(d).date(), float(v)) for d, v in s.items()]
        except Exception as exc:
            log.warning("cotação do livro falhou para %s: %s", sym, exc)
    extra = ledger.missing_splits(rows(), splits)
    if extra:
        known = {r["symbol"]: r["asset_class"] for r in db.fetch_all(
            "SELECT DISTINCT ON (symbol) symbol, asset_class FROM ledger ORDER BY symbol, id DESC")}
        insert([{**e, "asset_class": known[e["symbol"]]} for e in extra])
        log.info("livro: %d eventos do Yahoo acrescentados", len(extra))
    return n


def closes(syms: list[str]) -> dict[str, pd.Series]:
    if not syms:
        return {}
    out: dict[str, list] = {}
    for r in db.fetch_all("SELECT symbol, ts, close FROM quotes WHERE interval = '1d' AND symbol = ANY(%s) ORDER BY ts",
                          (syms,)):
        out.setdefault(r["symbol"], []).append((r["ts"], float(r["close"])))
    return {s: pd.Series([v for _, v in pts], index=pd.to_datetime([t.date() for t, _ in pts]), dtype=float)
            for s, pts in out.items()}


def last_prices(syms: list[str]) -> dict[str, tuple[date, float, float]]:
    if not syms:
        return {}
    rs = db.fetch_all("""
        SELECT symbol, ts, close FROM (
          SELECT symbol, ts, close, row_number() OVER (PARTITION BY symbol ORDER BY ts DESC) AS n
          FROM quotes WHERE interval = '1d' AND symbol = ANY(%s)) q WHERE n <= 2 ORDER BY symbol, ts DESC""", (syms,))
    out: dict[str, list] = {}
    for r in rs:
        out.setdefault(r["symbol"], []).append(r)
    return {s: (v[0]["ts"].date(), float(v[0]["close"]), float(v[1]["close"]) if len(v) > 1 else float(v[0]["close"]))
            for s, v in out.items()}


# ---------------------------------------------------------------- visão da carteira

def summary(target: dict[str, float], snapshot: list[dict]) -> dict:
    """Carteira montada pelo livro, valorizada pela última cotação.

    O que o livro não acompanha (Tesouro, CDB, previdência, fundos sem código) vem da última foto importada da
    Posição da B3; papéis com código na foto ficam de fora para não contar duas vezes."""
    from analyzer.planner import rebalance

    all_rows = rows()
    calc = ledger.positions(all_rows)
    open_syms = [p["symbol"] for p in calc["positions"] if p["quantity"] > 0]
    valued = ledger.value_positions(calc["positions"], last_prices(open_syms))
    # com o livro preenchido, papel com código vem dele; sem livro, a foto inteira vale
    others = [{"symbol": o.get("symbol"), "product": o["product"], "asset_class": o["asset_class"], "value": o["value"],
               "institution": o.get("institution"), "imported_at": o.get("imported_at")}
              for o in snapshot if not (all_rows and o.get("symbol") and ledger.ticker_of(o["symbol"]))]
    by_class: dict[str, float] = {}
    for p in valued:
        by_class[p["asset_class"]] = by_class.get(p["asset_class"], 0.0) + (p["value"] if p["value"] is not None else p["cost"])
    for o in others:
        by_class[o["asset_class"]] = by_class.get(o["asset_class"], 0.0) + o["value"]
    total = sum(by_class.values())
    stocks_value = sum(p["value"] if p["value"] is not None else p["cost"] for p in valued)
    stocks_cost = sum(p["cost"] for p in valued)
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    income = income_rows()
    gains = sorted((p for p in valued if p["gain_pct"] is not None), key=lambda p: p["gain_pct"])
    return {
        "has_ledger": bool(all_rows),
        "positions": valued,
        "closed": [p for p in calc["positions"] if p["quantity"] == 0],
        "others": others,
        "warnings": calc["warnings"],
        "total": round(total, 2),
        "stocks": {"value": round(stocks_value, 2), "cost": round(stocks_cost, 2),
                   "gain": round(stocks_value - stocks_cost, 2),
                   "gain_pct": (stocks_value / stocks_cost - 1) if stocks_cost else None,
                   "realized": round(sum(p["realized"] for p in calc["positions"]), 2),
                   "in_profit": sum(1 for p in gains if p["gain_pct"] > 0), "count": len(valued)},
        "best": gains[-1] if gains else None,
        "worst": gains[0] if gains else None,
        "income_12m": round(sum(i["value"] for i in income if i["date"] >= year_ago), 2),
        "allocation": rebalance.deviations(by_class, target) if by_class else [],
        "target": target,
    }
