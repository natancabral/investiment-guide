from datetime import date

import pytest

from analyzer.planner import valuation as v


def test_easter_and_moving_holidays():
    assert v.easter(2025) == date(2025, 4, 20) and v.easter(2026) == date(2026, 4, 5)
    h = v.holidays(2026)
    for d in (date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3), date(2026, 6, 4), date(2026, 11, 20)):
        assert d in h
    assert date(2023, 11, 20) not in v.holidays(2023)


def test_business_days_skip_weekends_and_holidays():
    assert v.business_days(date(2026, 2, 16), date(2026, 2, 19)) == 1  # carnaval seg e ter
    assert v.business_days(date(2026, 1, 5), date(2026, 1, 12)) == 5
    assert v.business_days(date(2026, 1, 12), date(2026, 1, 5)) == 0


def test_bond_risk_zero_coupon():
    today, maturity = date(2027, 1, 4), "2037-01-01"
    t = v.business_days(today, date(2037, 1, 1)) / 252
    price = 1000 / 1.13 ** t
    r = v.bond_risk({"bond": "Tesouro Prefixado 2037", "maturity": maturity, "buy_rate": 13.0, "buy_price": price}, today)
    assert r["duration"] == pytest.approx(t, abs=0.01)
    assert r["modified_duration"] == pytest.approx(t / 1.13, abs=0.01)
    assert r["price_check"] == pytest.approx(0, abs=1e-4)
    assert r["up_1pp"] < 0 < r["down_1pp"] and abs(r["down_1pp"]) > abs(r["up_1pp"])  # convexidade
    assert r["up_1pp_approx"] == pytest.approx(r["up_1pp"], abs=0.005)
    ipca = v.bond_risk({"bond": "Tesouro IPCA+ 2035", "maturity": "2035-05-15", "buy_rate": 7.0,
                        "buy_price": 2500.0}, today)
    assert ipca["implied_vna"] > 2500 and "price_check" not in ipca


def test_fii_valuation_flags():
    rows = [{"ticker": "HGLG11", "preco": 160.0, "dy_12m": 0.075, "pvp": 1.15, "tipo": "tijolo"},
            {"ticker": "MXRF11", "preco": 9.5, "dy_12m": 0.13, "pvp": 0.98, "tipo": "papel"}]
    out = {f["symbol"]: f for f in v.fii_valuation(["HGLG11", "MXRF11", "XXXX11"], rows, {"MXRF11": "papel"},
                                                   0.07, 0.14)}
    assert set(out) == {"HGLG11", "MXRF11"}
    h = out["HGLG11"]
    assert h["bazin_ceiling"] == pytest.approx(200.0) and h["premium"] == pytest.approx(0.005)
    assert any("NTN-B" in n for n in h["notes"]) and any("P/VP" in n for n in h["notes"])
    m = out["MXRF11"]
    assert m["reference"] == "CDI líquido de IR" and m["premium"] == pytest.approx(-0.01) and any("CDI" in n for n in m["notes"])


def test_retirement_income():
    mc = {"years": [{"year": 10, "p10": 1_200_000, "p50": 2_400_000, "p90": 3_600_000}]}
    out = v.retirement_income(mc)
    assert out["rates"][0] == {"rate": 0.035, "p10": 3500.0, "p50": 7000.0, "p90": 10500.0}
    assert v.retirement_income(None) is None


def test_fii_valuation_uses_buy_list_price():
    # informe a R$ 94,50 com DY 9,6% e P/VP 0,89; o fechamento de hoje é R$ 96,60
    rows = [{"ticker": "BTLG11", "preco": 94.5, "dy_12m": 0.096, "pvp": 0.89}]
    f = v.fii_valuation(["BTLG11"], rows, {}, 0.071, None, prices={"BTLG11": 96.6}, price_date="2026-12-21")[0]
    assert f["price"] == 96.6 and f["price_date"] == "2026-12-21"
    assert f["dy_12m"] == pytest.approx(94.5 * 0.096 / 96.6, abs=1e-4)
    assert f["pvp"] == pytest.approx(0.89 * 96.6 / 94.5, abs=0.01)
    assert f["bazin_ceiling"] == pytest.approx(94.5 * 0.096 / 0.06, abs=0.01)  # o teto não depende do preço
