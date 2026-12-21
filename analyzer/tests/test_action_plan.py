import pandas as pd
import pytest

from analyzer.market import long_history
from analyzer.planner import action_plan as ap

MARKET = {"bonds": [], "acoes": [], "fiis": [], "prices": {}, "usdbrl": 5.5}


@pytest.mark.parametrize("profile", ["conservador", "moderado", "arrojado"])
@pytest.mark.parametrize("horizon", [1, 5, 30])
def test_allocation_sums_to_one(profile, horizon):
    w = ap.allocation(ap.Answers(profile, horizon_years=horizon, exterior="bastante", cripto=True))
    assert sum(w.values()) == pytest.approx(1, abs=0.001)


def test_one_year_has_no_risky_assets():
    assert not set(ap.allocation(ap.Answers("arrojado", horizon_years=1, cripto=True))) & set(ap.RISKY)


def test_without_reserve_nothing_is_set_aside():
    out = ap.build(ap.Answers("moderado", initial=10_000, monthly=1_000), MARKET, [])
    assert out["reserve"] is None
    assert not [i for i in out["today"] + out["monthly"] if i["asset_class"] == "reserva"]
    assert out["projection"][-1]["reserve"] == 0
    assert sum(i["amount"] for i in out["today"]) == pytest.approx(10_000, abs=0.1)


def test_reserve_takes_its_share_and_money_is_conserved():
    out = ap.build(ap.Answers("moderado", initial=10_000, monthly=1_000, reserve=True), MARKET, [])
    assert out["reserve"] == {"share": 0.20, "from_initial": 2_000, "monthly": 200}
    assert sum(i["amount"] for i in out["monthly"]) == pytest.approx(1_000, abs=0.1)
    last = out["projection"][-1]
    assert last["invested"] == 130_000 and 10_000 < last["invested_today"] < last["invested"]


def test_thirty_years_scenarios_are_ordered():
    rows = ap.build(ap.Answers("arrojado", horizon_years=30, initial=50_000, cripto=True), MARKET, [])["projection"]
    assert len(rows) == 30
    assert all(r["pessimista"] < r["base"] < r["otimista"] for r in rows)


def test_tax_by_class_and_holding_time():
    assert ap.tax_rate("selic", 3) == 0.225 and ap.tax_rate("ipca", 36) == 0.15
    assert ap.tax_rate("fiis", 36) == pytest.approx(0.06) and ap.tax_rate("acoes", 1) == 0.15
    (invested, gross, net), = ap.simulate_class("acoes", 1_000, 0, [0.10])
    assert (invested, gross, net) == pytest.approx((1_000, 1_100, 1_085))


def test_contracted_rate_ends_at_maturity():
    year = ap.date.today().year
    market = {"contracted": {"pre": {"rate": 0.14, "until": year + 2}}}
    pre = ap.yearly_rates(market, 4)["pre"][1]
    assert pre[0] == pre[1] == pytest.approx(0.14 - ap.TREASURY_FEE)
    assert pre[2] < pre[1]


def test_history_stats_measure_drop_and_real_return():
    months = [f"20{y:02d}-{m:02d}" for y in range(4, 16) for m in range(1, 13)]
    returns = pd.Series(0.01, index=months)
    returns.iloc[50] = -0.5
    s = long_history.stats(returns, pd.Series(0.0, index=months))
    assert s["max_drop"] == pytest.approx(-0.5) and s["window_years"] == 10
    assert s["p10"] <= s["p50"] <= s["p90"] and s["real"] == pytest.approx(s["nominal"])


def test_one_stock_per_sector_and_expensive_last():
    stocks = [{"symbol": "A", "score": 90, "zone": "barato", "sector": "x"},
              {"symbol": "B", "score": 80, "zone": "barato", "sector": "x"},
              {"symbol": "C", "score": 70, "zone": "caro", "sector": "y"},
              {"symbol": "D", "score": 10, "zone": "neutro", "sector": "z"}]
    assert [s["symbol"] for s in ap.pick_assets(stocks, 2)] == ["A", "D"]


def _inst(slug, fees, assets=None):
    return {"slug": slug, "name": slug.title(), "kind": "corretora", "site": f"{slug}.com.br", "fees_url": None,
            "total_assets": assets, "bc_since": None,
            "fees": [{"product": p, "fee_type": t, "value_text": "Isento" if free else "R$ 5", "is_free": free}
                     for p, t, free in fees]}


def test_where_to_invest_ranks_by_plan_fees():
    a = ap.Answers("moderado", horizon_years=10, exterior="nao")
    w = ap.allocation(a)
    assert ap.plan_products(a, w) == ["acoes", "etfs", "fiis", "tesouro"]
    insts = [
        _inst("cara", [("acoes", "corretagem", False), ("fiis", "corretagem", False), ("tesouro", "custodia", True)]),
        _inst("gratis", [("acoes", "corretagem", True), ("fiis", "corretagem", True), ("tesouro", "custodia", True)]),
        _inst("grande", [("acoes", "corretagem", True), ("fiis", "corretagem", True), ("tesouro", "custodia", True)], 1e12),
        _inst("so-cripto", [("cripto", "corretagem", True)]),
        _inst("pouca", [("acoes", "corretagem", True)]),
    ]
    out = ap.where_to_invest(a, w, insts)
    assert [r["slug"] for r in out["ranking"]] == ["grande", "gratis", "cara", "pouca"]
    assert out["ranking"][2]["paid"] == 2 and out["ranking"][0]["missing"] == ["etfs"]
    assert out["with_fees"] == 4 and out["total"] == 5


def test_where_to_invest_follows_exterior_choice():
    a = ap.Answers("arrojado", exterior="bastante", exterior_via="fora", cripto=True)
    products = ap.plan_products(a, ap.allocation(a))
    assert "exterior" in products and "cripto" in products
    assert ap.build(a, MARKET, [])["where"]["ranking"] == []
