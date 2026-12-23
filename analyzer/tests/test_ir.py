"""Módulo IR: tabelas, motor (casos conferidos à mão), PGBL, MEI, conferência de regras e API."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from analyzer.ir import engine, store
from analyzer.ir import rules as ir_rules
from analyzer.ir.schemas import Answers, Dependent, Mei
from analyzer.migrate import MIGRATIONS_DIR

V26 = ir_rules.defaults(2026)
V25 = ir_rules.defaults(2025)
INSS_16K_2026 = 988.09  # 1621x7,5% + (2902,84-1621)x9% + (4354,27-2902,84)x12% + (8475,55-4354,27)x14%


def clt(salary: float, **kw) -> Answers:
    base = {"year": 2026, "salario_mensal": salary, "ferias": False, "decimo_terceiro": False, "irrf_mensal": 0}
    return Answers(**{**base, **kw})


# --- regras ------------------------------------------------------------------------------------------

def test_every_rule_has_source_and_basis():
    for r in ir_rules.RULES:
        assert r.source_url.startswith("https://") and r.legal_basis and r.label, r.key
        assert r.status in ("confirmado", "pendente", "previsto")
        assert ir_rules.official(r.source_url), r.key


def test_both_years_have_the_same_keys_except_lei_15270():
    only_2026 = set(V26) - set(V25)
    assert only_2026 == {"reducao_mensal", "reducao_anual"}
    assert set(V25) <= set(V26)


def test_2026_values_from_lei_15270():
    assert V26["desconto_simplificado_teto"] == 17640.00
    assert V25["desconto_simplificado_teto"] == 16754.34
    assert V26["tabela_anual"][0]["ate"] == 29145.60


def test_annual_table_is_continuous():
    for year in (2025, 2026):
        t = ir_rules.defaults(year)["tabela_anual"]
        for row, nxt in zip(t, t[1:], strict=False):
            x = row["ate"]
            assert abs((x * row["aliquota"] - row["deduzir"]) - (x * nxt["aliquota"] - nxt["deduzir"])) < 0.05


def test_effective_year_falls_back_to_latest():
    assert ir_rules.effective_year(2026) == 2026
    assert ir_rules.effective_year(2030) == max(ir_rules.YEARS)
    assert ir_rules.effective_year(2020) == min(ir_rules.YEARS)


def test_official_domains():
    assert ir_rules.official("https://www.planalto.gov.br/ccivil_03/leis/l9250.htm")
    assert ir_rules.official("https://www.gov.br/receitafederal/x")
    assert not ir_rules.official("https://www.contabeis.com.br/noticias/1")
    assert not ir_rules.official("https://gov.br.example.com/")
    assert not ir_rules.official(None)


def test_grounded_accepts_cents():
    assert ir_rules.grounded(17640.0, "brl", "Limite anual de desconto simplificado: R$ 17.640,00")
    assert ir_rules.grounded(0.12, "pct", "até 12% dos rendimentos")
    assert not ir_rules.grounded(17640.0, "brl", "R$ 16.754,34")


def test_version_changes_with_value_or_status():
    v = ir_rules.version({"a": 1}, {"a": "confirmado"})
    assert v != ir_rules.version({"a": 2}, {"a": "confirmado"})
    assert v != ir_rules.version({"a": 1}, {"a": "pendente"})


def test_apply_checks_unofficial_source_only_flags(monkeypatch):
    calls = []
    monkeypatch.setattr("analyzer.db.execute", lambda sql, params=None: calls.append((sql, params)))
    monkeypatch.setattr("analyzer.db.json", lambda v: v)
    due = [{"year": 2026, "key": "dependente_anual", "unit": "brl", "value": 2275.08}]
    blog = SimpleNamespace(key="dependente_anual", value=2500.0, source_url="https://blog.example.com/x",
                           evidence="dedução de R$ 2.500,00 por dependente")
    assert ir_rules.apply_checks(due, [blog], "teste") == 0
    assert "status = 'pendente'" in calls[0][0]
    assert not any("ir_rule_changes" in sql for sql, _ in calls)


def test_apply_checks_official_change_is_logged(monkeypatch):
    calls = []
    monkeypatch.setattr("analyzer.db.execute", lambda sql, params=None: calls.append((sql, params)))
    monkeypatch.setattr("analyzer.db.json", lambda v: v)
    due = [{"year": 2026, "key": "dependente_anual", "unit": "brl", "value": 2275.08}]
    gov = SimpleNamespace(key="dependente_anual", value=2500.0, source_url="https://www.gov.br/receitafederal/t",
                          evidence="Dedução anual por dependente: R$ 2.500,00")
    assert ir_rules.apply_checks(due, [gov], "teste") == 1
    assert any("ir_rule_changes" in sql for sql, _ in calls)


def test_apply_checks_ignores_number_missing_from_evidence(monkeypatch):
    calls = []
    monkeypatch.setattr("analyzer.db.execute", lambda sql, params=None: calls.append((sql, params)))
    monkeypatch.setattr("analyzer.db.json", lambda v: v)
    due = [{"year": 2026, "key": "dependente_anual", "unit": "brl", "value": 2275.08}]
    bad = SimpleNamespace(key="dependente_anual", value=9999.0, source_url="https://www.gov.br/x", evidence="sem número")
    assert ir_rules.apply_checks(due, [bad], "teste") == 0
    assert len(calls) == 1 and "checked_at" in calls[0][0]  # só marca como conferida


def test_migration_creates_tables():
    sql = (MIGRATIONS_DIR / "V11__ir.sql").read_text()
    for table in ("ir_rules", "ir_rule_changes", "ir_profiles", "ir_simulations"):
        assert f"CREATE TABLE {table}" in sql


# --- tabelas e retenção ------------------------------------------------------------------------------

def test_inss_progressive_2026():
    assert engine.inss_employee(16000, V26["inss_tabela"]) == pytest.approx(INSS_16K_2026, abs=0.01)
    assert engine.inss_employee(1000, V26["inss_tabela"]) == pytest.approx(75.0)


def test_monthly_reduction_zeroes_tax_up_to_5000():
    a = Answers(year=2026, salario_mensal=5000, ferias=False, decimo_terceiro=False)
    assert engine.payroll(a, V26)["irrf_mensal"] == 0
    # sem a Lei 15.270 (2025), o mesmo salário pagava ~R$ 312,89
    assert engine.payroll(a.model_copy(update={"year": 2025}), V25)["irrf_mensal"] > 300


def test_reduction_formula_and_limits():
    red = V26["reducao_anual"]
    assert engine.reduction(50000, red) == 2694.15
    assert engine.reduction(70000, red) == pytest.approx(8429.73 - 0.095575 * 70000)
    assert engine.reduction(88200.01, red) == 0
    assert engine.reduction(100000, None) == 0


# --- casos de ouro (conferidos à mão) ----------------------------------------------------------------

def test_low_income_pays_nothing():
    r = engine.simulate(clt(3000, inss_mensal=240), V26)
    assert r["simplificada"]["imposto_devido"] == 0 and r["completa"]["imposto_devido"] == 0


def test_annual_reduction_in_simplified():
    r = engine.simulate(Answers(year=2026, outros_tributaveis_anual=70000), V26)
    # base 56.000 -> 4.495,34 pela tabela; redução 8.429,73 - 0,095575 x 70.000 = 1.739,48
    assert r["simplificada"]["imposto_devido"] == pytest.approx(2755.86, abs=0.01)


def test_case_clt_16k_without_deductions_simplified_wins():
    """Caso da conversa: CLT de R$ 16 mil, sem dependentes, plano de saúde pelo CNPJ, sem PGBL."""
    r = engine.simulate(clt(16000, inss_mensal=INSS_16K_2026), V26)
    assert r["simplificada"]["imposto_devido"] == pytest.approx(37044.34, abs=0.01)
    assert r["completa"]["imposto_devido"] == pytest.approx(38634.64, abs=0.01)
    assert r["melhor"] == "simplificada"
    assert r["simplificada"]["aliquota_marginal"] == pytest.approx(0.275)


def test_case_clt_16k_pgbl_break_even_and_limit():
    p = engine.pgbl_analysis(clt(16000, inss_mensal=INSS_16K_2026), V26)
    assert p["limite"] == pytest.approx(23040.00)
    # empate: 17.640 (desconto simplificado) - 11.857,08 (INSS)
    assert p["empate"] == pytest.approx(5782.92, abs=0.05)
    # economia real no limite: (23.040 - 5.782,92) x 27,5%
    assert p["economia_no_limite"] == pytest.approx(4745.70, abs=0.05)
    assert p["curva"][0] == {"aporte": 0.0, "economia": 0.0}
    assert all(b["economia"] >= a["economia"] for a, b in zip(p["curva"], p["curva"][1:], strict=False))


def test_case_clt_16k_health_plan_in_cpf_what_if():
    a = clt(16000, inss_mensal=INSS_16K_2026, plano_saude_mei_anual=18000)
    r = engine.simulate(a, V26)
    assert r["plano_no_cpf_economizaria"] == pytest.approx(37044.34 - 33684.64, abs=0.05)
    assert any("pagos pelo MEI" in w["texto"] for w in r["avisos"])


def test_pgbl_without_inss_does_not_deduct():
    a = clt(16000, inss_mensal=0, contribui_previdencia_oficial=False, pgbl_anual=20000)
    r = engine.simulate(a, V26)
    assert r["completa"]["detalhe_deducoes"]["pgbl"] == 0
    assert r["pgbl"]["disponivel"] is False
    assert any(w["nivel"] == "alerta" for w in r["avisos"])


def test_education_is_capped_per_person_and_health_is_not():
    a = clt(10000, inss_mensal=800, educacao_titular_anual=10000, saude_titular_anual=30000,
            dependentes=[Dependent(educacao_anual=1000)])
    d = engine.simulate(a, V26)["completa"]["detalhe_deducoes"]
    assert d["educacao"] == pytest.approx(3561.50 + 1000)
    assert d["saude"] == 30000 and d["dependentes"] == 2275.08


def test_dependent_income_enters_only_the_complete_model():
    a = clt(8000, inss_mensal=800, dependentes=[Dependent(renda_tributavel_anual=10000)])
    r = engine.simulate(a, V26)
    assert r["completa"]["rendimentos_tributaveis"] - r["simplificada"]["rendimentos_tributaveis"] == 10000


def test_more_deductions_never_raise_tax():
    base = clt(12000, inss_mensal=900)
    prev = engine.best_tax(base, V26)
    for extra in (1000, 5000, 20000, 60000):
        cur = engine.best_tax(base.model_copy(update={"saude_titular_anual": extra}), V26)
        assert cur <= prev + 1e-9
        prev = cur


def test_thirteenth_is_reported_apart():
    a = Answers(year=2026, salario_mensal=16000, irrf_mensal=0)
    r = engine.simulate(a, V26)
    assert r["payroll"]["decimo_terceiro"]["bruto"] == 16000
    assert r["simplificada"]["rendimentos_tributaveis"] == pytest.approx(16000 * 12 + 16000 / 3)


# --- MEI ---------------------------------------------------------------------------------------------

def mei_case(**kw) -> Answers:
    m = {"ativo": True, "atividade": "servicos", "receita_anual": 60000, "das_anual": 1032, "outras_despesas_anual": 6000}
    return Answers(year=2026, mei=Mei(**{**m, **kw}))


def test_mei_services_without_bookkeeping():
    s = engine.mei_split(mei_case(), V26)
    assert s["lucro"] == pytest.approx(52968)
    assert s["isento"] == pytest.approx(0.32 * 60000 - 1032)
    assert s["tributavel"] == pytest.approx(52968 - 18168)


def test_mei_with_bookkeeping_is_all_exempt():
    s = engine.mei_split(mei_case(escrituracao=True, lucro_contabil_anual=50000), V26)
    assert s["isento"] == 50000 and s["tributavel"] == 0


def test_mei_alerts():
    r = engine.simulate(mei_case(receita_anual=90000, ocupacao="Desenvolvedor de software"), V26)
    texts = " ".join(w["texto"] for w in r["avisos"])
    assert "limite anual" in texts and "tecnologia" in texts


# --- API ---------------------------------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    from analyzer.api.app import create_app

    def no_db(*a, **k):
        raise RuntimeError("sem banco no teste")

    monkeypatch.setattr(ir_rules, "rows", no_db)
    return TestClient(create_app(with_scheduler=False, run_now=False))


def test_api_simulate_draft_uses_code_rules(client):
    r = client.post("/api/ir/simulate", json={"year": 2026, "answers": {"salario_mensal": 16000, "inss_mensal": 988.09,
                                                                          "irrf_mensal": 0, "ferias": False,
                                                                          "decimo_terceiro": False}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["melhor"] == "simplificada" and body["cached"] is False and body["rules_year"] == 2026


def test_api_rejects_invalid_answers(client):
    r = client.post("/api/ir/simulate", json={"year": 2026, "answers": {"salario_mensal": -1}})
    assert r.status_code == 422


def test_api_simulate_with_profile_caches(client, monkeypatch):
    saved = {}
    monkeypatch.setattr(store, "get_profile", lambda pid: {"id": pid, "year": 2026, "answers": {"salario_mensal": 9000}})
    monkeypatch.setattr(store, "cached_simulation", lambda pid, h, v: saved.get((pid, h, v)))

    def save(pid, h, v, result):
        saved[(pid, h, v)] = {**result, "simulation_id": 1, "cached": True}
        return 1

    monkeypatch.setattr(store, "save_simulation", save)
    first = client.post("/api/ir/simulate", json={"profile_id": 5}).json()
    second = client.post("/api/ir/simulate", json={"profile_id": 5}).json()
    assert first["cached"] is False and second["cached"] is True and first["simplificada"] == second["simplificada"]


def test_store_answers_hash_is_order_independent():
    assert store.answers_hash({"a": 1, "b": 2}) == store.answers_hash({"b": 2, "a": 1})


def test_mei_warns_when_das_looks_like_total_expenses():
    """Caso real: DAS de R$ 10 mil no ano derruba a parte isenta para R$ 6 mil."""
    a = mei_case(receita_anual=50000, das_anual=10000, outras_despesas_anual=0)
    r = engine.simulate(a, V26)
    assert r["mei"]["limite_isento"] == pytest.approx(6000)
    assert any("DAS informado" in w["texto"] for w in r["avisos"])
    ok = engine.simulate(mei_case(receita_anual=50000, das_anual=1033, outras_despesas_anual=8967), V26)
    assert ok["mei"]["lucro"] == pytest.approx(40000) and ok["mei"]["tributavel"] == pytest.approx(40000 - (16000 - 1033))
    assert not any("DAS informado" in w["texto"] for w in ok["avisos"])


# --- ocupações do MEI ----------------------------------------------------------------------------------

def _cell(text):
    return {"type": "data", "value": [{"type": "p", "children": [{"text": text}]}]}


def test_parse_letter_reads_plone_table():
    from analyzer.ir import mei_occupations as mo

    page = {"modified": "2021-12-10T18:37:53+00:00", "blocks": {
        "x": {"plaintext": "Anexo XI"},
        "t": {"table": {"rows": [
            {"cells": [_cell(""), _cell("")]},
            {"cells": [_cell("OCUPAÇÃO"), _cell("CNAE")]},
            {"cells": [_cell("AÇOUGUEIRO(A)  INDEPENDENTE"), _cell("4722-9/01")]},
            {"cells": [_cell("ACABADOR(A) DE CALÇADOS INDEPENDENTE"), _cell("1531-9/02")]},
        ]}}}}
    rows = mo.parse_letter(page, "a")
    assert [r["occupation"] for r in rows] == ["AÇOUGUEIRO(A) INDEPENDENTE", "ACABADOR(A) DE CALÇADOS INDEPENDENTE"]
    assert [r["atividade"] for r in rows] == ["comercio", "industria"]
    assert rows[0]["source_url"].endswith("/atividades-permitidas/a") and rows[0]["page_modified"].startswith("2021")


def test_activity_from_cnae():
    from analyzer.ir.mei_occupations import atividade

    assert atividade("4930-2/01") == "transporte_cargas"
    assert atividade("4923-0/01") == "transporte_passageiros"
    assert atividade("4712-1/00") == "comercio"
    assert atividade("9602-5/01") == "servicos"
    assert atividade("6201-5/01") == "servicos"


def test_is_allowed_ignores_accents_and_case():
    from analyzer.ir.mei_occupations import is_allowed

    names = ["AÇOUGUEIRO(A) INDEPENDENTE"]
    assert is_allowed("acougueiro(a) independente", names) is True
    assert is_allowed("Desenvolvedor de software", names) is False
    assert is_allowed("qualquer", []) is None


def test_occupation_outside_official_list_is_an_alert():
    a = mei_case(ocupacao="Desenvolvedor de software")
    r = engine.simulate(a, V26, {"mei_ocupacao_permitida": False})
    assert any(w["nivel"] == "alerta" and "lista oficial" in w["texto"] for w in r["avisos"])


# --- plano de saúde dividido e patrimônio ----------------------------------------------------------------

def test_health_plan_split_only_cpf_part_deducts():
    a = clt(16000, inss_mensal=INSS_16K_2026, plano_saude_cpf_anual=6000, plano_saude_mei_anual=12000)
    r = engine.simulate(a, V26)
    assert r["completa"]["detalhe_deducoes"]["saude"] == 6000
    assert r["plano_no_cpf_economizaria"] is not None
    assert any("pagos pelo MEI" in w["texto"] for w in r["avisos"])


def test_legacy_single_health_plan_is_converted():
    old = Answers(year=2026, plano_saude_anual=18000, plano_pago_por="cnpj")
    assert old.plano_saude_mei_anual == 18000 and old.plano_saude_cpf_anual == 0
    assert Answers(year=2026, plano_saude_anual=5000).plano_saude_cpf_anual == 5000


def test_assets_summary_and_obligation():
    a = Answers(year=2026, bens=[{"tipo": "casa", "valor_pago": 600000, "financiado": True, "saldo_devedor": 200000},
                                 {"tipo": "veiculo", "valor_pago": 90000},
                                 {"tipo": "investimento", "valor_pago": 150000}])
    p = engine.simulate(a, V26)["patrimonio"]
    assert p["total"] == 840000 and p["obriga_declarar"] is True and p["dividas_a_declarar"] == 200000
    assert {g["grupo"] for g in p["grupos"]} == {"Imóveis", "Bens móveis (veículos)", "Aplicações, fundos e cripto"}
    assert engine.simulate(Answers(year=2026), V26)["patrimonio"] is None


# --- FGTS e projeção do ano --------------------------------------------------------------------------

def test_fgts_deposits_include_vacation_third_and_13th():
    f = engine.fgts(Answers(year=2026, salario_mensal=16000, fgts_saldo=50000), V26)
    assert f["deposito_mensal"] == 1280
    assert f["depositos_ano"] == pytest.approx(0.08 * (16000 * 12 + 16000 / 3 + 16000), abs=0.01)
    assert f["saldo_fim_estimado"] == pytest.approx(50000 * 1.03 + f["depositos_ano"] * 1.015, abs=0.01)
    assert engine.fgts(Answers(year=2026, mei={"ativo": True, "receita_anual": 50000}), V26) is None


def test_fgts_does_not_change_tax():
    a = Answers(year=2026, salario_mensal=16000)
    assert engine.best_tax(a, V26) == engine.best_tax(a.model_copy(update={"fgts_saldo": 90000}), V26)


def test_year_projection_matches_annual_totals():
    a = Answers(year=2026, salario_mensal=16000, mes_ferias=7)
    r = engine.simulate(a, V26)
    p, pay = r["projecao_ano"], r["payroll"]
    t = p["totais"]
    assert len(p["meses"]) == 12 and p["meses"][6]["ferias_terco"] == pytest.approx(16000 / 3, abs=0.01)
    assert p["meses"][10]["decimo_terceiro"] == 8000 and p["meses"][10]["inss"] == pytest.approx(pay["inss_mensal"])
    # IR e INSS do ano = os da declaração + os do 13º (tributação exclusiva)
    assert t["irrf"] == pytest.approx(pay["irrf_anual"] + pay["decimo_terceiro"]["ir"], abs=0.1)
    assert t["inss"] == pytest.approx(pay["inss_anual"] + pay["decimo_terceiro"]["inss"], abs=0.1)
    assert t["fgts"] == pytest.approx(r["fgts"]["depositos_ano"], abs=0.1)
    assert p["renda_liquida_ano"] == pytest.approx(t["total_no_bolso"] - r[r["melhor"]]["saldo"], abs=0.01)


def test_year_projection_with_mei_only():
    r = engine.simulate(mei_case(), V26)
    p = r["projecao_ano"]
    assert p["totais"]["bruto"] == 0 and p["totais"]["mei_lucro"] == pytest.approx(52968, abs=0.1)
    assert r["fgts"] is None and any("Só com MEI não há FGTS" in w["texto"] for w in r["avisos"])
