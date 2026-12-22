"""Importa a posição exportada pela Área do Investidor da B3 (XLSX) ou um CSV simples.

A B3 não oferece API pública para pessoa física. No site investidor.b3.com.br:
Extratos > Posição > baixar Excel. Cada aba vira uma classe de ativo.

CSV simples (alternativa): colunas product,symbol,asset_class,value[,quantity,institution].
"""

from __future__ import annotations

import io
import unicodedata
import uuid

import pandas as pd

from analyzer import db

EXTERIOR_ETFS = {"IVVB11", "MUND11", "WRLD11", "VWRA11", "SPXI11", "NASD11", "ACWI11", "EURP11", "XINA11"}
RENDA_FIXA_ETFS = {"LFTB11", "IMAB11", "IB5M11", "B5P211", "FIXA11", "IRFM11"}
FII_ETFS = {"XFIX11"}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def _col(df: pd.DataFrame, *names: str) -> str | None:
    cols = {_norm(c): c for c in df.columns}
    for n in names:
        for k, original in cols.items():
            if n in k:
                return original
    return None


def classify(sheet: str, product: str, symbol: str | None) -> str:
    s, p, sym = _norm(sheet), _norm(product), (symbol or "").upper()
    if "tesouro" in s or "tesouro" in p:
        return "reserva" if "selic" in p else "renda_fixa_longa"
    if "etf" in s:
        if sym in EXTERIOR_ETFS:
            return "exterior"
        if sym in RENDA_FIXA_ETFS:
            return "renda_fixa_longa"
        if sym in FII_ETFS:
            return "fiis"
        return "acoes_brasil"
    if "bdr" in s:
        return "exterior"
    if "fii" in p or "imobili" in p or "fundo" in s and sym.endswith("11"):
        return "fiis"
    if "acoes" in s or "acao" in s:
        return "acoes_brasil"
    if "renda fixa" in s:
        return "reserva"
    if "previd" in p:
        return "previdencia"
    return "outros"


def parse_b3_xlsx(content: bytes) -> list[dict]:
    rows: list[dict] = []
    sheets = pd.read_excel(io.BytesIO(content), sheet_name=None)
    for sheet, df in sheets.items():
        if df.empty:
            continue
        c_prod = _col(df, "produto")
        c_value = _col(df, "valor atualizado", "valor liquido", "valor")
        if not c_prod or not c_value:
            continue
        c_sym = _col(df, "codigo de negociacao", "codigo")
        c_qty = _col(df, "quantidade")
        c_inst = _col(df, "instituicao")
        for _, r in df.iterrows():
            value = pd.to_numeric(r[c_value], errors="coerce")
            if pd.isna(value) or pd.isna(r[c_prod]) or _norm(r[c_prod]) in ("", "total"):
                continue
            sym = None if not c_sym or pd.isna(r[c_sym]) else str(r[c_sym]).strip()
            rows.append({
                "product": str(r[c_prod]).strip(),
                "symbol": sym,
                "asset_class": classify(sheet, str(r[c_prod]), sym),
                "institution": None if not c_inst or pd.isna(r[c_inst]) else str(r[c_inst]),
                "quantity": None if not c_qty else pd.to_numeric(r[c_qty], errors="coerce"),
                "value": float(value),
            })
    return rows


def parse_csv(content: bytes) -> list[dict]:
    df = pd.read_csv(io.BytesIO(content))
    required = {"product", "asset_class", "value"}
    if not required <= set(df.columns):
        raise ValueError(f"CSV precisa das colunas {sorted(required)}")
    return [{"product": r["product"], "symbol": r.get("symbol"), "asset_class": r["asset_class"],
             "institution": r.get("institution"), "quantity": r.get("quantity"), "value": float(r["value"])}
            for r in df.to_dict("records")]


def save(rows: list[dict]) -> str:
    import_id = str(uuid.uuid4())
    db.execute_many(
        "INSERT INTO portfolio_positions (import_id, product, symbol, asset_class, institution, quantity, value) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        [(import_id, r["product"], r.get("symbol"), r["asset_class"], r.get("institution"),
          None if r.get("quantity") is None or pd.isna(r.get("quantity")) else float(r["quantity"]), r["value"])
         for r in rows])
    return import_id


def latest_positions() -> list[dict]:
    rows = db.fetch_all("""
        SELECT product, symbol, asset_class, institution, quantity, value, imported_at FROM portfolio_positions
        WHERE import_id = (SELECT import_id FROM portfolio_positions ORDER BY imported_at DESC LIMIT 1)
        ORDER BY value DESC""")
    return [{**r, "quantity": float(r["quantity"]) if r["quantity"] is not None else None,
             "value": float(r["value"]), "imported_at": r["imported_at"].isoformat()} for r in rows]
