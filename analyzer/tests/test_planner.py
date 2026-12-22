from datetime import date

import pytest

from analyzer.planner import projection as pj
from analyzer.planner import rebalance, tax

RAMP = [pj.Step("2027-01", 4000), pj.Step("2028-01", 5000), pj.Step("2029-01", 6000)]


def ramp():
    return pj.schedule(RAMP, "2027-01", 240)


@pytest.mark.parametrize("monthly,rate,expected", [
    (4000, 0.05, 1_888_547.71), (6000, 0.06, 3_041_345.34), (8000, 0.07, 4_447_259.46),
])
def test_flat_tables_match_google(monthly, rate, expected):
    assert pj.simulate(100_000, [monthly] * 240, rate)[-1] == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("rate,expected", [
    (0.05, 2_608_596.88), (0.06, 2_931_570.97), (0.07, 3_300_794.77),
])
def test_ramp_matches_google(rate, expected):
    assert pj.simulate(100_000, ramp(), rate)[-1] == pytest.approx(expected, abs=0.01)


def test_restitution_reinvested_matches_google():
    extras = pj.yearly_extras(7920, 17, 19)  # junho/2028 a junho/2046
    assert pj.simulate(100_000, ramp(), 0.06, extras)[-1] == pytest.approx(3_206_854.64, abs=0.01)


def test_schedule_ramp():
    s = ramp()
    assert s[0] == 4000 and s[11] == 4000 and s[12] == 5000 and s[24] == 6000 and len(s) == 240


def test_net_of_tax_is_lower_and_close_to_doc():
    r = pj.net_of_tax(100_000, ramp(), 2400, 0.06, 0.035)
    assert r.gross_real == pytest.approx(2_931_571, rel=1e-6)
    assert r.net_real == pytest.approx(2_644_822, rel=1e-4)


def test_decumulate_stops_at_zero():
    assert pj.decumulate(10_000, 6_000, 0.0, 3) == [4000, 0, 0]


def test_plan_gap_without_inss():
    out = pj.Plan(initial=100_000, steps=RAMP, pgbl_monthly=2400).run()
    assert out["retirement_age"] == 60
    assert out["scenarios"][1]["gap_months"] == 60


def test_regressive_table():
    assert [tax.regressive_rate(d) for d in (30, 181, 361, 721)] == [0.225, 0.20, 0.175, 0.15]


def test_pgbl_table():
    assert tax.pgbl_regressive_rate(1) == 0.35 and tax.pgbl_regressive_rate(10.5) == 0.10


def test_lci_2027_rule():
    assert tax.income_tax_rate("LCI", 400, date(2026, 12, 20)) == 0.0
    assert tax.income_tax_rate("LCA", 400, date(2027, 1, 2)) == 0.05
    assert tax.income_tax_rate("CDB", 400) == 0.175
    assert tax.income_tax_rate("DEBENTURE_INCENTIVADA", 400) == 0.0
    # art. 37 da Lei 15.588/2026: letra hipotecária e CDA/WA/CDCA continuam isentos
    for product in ("LH", "CDCA", "CDA", "WA"):
        assert tax.income_tax_rate(product, 400, date(2027, 3, 1)) == 0.0
    for product in ("CRI", "CRA", "LIG"):
        assert tax.income_tax_rate(product, 400, date(2027, 3, 1)) == 0.05


def test_lca_90_becomes_85_5_cdi():
    cdi = 0.1365
    net = tax.net_annual_yield("LCA", cdi * 0.9, 365, date(2027, 2, 1))
    # 5% sobre o rendimento: 90% do CDI vira ~85,5% do CDI (exemplo citado na imprensa)
    assert net / cdi == pytest.approx(0.855, abs=0.01)


def test_iof():
    assert tax.iof_rate(1) == 0.96 and tax.iof_rate(29) == 0.03 and tax.iof_rate(30) == 0.0


def test_pgbl_refund():
    assert tax.pgbl_refund(28_800, 240_000) == pytest.approx(7_920)
    assert tax.pgbl_refund(40_000, 240_000) == pytest.approx(7_920)


def test_rebalance():
    rows = rebalance.deviations({"reserva": 70, "acoes": 30}, {"reserva": 0.5, "acoes": 0.5})
    assert rows[0]["out_of_band"] and abs(rows[0]["diff"]) == pytest.approx(0.2)


def _flat_history(n: int = 120) -> dict[str, list[float]]:
    import numpy as np
    rng = np.random.default_rng(1)
    return {"cdi": [0.008] * n, "ipca": [0.004] * n,
            "ibov": list(0.01 + rng.normal(0, 0.06, n)), "sp500_brl": list(0.01 + rng.normal(0, 0.05, n))}


def test_mc_without_volatility_matches_deterministic():
    from analyzer.planner import retirement_mc as mc
    hist = {k: [0.008] * 60 for k in ("cdi", "ibov", "sp500_brl")} | {"ipca": [0.004] * 60}
    out = mc.simulate(hist, initial=100_000, contributions=ramp(), target_real=0.06, tax_ratio=1.0,
                      monthly_expense=0, age_now=40, inss_age=65, end_age=60)
    assert out["at_retirement"][50] == pytest.approx(pj.simulate(100_000, ramp(), 0.06)[-1], abs=0.01)
    assert out["prob_success"] == 1.0


def test_mc_more_spending_less_success_and_safe_expense_is_consistent():
    from analyzer.planner import retirement_mc as mc
    kw = dict(initial=100_000, contributions=ramp(), target_real=0.05, tax_ratio=0.9, age_now=40, inss_age=65,
              paths=500)
    lean = mc.simulate(_flat_history(), monthly_expense=6_000, **kw)
    fat = mc.simulate(_flat_history(), monthly_expense=20_000, **kw)
    assert lean["prob_success"] > fat["prob_success"]
    safe = lean["safe_monthly_expense"]
    assert mc.simulate(_flat_history(), monthly_expense=safe, **kw)["prob_success"] >= 0.9
    assert mc.simulate(_flat_history(), monthly_expense=safe * 1.05, **kw)["prob_success"] < 0.9
    assert lean["p10"][-1] <= lean["p50"][-1] <= lean["p90"][-1]


def test_mc_inss_benefit_helps_and_short_history_returns_none():
    from analyzer.planner import retirement_mc as mc
    kw = dict(initial=100_000, contributions=ramp(), target_real=0.04, tax_ratio=0.9, age_now=40, inss_age=65,
              monthly_expense=15_000, paths=500)
    assert mc.simulate(_flat_history(), inss_monthly=5_000, **kw)["prob_success"] >= \
        mc.simulate(_flat_history(), **kw)["prob_success"]
    assert mc.simulate({"ipca": [0.0] * 10}, **kw) is None


def test_plan_includes_monte_carlo_only_with_history():
    assert pj.Plan(initial=100_000, steps=RAMP).run()["monte_carlo"] is None
    out = pj.Plan(initial=100_000, steps=RAMP, history=_flat_history())
    mc = out.run()["monte_carlo"]
    assert mc["retirement_age"] == 60 and len(mc["ages"]) == 55
