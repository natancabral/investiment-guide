import numpy as np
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
    assert pre[0] == pre[1] == pytest.approx(0.14 - ap.rules.value("custodia_tesouro"))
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


def test_rules_parse_and_grounding():
    from analyzer.planner import rules

    loose = 'Aqui: {"key": "iof_remessa", "value": 0.011, "evidence": "IOF de 1,1% na remessa"} {"key": "x"} fim'
    wrapped = '```json\n{"rules": [{"key": "isencao_acoes_mes", "value": 20000, "evidence": "até R$ 20 mil por mês"}]}\n```'
    (iof,) = rules.parse(loose)
    (exempt,) = rules.parse(wrapped)
    assert rules.grounded(iof, "pct") and rules.grounded(exempt, "brl")
    assert not rules.grounded(rules.RuleCheck(key="iof_remessa", value=0.035, evidence="IOF de 1,1%"), "pct")
    assert not rules.plausible(0.15, 0.9, "pct") and rules.plausible(0.15, 0.175, "pct")


def test_rules_from_table_change_the_plan():
    a = ap.Answers("moderado", horizon_years=5, initial=100_000)
    base = ap.build(a, MARKET, [])["projection"][-1]["base"]
    taxed = ap.build(a, {**MARKET, "rules": {"ir_rf_long": 0.30}}, [])["projection"][-1]["base"]
    assert taxed < base
    assert ap.rules.value("ir_rf_long") == 0.15  # fora do cálculo volta ao padrão


def test_high_real_rate_moves_stocks_to_ipca():
    a = ap.Answers("moderado", horizon_years=10)
    plain = ap.allocation(a)
    high = ap.allocation(a, {"contracted": {"ipca": {"rate": 0.08, "until": 2035}}})
    low = ap.allocation(a, {"contracted": {"ipca": {"rate": 0.03, "until": 2035}}})
    assert high["ipca"] > plain["ipca"] > low["ipca"] and high["acoes"] < plain["acoes"] < low["acoes"]
    assert sum(high.values()) == pytest.approx(1, abs=0.001)


def test_future_contributions_do_not_get_todays_rate():
    year = ap.date.today().year
    market = {"contracted": {"pre": {"rate": 0.20, "until": year + 10}}}
    a = ap.Answers("conservador", horizon_years=10, monthly=1_000, exterior="nao")
    w = {"pre": 1.0}
    rows = ap.project(a, w, market)
    locked_all = ap.simulate_class("pre", 0, 1_000, ap.yearly_rates(market, 10)["pre"][1])
    assert rows[-1]["base"] < locked_all[-1][2]


def test_monte_carlo_gives_ordered_bands():
    import numpy as np

    rng = np.random.default_rng(1)
    n = 240
    monthly = {"cdi": list(0.008 + rng.normal(0, 0.001, n)), "ipca": list(0.004 + rng.normal(0, 0.002, n)),
               "ibov": list(0.01 + rng.normal(0, 0.06, n)), "sp500_brl": list(0.01 + rng.normal(0, 0.05, n))}
    a = ap.Answers("arrojado", horizon_years=10, initial=10_000, monthly=500)
    mc = ap.monte_carlo(a, ap.allocation(a), {**MARKET, "monthly": monthly}, paths=300)
    last = mc["years"][-1]
    assert last["p10"] < last["p50"] < last["p90"] and 0 <= mc["prob_real_gain"] <= 1


def _bond(name, maturity, rate):
    return {"bond": name, "maturity": maturity, "buy_rate": rate, "buy_price": 1000, "date": "2026-12-18"}


def test_stress_matches_zero_coupon_math():
    year = ap.date.today().year
    bond = {"rate": 0.07, "until": year + 19, "maturity": f"{year + 19}-05-15"}
    drop = ap.bond_shock(bond, 0.015)
    assert drop == pytest.approx((1.07 / 1.085) ** ap.years_left(bond) - 1)
    out = {s["name"]: s["drop"] for s in ap.stress({"acoes": 0.5, "selic": 0.5}, 0.0, {})}
    assert out["Crise na bolsa"] == pytest.approx(-0.25) and out["Alta de juros"] == 0


def test_drop_limit_shortens_bond_then_moves_to_selic():
    year = ap.date.today().year
    bonds = [_bond("Tesouro IPCA+ " + str(y), f"{y}-05-15", 7.2) for y in (year + 3, year + 9, year + 19)]
    market = {**MARKET, "bonds": bonds,
              "contracted": {"ipca": {"rate": 0.072, "until": year + 19, "maturity": f"{year + 19}-05-15"}}}
    free = ap.build(ap.Answers("moderado", horizon_years=20, initial=10_000), market, [])
    for limit in (0.15, 0.08):
        out = ap.build(ap.Answers("moderado", horizon_years=20, initial=10_000, max_drop=limit), market, [])
        assert -min(s["drop"] for s in out["stress"]) <= limit + 1e-3
        assert out["fit"]["before"] > limit and out["fit"]["changes"][0].startswith("Trocamos o IPCA+")
        assert not any(i["name"] == f"Tesouro IPCA+ {year + 19}" for i in out["today"])
    assert free["fit"] is None


def test_warnings_for_missing_reserve_exterior_and_single_paper_fii():
    a = ap.Answers("moderado", horizon_years=10, exterior="nao")
    items = [{"asset_class": "fiis", "name": "MXRF11"}]
    text = " ".join(ap.warnings(a, {"fiis": 0.1, "selic": 0.9}, {}, items))
    assert "reserva" in text and "exterior" in text and "Só um FII" in text and "papel" in text


def test_fiis_are_picked_by_kind_not_by_data_sector():
    fiis = [{"symbol": s, "score": sc, "zone": "neutro", "sector": "Real Estate"}
            for s, sc in (("MXRF11", 50), ("KNCR11", 40), ("HGLG11", 30))]
    assert [f["symbol"] for f in ap.pick_fiis(fiis, 2)] == ["MXRF11", "HGLG11"]


def test_drawdown_ignores_contributions():
    value = np.array([[100.0, 200.0, 150.0, 250.0]])
    contrib = np.array([100.0, 100.0, 0.0, 100.0])
    assert ap.max_drawdown(value, contrib)[0] == pytest.approx(0.25)


def test_pgbl_only_when_it_pays_off():
    # aporte perto do teto de 12% e prazo longo: compensa
    long = ap.build(ap.Answers("conservador", horizon_years=20, initial=10_000, monthly=4_000, gross_income=16_000,
                               pgbl=True), MARKET, [])
    assert long["pgbl"]["used"] and long["pgbl"]["gain"] > 0
    assert any(i["asset_class"] == "pgbl" for i in long["monthly"])
    assert sum(i["amount"] for i in long["monthly"]) == pytest.approx(4_000, abs=0.5)
    short = ap.build(ap.Answers("conservador", horizon_years=3, initial=10_000, monthly=4_000, gross_income=16_000,
                                pgbl=True), MARKET, [])
    assert not short["pgbl"]["used"] and not any(i["asset_class"] == "pgbl" for i in short["monthly"])
    exempt = ap.pgbl(ap.Answers("moderado", gross_income=4_000))
    assert exempt["refund_year"] == 0


def test_pgbl_refund_discounts_break_even_with_simplified():
    """R$ 12 mil por ano com salário de R$ 12 mil: os primeiros ~R$ 5.783 só empatam com a simplificada."""
    pg = ap.build(ap.Answers("conservador", horizon_years=20, initial=10_000, monthly=2_000, gross_income=12_000,
                             pgbl=True), MARKET, [])["pgbl"]
    assert pg["monthly"] == 1_000
    assert pg["refund_year"] == pytest.approx((12_000 - 5_782.88) * 0.275, abs=1)  # não 12.000 x 27,5%
    assert pg["ir"]["source"] == "renda" and pg["ir"]["break_even"] == pytest.approx(5_782.88, abs=0.1)


def test_pgbl_uses_ir_profile_deductions():
    """Com dependentes e saúde no perfil, a completa já vence sem PGBL: todo real aportado economiza 27,5%."""
    from analyzer.ir import plan_link
    from analyzer.ir import rules as ir_rules
    from analyzer.ir.schemas import Answers as IrAnswers
    from analyzer.ir.schemas import Dependent

    ir = IrAnswers(year=2026, salario_mensal=16_000, saude_titular_anual=20_000, dependentes=[Dependent()],
                   pgbl_anual=5_000)
    ctx = plan_link.context(ir, ir_rules.code_meta(2026), "perfil", {"id": 7, "label": "2026"})
    assert ctx.break_even == 0 and ctx.already == 5_000
    a = ap.Answers("conservador", horizon_years=20, initial=10_000, monthly=4_000)
    a.ir = ctx
    pg = ap.build(a, MARKET, [])["pgbl"]
    assert pg["ir"]["profile_id"] == 7
    assert pg["limit_year"] == pytest.approx(ctx.limit_year)  # o limite já desconta os R$ 5 mil aportados
    assert pg["refund_year"] == pytest.approx(pg["monthly"] * 12 * 0.275, abs=1)


def test_pgbl_tax_is_on_the_whole_balance():
    (_, gross, net), = ap.simulate_class("pgbl", 1_000, 0, [0.10])
    assert gross == pytest.approx(1_100) and net == pytest.approx(1_100 * 0.65)


def test_cri_tax_lowers_paper_fii_returns_over_time():
    plain = ap.yearly_rates(MARKET, 6)["fiis"][1]
    paper = ap.yearly_rates(MARKET, 6, paper_share=1.0)["fiis"][1]
    cuts = [p - q for p, q in zip(plain, paper, strict=True)]
    assert cuts[0] < cuts[4] and cuts[4] == pytest.approx(cuts[5], rel=0.05) and cuts[5] < 0.01


def test_single_fii_prefers_real_estate_over_paper():
    fiis = [{"symbol": "MXRF11", "score": 90, "zone": "barato"}, {"symbol": "BTLG11", "score": 10, "zone": "neutro"}]
    assert [f["symbol"] for f in ap.pick_fiis(fiis, 1)] == ["BTLG11"]


def test_initial_money_fills_gaps_of_current_portfolio():
    a = ap.Answers("moderado", horizon_years=10, initial=50_000, exterior="nao")
    positions = [{"asset_class": "acoes_brasil", "value": 100_000}, {"asset_class": "previdencia", "value": 9_999}]
    out = ap.build(a, MARKET, positions)
    today = {i["asset_class"]: i["amount"] for i in out["today"]}
    assert "acoes" not in today and sum(today.values()) == pytest.approx(50_000, abs=1)
    assert out["portfolio"]["have"] == 100_000 and out["portfolio"]["ignored"] == 9_999
    ignore = ap.build(ap.Answers("moderado", horizon_years=10, initial=50_000, exterior="nao", use_portfolio=False),
                      MARKET, positions)
    assert ignore["portfolio"] is None and any(i["asset_class"] == "acoes" for i in ignore["today"])


def test_ai_view_is_bounded_and_keeps_the_total():
    w = {"selic": 0.5, "ipca": 0.3, "acoes": 0.2}
    out, applied = ap.apply_view(w, {"acoes": -0.5, "ipca": 0.04, "cripto": 0.2})
    assert out["acoes"] == pytest.approx(0.1) and out["ipca"] == pytest.approx(0.34) and "cripto" not in out
    assert sum(out.values()) == pytest.approx(1) and applied["selic"] == pytest.approx(0.06)
    tight, _ = ap.apply_view({"selic": 0.02, "ipca": 0.5, "acoes": 0.48}, {"ipca": 0.1})
    assert sum(tight.values()) == pytest.approx(1) and tight["ipca"] == pytest.approx(0.52)


def test_ai_view_parses_loose_answers():
    from analyzer.planner import ai_view

    text = 'Claro! {"ajustes": {"ipca": "0.02", "acoes": -0.02, "ouro": 0.1}, "motivos": [{"classe": "ipca", ' \
           '"motivo": "juro real alto", "dado": "IPCA+ 7,1%"}], "resumo": "Texto."} fim'
    view = ai_view.parse(text, {"ipca", "acoes", "selic"})
    assert view["adjust"] == {"ipca": 0.02, "acoes": -0.02} and view["reasons"][0]["dado"] == "IPCA+ 7,1%"


def test_drop_limit_still_holds_after_ai_view():
    year = ap.date.today().year
    market = {**MARKET, "bonds": [], "contracted": {"ipca": {"rate": 0.072, "until": year + 19,
                                                            "maturity": f"{year + 19}-05-15"}}}
    a = ap.Answers("moderado", horizon_years=20, initial=10_000, max_drop=0.12)
    out = ap.build(a, market, [], {"acoes": 0.10, "selic": -0.10})
    assert -min(s["drop"] for s in out["stress"]) <= 0.12 + 1e-3 and out["ai_applied"]


def test_b3_custody_is_not_an_institution_fee():
    a = ap.Answers("conservador", horizon_years=20, exterior="nao")
    w = ap.allocation(a)
    b3 = {"product": "tesouro", "fee_type": "custodia", "value_text": "0,20% ao ano (B3)", "is_free": False}
    insts = [{**_inst("nu", [("acoes", "corretagem", True)]), "fees": [*_inst("x", [("acoes", "corretagem", True)])["fees"], b3]},
             {**_inst("zero", [("acoes", "corretagem", True)], 0), "bc_name": "GRUPO"}]
    out = {r["slug"]: r for r in ap.where_to_invest(a, w, insts)["ranking"]}
    assert out["nu"]["paid"] == 0 and any(f["b3"] for f in out["nu"]["fees"])
    assert out["zero"]["total_assets"] is None  # ativo zerado é falta de dado


def test_fiis_start_with_the_etf():
    a = ap.Answers("conservador", horizon_years=20)
    market = {**MARKET, "fiis": [{"symbol": "BTLG11", "zone": "neutro", "score": 0}], "prices": {"XFIX11": 10.0}}
    items = ap.shopping_list(a, {"fiis": 1000.0}, market)
    assert [i["name"].split()[0] for i in items] == ["XFIX11", "BTLG11"]
    assert items[0]["amount"] == pytest.approx(600) and items[1]["amount"] == pytest.approx(400)
    assert items[0]["quantity"] == 60


def test_warns_when_portfolio_requested_but_missing():
    a = ap.Answers("conservador", horizon_years=20, initial=100_000, monthly=2000, exterior="nao")
    out = ap.build(a, MARKET, [])
    assert any("não há carteira importada" in w for w in out["warnings"])
    assert not any("não há carteira importada" in w for w in ap.build(ap.Answers(
        "conservador", horizon_years=20, initial=100_000, use_portfolio=False), MARKET, [])["warnings"])


def test_b3_custody_detected_by_rate():
    fee = {"product": "tesouro", "fee_type": "custodia", "is_free": False}
    assert ap._b3_only({**fee, "value_text": "0,20% ao ano"})
    assert not ap._b3_only({**fee, "value_text": "0,30% a.a."})
    assert not ap._b3_only({**fee, "product": "acoes", "fee_type": "corretagem", "value_text": "0,20% (B3)"})


def test_ai_views_are_averaged(monkeypatch):
    from analyzer.llm import providers
    from analyzer.planner import ai_view

    answers = {
        "a": '{"ajustes": {"ipca": 0.04, "acoes": -0.04}, "motivos": [{"classe": "ipca", "motivo": "juro alto"}], "resumo": "A"}',
        "b": '{"ajustes": {"ipca": 0.02, "fiis": -0.02}, "motivos": [], "resumo": "B"}',
    }

    class Fake:
        def __init__(self, name):
            self.name, self.model = name, f"{name}-1"

        def write(self, system, prompt):
            if name := answers.get(self.name):
                return name if system == ai_view.SYSTEM else "juntado"
            raise RuntimeError("fora do ar")

    monkeypatch.setattr(providers, "build_provider", Fake)
    out = ai_view.ask({}, [], {"ipca", "acoes", "fiis", "selic"}, ["a", "b", "c"])
    assert out["adjust"] == {"ipca": 0.03, "acoes": -0.02, "fiis": -0.01}
    assert sum(out["adjust"].values()) == pytest.approx(0)
    assert out["summary"] == "juntado" and out["provider"] == "a + b"
    assert [v.get("error") is not None for v in out["views"]] == [False, False, True]
    assert out["agreement"]["ipca"] == {"up": 2, "down": 0, "same": 0}
    assert out["reasons"][0]["ia"] == "a"
    with pytest.raises(RuntimeError):
        ai_view.ask({}, [], {"ipca"}, ["c"])


def test_fii_etf_fee_tax_and_products():
    a = ap.Answers("conservador", horizon_years=20, exterior="nao")
    assert ap.tax_rate("fiis", 36, fii_etf=1.0) == pytest.approx(0.20)  # o ETF reinveste: todo o ganho paga IR
    assert ap.tax_rate("fiis", 36, fii_etf=0.6) == pytest.approx(0.6 * 0.20 + 0.4 * 0.06)
    assert ap.class_fees(a, MARKET)["fiis"] == pytest.approx(0.003)  # sem FII na lista: tudo no ETF
    market = {**MARKET, "fiis": [{"symbol": "BTLG11", "zone": "neutro", "score": 0}]}
    assert ap.class_fees(a, market)["fiis"] == pytest.approx(0.6 * 0.003)
    assert "etfs" in ap.plan_products(a, ap.allocation(a))


def test_warns_about_unchecked_rules():
    a = ap.Answers("conservador", horizon_years=20, initial=10_000, use_portfolio=False)
    assert any("ainda não foram conferidas" in w for w in ap.build(a, {**MARKET, "rules_unchecked": 3}, [])["warnings"])
    assert not any("conferid" in w for w in ap.build(a, MARKET, [])["warnings"])


def test_fgts_block_outside_portfolio():
    from analyzer.ir import plan_link
    from analyzer.ir import rules as ir_rules
    from analyzer.ir.schemas import Answers as IrAnswers

    ir = IrAnswers(year=2026, salario_mensal=16_000, fgts_saldo=50_000)
    a = ap.Answers("conservador", horizon_years=10, initial=10_000, monthly=2_000)
    a.ir = plan_link.context(ir, ir_rules.code_meta(2026), "perfil", {"id": 1, "label": "2026"})
    out = ap.build(a, MARKET, [])
    f = out["fgts"]
    assert f["saldo_hoje"] == 50_000 and f["final"]["saldo_today"] == pytest.approx(50_000 + f["deposito_ano"] * 10)
    assert f["final"]["saldo"] > f["final"]["saldo_today"]  # nominal, com a inflação
    assert "fgts" not in {x["asset_class"] for x in out["allocation"]}
    # só a renda (sem perfil) não diz se é carteira assinada: sem FGTS
    assert ap.build(ap.Answers("conservador", monthly=2_000, gross_income=16_000), MARKET, [])["fgts"] is None
