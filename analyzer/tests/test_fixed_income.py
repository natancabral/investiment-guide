from datetime import date

import pytest

from analyzer.market import fixed_income as offers
from analyzer.planner import fixed_income as cmp

BEFORE_2027 = date(2026, 12, 21)
AFTER_2027 = date(2027, 1, 4)
FLAT = [(0.04, 0.10)] * 40  # inflação 4%, Selic 10% todo ano


def _item(**over) -> dict:
    item = {
        "participant": {"brand": "BTG Investimentos", "cnpjNumber": "30306294000145"},
        "issuerInstitutionName": "Banco Stellantis ", "issuerInstitutionCnpjNumber": "62237425000176",
        "investmentType": "CDB", "targetAudience": "PESSOA_NATURAL",
        "index": {"indexer": "CDI", "issueRemunerationRate": {
            "prices": [{"interval": "1_FAIXA", "value": "1.000000", "operationRate": "0.250000"},
                       {"interval": "2_FAIXA", "value": "1.020000", "operationRate": "0.750000"},
                       {"interval": "3_FAIXA", "value": "0.000000", "operationRate": "0.000000"}],
            "minimum": "1.000000", "maximum": "1.020000"}},
        "investmentConditions": {"minimumAmount": "500.00", "redemptionTerm": "DATA_VENCIMENTO",
                                 "expirationPeriod": "361_1080", "gracePeriod": "361_1080"},
    }
    item.update(over)
    return item


def test_parse_offer_weights_bands_and_trims_issuer():
    row = offers.parse_offer(_item(), "u")
    assert row["issuer"] == "Banco Stellantis" and row["indexer"] == "CDI"
    assert row["rate_min"] == 1.0 and row["rate_max"] == 1.02
    assert row["rate_typical"] == pytest.approx(1.015)
    assert row["minimum_amount"] == 500 and row["term_bucket"] == "361_1080"


def test_parse_offer_skips_companies_and_missing_rates():
    assert offers.parse_offer(_item(targetAudience="PESSOA_JURIDICA"), "u") is None
    assert offers.parse_offer(_item(index={"indexer": "IPCA", "issueRemunerationRate": {
        "prices": [], "minimum": "0", "maximum": "0"}}), "u") is None
    assert offers.parse_offer(_item(index={"indexer": "OUTROS", "issueRemunerationRate": {"maximum": "1"}}), "u") is None


def test_parse_offer_accepts_percent_scale_and_maps_indexers():
    pre = offers.parse_offer(_item(index={"indexer": "PRE_FIXADO", "issueRemunerationRate": {
        "prices": [], "minimum": "13.5", "maximum": "14.0"}}), "u")
    assert pre["indexer"] == "PRE" and pre["rate_max"] == pytest.approx(0.14) and pre["rate_typical"] == pytest.approx(0.1375)
    di = offers.parse_offer(_item(index={"indexer": "DI", "issueRemunerationRate": {
        "prices": [], "minimum": "100", "maximum": "102.5"}}), "u")
    assert di["indexer"] == "CDI" and di["rate_max"] == pytest.approx(1.025)


def test_parse_page_dedupes_and_endpoints_from_directory():
    assert len(offers.parse_page({"data": [_item(), _item()]}, "u")) == 1
    directory = [{"AuthorisationServers": [{"ApiResources": [
        {"ApiFamilyType": offers.FAMILY, "ApiDiscoveryEndpoints": [{"ApiEndpoint": "https://a/x/"}, {"ApiEndpoint": "https://a/x"}]},
        {"ApiFamilyType": "opendata-investments_funds", "ApiDiscoveryEndpoints": [{"ApiEndpoint": "https://a/f"}]}]}]}]
    assert offers.endpoints(directory) == ["https://a/x"]


def test_tax_rate_letters_follow_law_15588():
    assert cmp.tax_rate("LCA", 900, BEFORE_2027) == 0.0
    assert cmp.tax_rate("LCI", 900, AFTER_2027) == 0.05
    assert cmp.tax_rate("CDB", 900, BEFORE_2027) == 0.15
    assert cmp.tax_rate("CDB", 200, BEFORE_2027) == 0.20


def test_net_matches_gross_up_rule():
    """LCA isenta de 85% do CDI empata com CDB de 100% quando o IR do CDB é 15%."""
    days = 1800
    lca = cmp.net("CDI", 0.85, days, "LCA", FLAT, cdi_spread=0, today=BEFORE_2027)
    cdb = cmp.net("CDI", 1.00, days, "CDB", FLAT, cdi_spread=0, today=BEFORE_2027)
    assert lca["tax_rate"] == 0 and cdb["tax_rate"] == 0.15
    # empate aproximado (o IR incide no fim, sobre o ganho acumulado, então não é exato)
    assert abs(lca["net_annual"] - cdb["net_annual"]) < 0.004


def test_net_prefixed_and_inflation():
    pre = cmp.net("PRE", 0.12, 365, "CDB", FLAT, today=BEFORE_2027)
    assert pre["net_annual"] == pytest.approx(0.12 * (1 - 0.175), rel=1e-3)
    ipca = cmp.net("IPCA", 0.06, 3650, "CDB", FLAT, today=BEFORE_2027)
    assert 0.04 < ipca["real_annual"] < 0.06  # IR também incide sobre a parte da inflação


def test_offer_rows_and_tesouro_rows():
    row = offers.parse_offer(_item(investmentConditions={"minimumAmount": "50", "redemptionTerm": "DIARIA",
                                                          "expirationPeriod": "1_360"}), "u")
    out = cmp.offer_rows([row], FLAT, today=BEFORE_2027)
    assert out[0]["days_used"] == 360 and out[0]["daily"] and out[0]["fgc"]
    bonds = [{"bond": "Tesouro Selic 2031", "maturity": "2031-03-01", "buy_rate": 0.05},
             {"bond": "Tesouro IPCA+ com Juros Semestrais 2035", "maturity": "2035-05-15", "buy_rate": 7.0},
             {"bond": "Tesouro Prefixado 2032", "maturity": "2032-01-01", "buy_rate": 14.0}]
    rows = cmp.tesouro_rows(bonds, FLAT, 0.002, today=BEFORE_2027)
    assert [r["bond"] for r in rows] == ["Tesouro Prefixado 2032", "Tesouro Selic 2031"]
    selic = rows[1]
    plain = cmp.net("SELIC+", 0.0005, selic["days_used"], "TESOURO", FLAT, today=BEFORE_2027)
    assert selic["net_annual"] < plain["net_annual"]  # custódia desconta


def test_unusual_rates_are_flagged():
    assert cmp.unusual("CDI", 4.0) and cmp.unusual("PRE", 0.02) and not cmp.unusual("CDI", 1.05)
    promo = offers.parse_offer(_item(index={"indexer": "CDI", "issueRemunerationRate": {
        "prices": [], "minimum": "1.5", "maximum": "4"}}), "u")
    assert cmp.offer_rows([promo], FLAT, today=BEFORE_2027)[0]["unusual"]


def test_ssl_context_trusts_icp_brasil_root_and_keeps_verification():
    ctx = offers.ssl_context()
    subjects = [dict(x[0] for x in c["subject"]).get("commonName") for c in ctx.get_ca_certs()]
    assert "Autoridade Certificadora Raiz Brasileira v10" in subjects
    assert len(subjects) > 100  # as raízes do certifi continuam lá
    assert ctx.verify_mode.name == "CERT_REQUIRED" and ctx.check_hostname


def test_distributor_names_are_unified():
    for brand in ("Itau", "ITAU UNIBANCO S A", "ITAU UNIBANCO S.A.", "Itaú Unibanco S.A", "Itaú"):
        assert offers.distributor_name(brand) == "Itaú"
    assert offers.distributor_name("BTG Banking") == offers.distributor_name("BTG Investimentos") == "BTG Pactual"
    assert offers.distributor_name("rico") == "Rico" and offers.distributor_name("xp") == "XP"  # plataformas separadas
    assert offers.distributor_name("BANCO DE NEGOCIOS NOVOS S/A") == "Banco de Negocios Novos"


def test_tidy_keeps_acronyms_and_drops_suffix():
    assert offers.tidy("BANCO BTG PACTUAL S/A") == "Banco BTG Pactual"
    assert offers.tidy("BANCO BS2 S.A.") == "Banco BS2"
    assert offers.tidy("Ita_Unibanco_SA") == "Ita Unibanco"


def test_issuer_names_group_by_cnpj_root():
    rows = [{"issuer": n, "issuer_cnpj": "30306294000145"} for n in ("BANCO BTG", "BPAC", "BANCO BTG PACTUAL S/A")]
    rows += [{"issuer": "Banco BTG Pactual", "issuer_cnpj": "30.306.294/0001-45"}]
    rows += [{"issuer": "BANCO FIBRA", "issuer_cnpj": "58616418000108"}]
    names = offers.issuer_names(rows)
    assert names == {"30306294": "Banco BTG Pactual", "58616418": "Banco Fibra"}


def _row(product="CDB", indexer="CDI", rate=1.0, term="1081+", minimum=100.0, redemption="DATA_VENCIMENTO", issuer="Banco X"):
    o = {"distributor": "XP", "issuer": issuer, "product": product, "indexer": indexer, "rate_min": rate, "rate_max": rate,
         "rate_typical": rate, "minimum_amount": minimum, "redemption": redemption, "term_bucket": term}
    return cmp.offer_rows([o], FLAT, today=BEFORE_2027)[0]


def test_profit_adds_up():
    r = _row()
    p = cmp.profit(10_000, r)
    assert p["gross_profit"] - p["fees"] - p["tax"] == pytest.approx(p["net_profit"])
    assert p["tax"] == pytest.approx(p["gross_profit"] * 0.15)
    bond = cmp.tesouro_rows([{"bond": "Tesouro Prefixado 2032", "maturity": "2032-01-01", "buy_rate": 14.0}], FLAT, 0.002,
                            today=BEFORE_2027)[0]
    pb = cmp.profit(10_000, bond)
    assert pb["fees"] > 0 and pb["gross_profit"] - pb["fees"] - pb["tax"] == pytest.approx(pb["net_profit"])


def test_options_group_filter_and_order():
    rows = [_row(rate=1.05), _row(rate=1.10, minimum=50_000), _row(product="LCA", rate=0.9), _row(indexer="PRE", rate=0.13),
            _row(indexer="IPCA", rate=0.07), _row(rate=1.02, term="1_360", redemption="DIARIA"),
            _row(rate=3.0, term="1_360")]  # promoção: fora
    out = cmp.options(rows, [], 10_000, "ipca", 20 * 365)
    assert [g["key"] for g in out["groups"]] == ["ipca", "isento", "pre", "pos"]
    pos = next(g for g in out["groups"] if g["key"] == "pos")
    assert [o["rate_typical"] for o in pos["offers"]] == [1.05, 1.02]  # mínimo de 50 mil e promoção saem
    assert all("net_profit" in o for g in out["groups"] for o in g["offers"])
    short = cmp.options(rows, [], 10_000, "selic", 365, daily=True)
    assert [o["rate_typical"] for g in short["groups"] for o in g["offers"]] == [1.02]
    assert not out["above_fgc"] and cmp.options(rows, [], 300_000, "pre", 3650)["above_fgc"]


def test_options_per_group_and_unusual():
    rows = [_row(rate=1.0 + i / 100, issuer=f"Banco {i}") for i in range(10)] + [_row(rate=3.0, term="1_360")]
    out = cmp.options(rows, [], 10_000, "selic", 3650, per_group=3)
    pos = out["groups"][0]
    assert len(pos["offers"]) == 3 and pos["available"] == 10
    more = cmp.options(rows, [], 10_000, "selic", 3650, per_group=50, include_unusual=True)["groups"][0]
    assert len(more["offers"]) == 11 and more["offers"][0]["rate_typical"] == 3.0
