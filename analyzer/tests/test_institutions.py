import pytest

from analyzer.market import institutions as inst


def test_parse_json_normalizes_products_and_fee_types():
    text = 'Segue:\n```json\n{"fees": [{"product": "Ações", "fee_type": "Taxa de custódia", "value_text": " Isento ", "is_free": true},' \
           '{"product": "CDB", "fee_type": "algo estranho", "value_text": "R$ 0", "is_free": true}]}\n```'
    result = inst.parse_json(text, inst.FeeExtraction)
    assert [(f.product, f.fee_type, f.value_text) for f in result.fees] == [
        ("acoes", "custodia", "Isento"), ("renda_fixa", "outra", "R$ 0")]


def test_parse_json_without_object_fails():
    with pytest.raises(ValueError):
        inst.parse_json("não achei nada", inst.FeeExtraction)


def test_suggestion_site_becomes_bare_domain():
    s = inst.Suggestion(name="X", kind="corretora", site="https://www.Exemplo.com.br/taxas", reason="r")
    assert s.site == "exemplo.com.br"


def test_page_text_strips_scripts(monkeypatch):
    html = "<html><script>alert(1)</script><nav>menu</nav><p>" + "Corretagem zero em ações. " * 20 + "</p></html>"

    class Resp:
        headers = {"content-type": "text/html"}
        text = html

    monkeypatch.setattr(inst.http, "get", lambda *a, **k: Resp())
    text = inst.page_text("https://exemplo.com.br")
    assert "alert" not in text and "menu" not in text and text.startswith("Corretagem zero")


def test_save_fees_keeps_current_value_and_marks_change(monkeypatch):
    calls = []
    monkeypatch.setattr(inst.db, "fetch_all", lambda *a: [
        {"id": 1, "product": "acoes", "fee_type": "corretagem", "value_text": "Isento"},
        {"id": 2, "product": "tesouro", "fee_type": "custodia", "value_text": "0,20% a.a."}])
    monkeypatch.setattr(inst.db, "execute", lambda sql, params=None: calls.append((sql.split()[0], params)))
    fees = [inst.FeeItem(product="acoes", fee_type="corretagem", value_text="isento", is_free=True),
            inst.FeeItem(product="tesouro", fee_type="custodia", value_text="0,10% a.a.", is_free=False),
            inst.FeeItem(product="fiis", fee_type="corretagem", value_text="Isento", is_free=True)]
    assert inst.save_fees("x", fees, "https://x") == 3
    same, changed, new = calls
    assert same[1] == ("https://x", 1)  # só confirma a data
    assert changed[1] == ("0,10% a.a.", False, "https://x", 2)  # vira pendência, não sobrescreve
    assert new[0] == "INSERT" and new[1][1:3] == ("fiis", "corretagem")


def test_read_falls_back_to_claude_search(monkeypatch):
    monkeypatch.setattr(inst, "page_text", lambda url: (_ for _ in ()).throw(ValueError("JS")))
    found = inst.FeeExtraction(fees_url="https://x.com.br/taxas", fees=[])
    monkeypatch.setattr(inst, "research_fees", lambda name, site: found)
    row = {"name": "X", "site": "x.com.br", "fees_url": "https://x.com.br/old"}
    assert inst._read(row, use_claude=True) is found
    with pytest.raises(RuntimeError, match="página: JS"):
        inst._read(row, use_claude=False)


def test_curated_list_is_valid():
    items = inst.curated()
    assert len({i["slug"] for i in items}) == len(items)
    assert all(i["kind"] in inst.KINDS and "/" not in i["site"] for i in items)


def test_grounded_drops_invented_values():
    page = "Custódia do Tesouro Selic: 0,20% ao ano acima de R$ 10.000. Corretagem em ações: isenta."
    ok = inst.FeeItem(product="tesouro", fee_type="custodia", value_text="0,20% a.a. acima de R$ 10.000", is_free=False)
    free = inst.FeeItem(product="acoes", fee_type="corretagem", value_text="Isento", is_free=True)
    invented = inst.FeeItem(product="acoes", fee_type="custodia", value_text="R$ 4,90", is_free=False)
    junk = inst.FeeItem(product="acoes", fee_type="corretagem", value_text="CAIXA Topo", is_free=False)
    assert [inst.grounded(f, page) for f in (ok, free, invented, junk)] == [True, True, False, False]


def test_relevant_text_keeps_fee_sentences():
    text = "Abra sua conta. " * 2000 + "A corretagem é zero. O valor é R$ 0,00. Fim."
    out = inst.relevant_text(text, limit=500)
    assert "corretagem é zero" in out and "R$ 0,00" in out and len(out) <= 500


def test_since_parses_ifdata_month():
    from datetime import date
    assert inst.since(194501) == date(1945, 1, 1)
    assert inst.since(None) is None and inst.since(0) is None


def test_build_profiles_uses_conglomerate_values():
    cadastro = [
        {"CodInst": "62169875", "NomeInstituicao": "NU INVESTIMENTOS", "DataInicioAtividade": 196807,
         "CodConglomeradoPrudencial": "C0084693"},
        {"CodInst": "60889128", "NomeInstituicao": "BANCO SOFISA", "DataInicioAtividade": 196104,
         "CodConglomeradoPrudencial": None},
        {"CodInst": "99999999", "NomeInstituicao": "OUTRA", "DataInicioAtividade": 200001, "CodConglomeradoPrudencial": None},
    ]
    values = {"C0084693": {"total_assets": 1e11, "credit_clients": 3.5e7}, "60889128": {"equity": 1e9}}
    p = inst.build_profiles({"62169875", "60889128"}, cadastro, values)
    assert set(p) == {"62169875", "60889128"}
    assert p["62169875"]["total_assets"] == 1e11 and p["62169875"]["credit_clients"] == 35_000_000
    assert p["60889128"]["equity"] == 1e9 and p["60889128"]["total_assets"] is None


def test_latest_ifdata_month_walks_back_quarters(monkeypatch):
    from datetime import date
    asked = []
    monkeypatch.setattr(inst, "_ifdata", lambda res, params: asked.append(params["@AnoMes"]) or
                        ([{"x": 1}] if params["@AnoMes"] == "202609" else []))
    assert inst.latest_ifdata_month(date(2026, 12, 21)) == "202609"
    assert asked == ["202612", "202609"]
    asked.clear()
    monkeypatch.setattr(inst, "_ifdata", lambda res, params: asked.append(params["@AnoMes"]) or [])
    with pytest.raises(RuntimeError):
        inst.latest_ifdata_month(date(2027, 2, 1))
    assert asked[:2] == ["202612", "202609"]


def test_curated_cnpjs_are_bc_roots():
    assert all(len(str(i["cnpj"])) == 8 for i in inst.curated() if i.get("cnpj"))
