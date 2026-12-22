from datetime import date

from analyzer.planner import ladder

TODAY = date(2027, 1, 4)
BONDS = [{"bond": f"Tesouro IPCA+ {y}", "maturity": f"{y}-05-15", "buy_rate": 7.0 + (y - 2029) * 0.01,
          "buy_price": 3000.0} for y in (2029, 2032, 2035, 2040, 2045, 2050)] + [
    {"bond": "Tesouro IPCA+ com Juros Semestrais 2035", "maturity": "2035-05-15", "buy_rate": 7.0, "buy_price": 4000.0},
    {"bond": "Tesouro Prefixado 2031", "maturity": "2031-01-01", "buy_rate": 13.0, "buy_price": 600.0}]


def test_ladder_within_horizon_and_weighted():
    out = ladder.build(BONDS, 10_000, date(2046, 12, 31), today=TODAY)
    names = [r["bond"] for r in out["rungs"]]
    assert len(names) == 4 and all("Semestrais" not in n and "IPCA+" in n for n in names)
    assert all(date.fromisoformat(r["maturity"]) <= date(2046, 12, 31) for r in out["rungs"])
    assert abs(sum(r["weight"] for r in out["rungs"]) - 1) < 1e-3
    durations = [r["duration"] for r in out["rungs"]]
    assert min(durations) <= out["duration"] <= max(durations) and out["duration"] < out["single"]["duration"]
    assert out["single"]["up_1pp"] < out["up_1pp"] < 0
    assert sum(r["amount"] for r in out["rungs"]) == 10_000


def test_ladder_needs_two_maturities():
    assert ladder.build(BONDS, 10_000, date(2030, 12, 31), today=TODAY) is None
