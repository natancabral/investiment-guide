from datetime import date

import pandas as pd
import pytest

from analyzer.planner import ir_bolsa
from analyzer.portfolio import purchases as pu

ROWS = [
    {"id": 1, "date": date(2026, 11, 3), "symbol": "BTLG11", "asset_class": "fiis", "quantity": 10, "price": 100.0, "fees": 1.0},
    {"id": 2, "date": date(2026, 12, 2), "symbol": "BTLG11", "asset_class": "fiis", "quantity": 5, "price": 94.0, "fees": 0.5},
    {"id": 3, "date": date(2026, 12, 2), "symbol": "Tesouro IPCA+ 2045", "asset_class": "ipca", "quantity": 0.5,
     "price": 1500.0, "fees": 0},
]


def test_average_price_matches_ir_bolsa():
    pos = {p["symbol"]: p for p in pu.positions(ROWS)}
    trades = pd.DataFrame([{"date": pd.Timestamp(r["date"]), "symbol": r["symbol"], "side": "C", "qty": r["quantity"],
                            "price": r["price"], "fees": r["fees"]} for r in ROWS[:2]])
    ir = {p["symbol"]: p for p in ir_bolsa.calculate(trades, {"BTLG11": "fii"})["posicao"]}
    assert pos["BTLG11"]["average_price"] == pytest.approx(ir["BTLG11"]["preco_medio"], abs=1e-4)
    assert pos["BTLG11"]["quantity"] == 15 and pos["Tesouro IPCA+ 2045"]["cost"] == 750.0


def test_by_month():
    months = pu.by_month(ROWS)
    assert months[0]["month"] == "2026-12" and months[0]["by_class"] == {"fiis": 470.5, "ipca": 750.0}


def test_classify_and_key():
    wl = {"fiis": ["BTLG11"]}
    assert pu.classify("BTLG11", wl, {}) == "fiis"
    assert pu.classify("IVVB11", wl, {}) == "exterior" and pu.classify("AAPL34", wl, {}) == "exterior"
    assert pu.classify("PETR4", wl, {}) == "acoes" and pu.classify("Tesouro IPCA+ 2045", wl, {}) == "ipca"
    assert pu.key("BOVA11 (ETF do Ibovespa)") == "BOVA11" and pu.key("Tesouro IPCA+ 2045") == "Tesouro IPCA+ 2045"


def test_parse_csv_keeps_only_buys():
    csv = b"date,symbol,side,qty,price,fees\n2026-12-01,BTLG11,C,3,95.5,0.1\n2026-12-02,PETR4,V,10,40,0\n"
    rows = pu.parse_b3(csv, "notas.csv", {"fiis": ["BTLG11"]}, {})
    assert rows == [{"date": date(2026, 12, 1), "symbol": "BTLG11", "asset_class": "fiis", "quantity": 3.0,
                     "price": 95.5, "fees": 0.1}]


def test_compare_with_plan():
    planned = [{"asset_class": "fiis", "name": "BTLG11", "amount": 500.0},
               {"asset_class": "acoes", "name": "BOVA11 (ETF do Ibovespa)", "amount": 500.0}]
    out = pu.compare(planned, ROWS[1:2] + [{"date": date(2026, 12, 3), "symbol": "PETR4", "asset_class": "acoes",
                                             "quantity": 2, "price": 40.0, "fees": 0}])
    by_class = {c["asset_class"]: c for c in out["by_class"]}
    assert by_class["fiis"]["diff"] == pytest.approx(-29.5) and by_class["acoes"]["bought"] == 80.0
    by_asset = {a["symbol"]: a for a in out["by_asset"]}
    assert by_asset["BOVA11"]["bought"] == 0 and by_asset["PETR4"]["planned"] == 0
    assert out["deviations"][0]["asset_class"] in ("fiis", "acoes")
