"""Taxas e preços do Tesouro Direto (CSV público do Tesouro Transparente, atualizado em D-1)."""

from __future__ import annotations

import io
from datetime import date, timedelta

import pandas as pd

from analyzer import db
from analyzer.market.http import get

CSV_URL = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
           "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")


def parse(csv_bytes: bytes, since: date) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(csv_bytes), sep=";", decimal=",", encoding="latin-1")
    df.columns = ["tipo", "vencimento", "data", "taxa_compra", "taxa_venda", "pu_compra", "pu_venda", "pu_base"]
    df["vencimento"] = pd.to_datetime(df["vencimento"], format="%d/%m/%Y").dt.date
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y").dt.date
    df = df[(df["data"] >= since) & (df["vencimento"] > date.today())]
    df["bond"] = df["tipo"] + " " + pd.to_datetime(df["vencimento"]).dt.year.astype(str)
    return df


def update_tesouro(days: int = 400) -> int:
    df = parse(get(CSV_URL, timeout=120).content, date.today() - timedelta(days=days))
    rows = [(r.bond, r.vencimento, r.data, _f(r.taxa_compra), _f(r.taxa_venda), _f(r.pu_compra),
             _f(r.pu_venda)) for r in df.itertuples()]
    return db.execute_many(
        "INSERT INTO treasury_rates (bond, maturity, date, buy_rate, sell_rate, buy_price, sell_price) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (bond, maturity, date) DO UPDATE SET "
        "buy_rate = EXCLUDED.buy_rate, sell_rate = EXCLUDED.sell_rate, buy_price = EXCLUDED.buy_price, "
        "sell_price = EXCLUDED.sell_price", rows)


def _f(v) -> float | None:
    return None if pd.isna(v) else float(v)


def latest() -> list[dict]:
    rows = db.fetch_all("""
        SELECT DISTINCT ON (bond, maturity) bond, maturity, date, buy_rate, sell_rate, buy_price, sell_price
        FROM treasury_rates ORDER BY bond, maturity, date DESC""")
    return [{k: (v.isoformat() if hasattr(v, "isoformat") else (float(v) if v is not None and k != "bond" else v))
             for k, v in r.items()} for r in rows]
