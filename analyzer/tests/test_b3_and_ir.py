import pandas as pd
import pytest

from analyzer.market import cotahist, fii_screener
from analyzer.planner import ir_bolsa


def line(symbol="PETR4", day="20261215", bdi="02", market="010", spec="PN", close=4009):
    buf = [" "] * 245
    def put(a, b, v):
        buf[a:b] = list(str(v).ljust(b - a)[: b - a])
    put(0, 2, "01"), put(2, 10, day), put(10, 12, bdi), put(12, 24, symbol), put(24, 27, market), put(39, 49, spec)
    for a in (56, 69, 82, 108):
        put(a, a + 13, f"{close:013d}")
    put(170, 188, f"{123400:018d}"), put(230, 242, "BRPETRACNPR6")
    return "".join(buf)


def test_cotahist_parse_keeps_only_spot_market_and_scales_prices():
    df = cotahist.parse([line(), line(market="020"), "00header"], {"PETR4"})
    assert len(df) == 1 and df["close"][0] == 40.09 and df["volume"][0] == 1234.0 and df["isin"][0] == "BRPETRACNPR6"


@pytest.mark.parametrize("bdi,spec,kind", [("02", "UNT     N2", "acao"), ("12", "CI  ER", "fii"),
                                           ("14", "CI", "etf"), ("02", "ON      NM", "acao")])
def test_kind_from_b3_codes(bdi, spec, kind):
    assert cotahist.kind_from(bdi, spec) == kind


def test_fix_outliers_only_changes_bad_points_and_tolerates_split_factor():
    idx = pd.date_range("2026-01-01", periods=30)
    official = pd.Series(100.0, index=idx)
    yahoo = pd.Series(50.0, index=idx)  # ajustado por desdobramento: fator estável
    yahoo.iloc[15] = 70.0
    fixed, bad = cotahist.fix_outliers(yahoo, official)
    assert bad == [idx[15]] and fixed.iloc[15] == pytest.approx(50.0) and fixed.iloc[0] == 50.0


def trades(rows):
    csv = "date,symbol,side,qty,price\n" + "\n".join(",".join(map(str, r)) for r in rows)
    return ir_bolsa.read_trades(csv.encode(), "t.csv")


KINDS = {"PETR4": "acao", "BOVA11": "etf", "HGLG11": "fii"}


def test_stock_sales_under_20k_are_exempt_but_etf_is_not():
    r = ir_bolsa.calculate(trades([("2026-01-05", "PETR4", "C", 100, 30), ("2026-01-05", "BOVA11", "C", 100, 100),
                                   ("2026-02-05", "PETR4", "V", 100, 40), ("2026-02-05", "BOVA11", "V", 100, 120)]),
                           KINDS)
    feb = r["meses"][-1]
    assert feb["ganho_isento"] == 1000 and feb["imposto"] == 300  # só o ETF: 2000 * 15%


def test_loss_carries_forward_and_fii_is_separate():
    r = ir_bolsa.calculate(trades([
        ("2026-01-05", "BOVA11", "C", 100, 100), ("2026-01-06", "HGLG11", "C", 10, 100),
        ("2026-02-05", "BOVA11", "V", 50, 80), ("2026-03-05", "BOVA11", "V", 50, 140),
        ("2026-03-06", "HGLG11", "V", 10, 150)]), KINDS)
    feb, mar = r["meses"][1], r["meses"][2]
    assert feb["imposto"] == 0
    assert mar["imposto"] == pytest.approx((2000 - 1000) * 0.15 + 500 * 0.20)


def test_day_trade_and_oversell_warning():
    r = ir_bolsa.calculate(trades([("2026-01-05", "PETR4", "C", 100, 30), ("2026-01-05", "PETR4", "V", 100, 31),
                                   ("2026-01-07", "PETR4", "V", 5, 31)]), KINDS)
    assert r["meses"][0]["resultado_daytrade"] == 100 and r["meses"][0]["imposto"] == 20
    assert "maior que a posição" in r["avisos"][0]


def test_robust_z_and_fund_kind():
    assert fii_screener.fund_kind(9, 1, 0) == "tijolo" and fii_screener.fund_kind(1, 1, 1) == "híbrido"
    z = fii_screener.robust_z(pd.Series([1.0, 2, 3, 100]))
    assert z.iloc[3] == 3 and z.iloc[0] < 0
