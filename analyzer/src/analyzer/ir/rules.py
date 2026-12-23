"""Regras do IR da pessoa física por ano-calendário, guardadas na tabela ir_rules.

Regra de contador: número só vem de norma ou da Receita (fontes de nível 1 e 2). Cada valor abaixo traz a
norma, a URL e o trecho conferido em 23/12/2026. "pendente" quer dizer que o valor veio de um resumo da
página oficial, e não do texto literal: entra na conta, mas a tela avisa até a conferência confirmar.

Toda semana as regras automáticas vencidas são buscadas de novo (mesmo método de planner/rules.py). Um valor
só muda se o trecho citado trouxer o número novo E a fonte for oficial; fora disso a regra fica pendente.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlparse

log = logging.getLogger(__name__)
STALE_DAYS = 7
OFFICIAL_DOMAINS = ("planalto.gov.br", "gov.br", "in.gov.br", "receita.fazenda.gov.br", "fazenda.gov.br")

PLANALTO = "https://www.planalto.gov.br/ccivil_03/"
L9250 = f"{PLANALTO}leis/l9250.htm"
L15270 = f"{PLANALTO}_ato2023-2026/2025/lei/l15270.htm"
L9532 = f"{PLANALTO}leis/l9532.htm"
L9249 = f"{PLANALTO}leis/l9249.htm"
LC123 = f"{PLANALTO}leis/lcp/lcp123.htm"
RFB_2026 = "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/tabelas/2026"
RFB_2025 = "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/tabelas/2025"
INSS = "https://www.gov.br/inss/pt-br/direitos-e-deveres/inscricao-e-contribuicao/tabela-de-contribuicao-mensal"
L8036 = f"{PLANALTO}leis/l8036consol.htm"
MEI_FAQ = "https://www.gov.br/empresas-e-negocios/pt-br/empreendedor/perguntas-frequentes"


@dataclass(frozen=True)
class IrRule:
    year: int
    key: str
    value: object
    unit: str          # pct | brl | table
    category: str      # tabela | deducao | limite | mei | inss
    label: str
    legal_basis: str
    source_url: str
    evidence: str = ""
    status: str = "confirmado"
    note: str = ""
    trust: int = 1
    auto: bool = True
    terms: str = field(default="", compare=False)  # regex para achar notícias sobre a regra


def _table(rows: list[tuple[float | None, float, float]]) -> list[dict]:
    return [{"ate": ate, "aliquota": a, "deduzir": d} for ate, a, d in rows]


def _inss(rows: list[tuple[float, float]]) -> list[dict]:
    return [{"ate": ate, "aliquota": a} for ate, a in rows]


MONTHLY_FROM_MAY_2025 = _table([(2428.80, 0, 0), (2826.65, 0.075, 182.16), (3751.05, 0.15, 394.16),
                                (4664.68, 0.225, 675.49), (None, 0.275, 908.73)])
MEI_PRESUMPTION = {"comercio": 0.08, "industria": 0.08, "transporte_cargas": 0.08,
                   "transporte_passageiros": 0.16, "servicos": 0.32}


def _common(year: int, rfb: str) -> list[IrRule]:
    """Regras que não mudaram entre 2025 e 2026."""
    return [
        IrRule(year, "tabela_mensal", MONTHLY_FROM_MAY_2025, "table", "tabela",
               "Tabela progressiva mensal (retenção na fonte)", "Lei 15.191/2025", rfb,
               "De R$ 2.428,81 até R$ 2.826,65 | 7,5% | R$ 182,16", trust=2, auto=False,
               note="Em 2025 vale de maio em diante; de janeiro a abril a faixa isenta era menor."
               if year == 2025 else ""),
        IrRule(year, "desconto_simplificado_pct", 0.20, "pct", "deducao", "Desconto simplificado: % dos rendimentos",
               "Lei 9.250/1995, art. 10", L9250, "dedução de 20% (vinte por cento) do valor dos rendimentos tributáveis",
               terms=r"desconto simplificado|declara[cç][aã]o simplificada"),
        IrRule(year, "desconto_simplificado_mensal", 607.20, "brl", "deducao", "Desconto simplificado mensal (fonte)",
               "Lei 9.250/1995, art. 4º", rfb, "Limite mensal de desconto simplificado: R$ 607,20", trust=2,
               terms=r"desconto simplificado"),
        IrRule(year, "dependente_anual", 2275.08, "brl", "deducao", "Dedução anual por dependente",
               "Lei 9.250/1995, art. 8º, II, c", rfb, "Dedução anual por dependente: R$ 2.275,08", trust=2,
               terms=r"dependente"),
        IrRule(year, "dependente_mensal", 189.59, "brl", "deducao", "Dedução mensal por dependente (fonte)",
               "Lei 9.250/1995, art. 4º, III", L9250, "R$ 189,59 (...), a partir do mês de abril do ano-calendário de 2015",
               terms=r"dependente"),
        IrRule(year, "educacao_teto", 3561.50, "brl", "deducao", "Limite anual de educação por pessoa",
               "Lei 9.250/1995, art. 8º, II, b", rfb, "Limite anual de despesa com instrução: R$ 3.561,50", trust=2,
               terms=r"educa[cç][aã]o|instru[cç][aã]o"),
        IrRule(year, "pgbl_pct", 0.12, "pct", "deducao", "PGBL e previdência dedutível: % dos rendimentos tributáveis",
               "Lei 9.532/1997, art. 11", L9532,
               "limite de doze por cento do total dos rendimentos computados na determinação da base de cálculo",
               terms=r"PGBL|previd[eê]ncia privada"),
        IrRule(year, "mei_presuncao", MEI_PRESUMPTION, "table", "mei",
               "MEI: parcela isenta do lucro, em % da receita bruta, por atividade",
               "LC 123/2006, art. 14, §1º; Lei 9.249/1995, art. 15", LC123,
               "fica limitada ao valor resultante da aplicação dos percentuais de que trata o art. 15 da Lei nº 9.249",
               auto=False, note="Com escrituração contábil que mostre lucro maior, o limite não se aplica (art. 14, §2º)."),
        IrRule(year, "mei_limite", 81000.0, "brl", "mei", "MEI: faturamento máximo no ano",
               "LC 123/2006, art. 18-A, §1º", MEI_FAQ, "com limite de faturamento anual de R$ 81.000,00", trust=2,
               status="pendente", note="LC 227/2026 e LC 238/2026 alteraram a LC 123; falta conferir se mudaram o limite.",
               terms=r"\bMEI\b.{0,60}(limite|teto|fatura)"),
        IrRule(year, "mei_das_mensal_max", 87.05 if year == 2026 else 81.90, "brl", "mei",
               "MEI: maior DAS mensal (comércio e serviços juntos)", "Resolução CGSN 140/2018", MEI_FAQ,
               "R$ 87,05 (ambos)" if year == 2026 else "", trust=2, auto=False, status="confirmado" if year == 2026 else "pendente",
               note="Serve só para avisar quando o DAS informado parece alto demais." if year == 2026
               else "Valor de 2025 estimado (5% do salário mínimo + ICMS e ISS)."),
        IrRule(year, "obrigatoriedade_bens", 800000.0, "brl", "limite",
               "Bens e direitos em 31/12 acima dos quais é obrigatório declarar", "Instrução Normativa anual da DIRPF",
               "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/obrigatoriedade", trust=2,
               status="pendente", note="Limite das últimas declarações; a IN da declaração deste ano-calendário ainda "
               "precisa ser conferida.", terms=r"obrigad[oa]s? a declarar|obrigatoriedade"),
        IrRule(year, "fgts_pct", 0.08, "pct", "fgts", "FGTS: depósito do empregador sobre a remuneração (inclui 13º)",
               "Lei 8.036/1990, art. 15", L8036, "8 (oito) por cento da remuneração paga ou devida, no mês anterior",
               auto=False, note="Não sai do salário, não é tributado e não deduz. O saque é rendimento isento."),
        IrRule(year, "fgts_juros", 0.03, "pct", "fgts", "FGTS: juros ao ano, além da correção da poupança (TR)",
               "Lei 8.036/1990, art. 13", L8036, "capitalização juros de (três) por cento ao ano", auto=False,
               note="Há ainda distribuição de parte do resultado do fundo (art. 13, §5º). A garantia de rendimento "
               "mínimo igual ao IPCA (STF, ADI 5090) não foi conferida na fonte: a projeção a usa só como hipótese."),
        IrRule(year, "irpfm_limite", 600000.0, "brl", "limite", "Renda anual a partir da qual vale a tributação mínima",
               "Lei 9.250/1995, art. 16-A (Lei 15.270/2025)", L15270, "exceder R$ 600.000,00", auto=False),
    ]


RULES: list[IrRule] = [
    *_common(2025, RFB_2025),
    IrRule(2025, "tabela_anual", _table([(28467.20, 0, 0), (33919.80, 0.075, 2135.04), (45012.60, 0.15, 4679.03),
                                          (55976.16, 0.225, 8054.97), (None, 0.275, 10853.78)]),
           "table", "tabela", "Tabela progressiva anual (declaração)", "Lei 15.191/2025", RFB_2025,
           "Até R$ 28.467,20 isento", trust=2, auto=False),
    IrRule(2025, "desconto_simplificado_teto", 16754.34, "brl", "deducao", "Desconto simplificado: teto anual",
           "Lei 9.250/1995, art. 10, IX", RFB_2025, "Limite anual de desconto simplificado: R$ 16.754,34", trust=2,
           terms=r"desconto simplificado"),
    IrRule(2025, "inss_tabela", _inss([(1518.00, 0.075), (2793.88, 0.09), (4190.83, 0.12), (8157.41, 0.14)]),
           "table", "inss", "INSS do empregado (progressiva)", "Portaria Interministerial MPS/MF nº 6/2025", INSS,
           status="pendente", trust=2, auto=False, note="Valores conhecidos de 2025, ainda sem o trecho literal da portaria."),

    *_common(2026, RFB_2026),
    IrRule(2026, "tabela_anual", _table([(29145.60, 0, 0), (33919.80, 0.075, 2185.92), (45012.60, 0.15, 4729.91),
                                          (55976.16, 0.225, 8105.85), (None, 0.275, 10904.66)]),
           "table", "tabela", "Tabela progressiva anual (declaração)", "Lei 9.250/1995 com Lei 15.270/2025", RFB_2026,
           "Até R$ 29.145,60 isento · a partir do exercício 2027 (ano-calendário 2026)", trust=2, auto=False),
    IrRule(2026, "desconto_simplificado_teto", 17640.00, "brl", "deducao", "Desconto simplificado: teto anual",
           "Lei 9.250/1995, art. 10, X (Lei 15.270/2025)", RFB_2026,
           "Limite anual de desconto simplificado: R$ 17.640,00", trust=2, terms=r"desconto simplificado"),
    IrRule(2026, "reducao_mensal", {"ate": 5000.00, "maximo": 312.89, "limite": 7350.00, "a": 978.62, "b": 0.133145},
           "table", "tabela", "Redução mensal do imposto (isenção até R$ 5 mil)", "Lei 9.250/1995, art. 3º-A (Lei 15.270/2025)",
           L15270, "de R$ 5.000,01 até R$ 7.350,00: R$ 978,62 - (0,133145 x rendimentos tributáveis", auto=False,
           note="Também vale para o 13º salário (art. 3º-A, §3º)."),
    IrRule(2026, "reducao_anual", {"ate": 60000.00, "maximo": 2694.15, "limite": 88200.00, "a": 8429.73, "b": 0.095575},
           "table", "tabela", "Redução anual do imposto (declaração)", "Lei 9.250/1995, art. 11-A (Lei 15.270/2025)",
           L15270, "de R$ 60.000,01 até R$ 88.200,00: R$ 8.429,73 - (0,095575 x rendimentos tributáveis", auto=False),
    IrRule(2026, "inss_tabela", _inss([(1621.00, 0.075), (2902.84, 0.09), (4354.27, 0.12), (8475.55, 0.14)]),
           "table", "inss", "INSS do empregado (progressiva)", "Portaria Interministerial MPS/MF nº 13/2026", INSS,
           status="pendente", trust=2, auto=False,
           note="Lido em resumo da página do INSS; confira o teto (R$ 8.475,55) na portaria."),
]
YEARS = sorted({r.year for r in RULES})
BY_KEY = {(r.year, r.key): r for r in RULES}


def defaults(year: int) -> dict[str, object]:
    return {r.key: r.value for r in RULES if r.year == year}


def effective_year(year: int) -> int:
    """Ano cujas regras valem para o pedido: o próprio, ou o mais recente anterior (com aviso na simulação)."""
    known = [y for y in YEARS if y <= year]
    return known[-1] if known else YEARS[0]


def code_meta(year: int) -> dict:
    """Como load(), mas só com os valores do código (sem banco): para cálculos puros e testes."""
    eff = effective_year(year)
    values = defaults(eff)
    pending = [{"key": r.key, "label": r.label} for r in RULES if r.year == eff and r.status != "confirmado"]
    return {"year": year, "rules_year": eff, "fallback": eff != year, "values": values, "pending": pending,
            "stale": [], "version": version(values, {r.key: r.status for r in RULES if r.year == eff})}


# --- banco -------------------------------------------------------------------------------------------

def seed() -> None:
    """Cria as regras que faltam. Valor, fonte e status só são reescritos enquanto a conferência automática
    não tiver mexido na regra (checked_by = 'inicial'), para uma correção feita aqui chegar ao banco."""
    from analyzer import db

    db.execute_many(
        "INSERT INTO ir_rules (year, key, value, unit, category, label, legal_basis, source_url, source_trust, "
        "evidence, status, note, auto) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (year, key) DO UPDATE SET label = EXCLUDED.label, unit = EXCLUDED.unit, "
        "category = EXCLUDED.category, legal_basis = EXCLUDED.legal_basis, auto = EXCLUDED.auto, "
        "source_trust = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.source_trust ELSE ir_rules.source_trust END, "
        "value = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.value ELSE ir_rules.value END, "
        "source_url = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.source_url ELSE ir_rules.source_url END, "
        "evidence = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.evidence ELSE ir_rules.evidence END, "
        "status = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.status ELSE ir_rules.status END, "
        "note = CASE WHEN ir_rules.checked_by = 'inicial' THEN EXCLUDED.note ELSE ir_rules.note END",
        [(r.year, r.key, db.json(r.value), r.unit, r.category, r.label, r.legal_basis, r.source_url, r.trust,
          r.evidence, r.status, r.note, r.auto) for r in RULES])


def _row(r: dict) -> dict:
    return {**r, "updated_at": r["updated_at"].isoformat(), "checked_at": r["checked_at"].isoformat()}


def rows(year: int | None = None) -> list[dict]:
    from analyzer import db

    seed()
    if year is None:
        out = db.fetch_all("SELECT * FROM ir_rules ORDER BY year DESC, category, key")
    else:
        out = db.fetch_all("SELECT * FROM ir_rules WHERE year = %s ORDER BY category, key", (year,))
    order = {(r.year, r.key): n for n, r in enumerate(RULES)}
    return sorted((_row(r) for r in out), key=lambda r: (-r["year"], order.get((r["year"], r["key"]), 999)))


def changes(limit: int = 30) -> list[dict]:
    from analyzer import db

    out = db.fetch_all("SELECT * FROM ir_rule_changes ORDER BY changed_at DESC LIMIT %s", (limit,))
    return [{**r, "changed_at": r["changed_at"].isoformat()} for r in out]


def version(values: dict, statuses: dict | None = None) -> str:
    """Muda quando um valor (ou status) muda: a simulação guardada sabe que precisa ser refeita."""
    blob = json.dumps({"v": values, "s": statuses or {}}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def load(year: int) -> dict:
    """Regras em vigor para o ano: {year, values, pending, stale, version, fallback}. Usa o código se o banco falhar."""
    eff = effective_year(year)
    try:
        current = rows(eff)
    except Exception as exc:
        log.warning("regras do IR indisponíveis no banco, usando as do código: %s", exc)
        current = [{"key": r.key, "value": r.value, "status": r.status, "label": r.label,
                    "checked_at": datetime.now().isoformat()} for r in RULES if r.year == eff]
    values = {**defaults(eff), **{r["key"]: r["value"] for r in current}}
    statuses = {r["key"]: r["status"] for r in current}
    limit = time.time() - 30 * 86400
    return {
        "year": year, "rules_year": eff, "fallback": eff != year, "values": values,
        "pending": [{"key": r["key"], "label": r["label"]} for r in current if r["status"] != "confirmado"],
        "stale": [r["key"] for r in current if datetime.fromisoformat(r["checked_at"]).timestamp() < limit],
        "version": version(values, statuses),
    }


# --- conferência semanal -----------------------------------------------------------------------------

SYSTEM = """Você confere regras do Imposto de Renda da Pessoa Física (Brasil) para um ano-calendário.
Para cada regra, diga o valor EM VIGOR para aquele ano-calendário (não propostas, MPs que caducaram ou projetos).
Use SÓ fontes oficiais: planalto.gov.br, in.gov.br (Diário Oficial), gov.br/receitafederal,
normas.receita.fazenda.gov.br, gov.br/inss, gov.br/empresas-e-negocios. Responda SÓ com JSON:
{"rules": [{"key": "...", "value": 0.12, "source_url": "https://...", "evidence": "trecho curto e literal da fonte com o número"}]}
Valores "pct" são frações (12% = 0.12); "brl" em reais (R$ 17.640,00 = 17640.00).
Se não encontrar confirmação oficial para uma regra, deixe-a de fora. Nunca invente um número."""


def official(url: str | None) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


def _forms(v: float, unit: str) -> list[str]:
    """Jeitos de escrever o número num texto em português (inclui centavos: 17.640,00)."""
    from analyzer.planner.rules import _forms as base

    out = base(v, unit)
    if unit == "brl":
        s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        out += [s, s.replace(".", "")]
    return out


def grounded(value: float, unit: str, evidence: str) -> bool:
    return any(f in evidence for f in _forms(value, unit))


def plausible(old: float, new: float, unit: str) -> bool:
    if unit == "pct":
        return 0 <= new <= 0.6 and abs(new - old) <= 0.15
    return old * 0.5 <= new <= old * 3


def stale(all_rows: list[dict], days: float = STALE_DAYS) -> list[dict]:
    limit = time.time() - days * 86400
    return [r for r in all_rows if r["auto"] and r["unit"] in ("pct", "brl")
            and datetime.fromisoformat(r["checked_at"]).timestamp() < limit]


def _prompt(due: list[dict]) -> str:
    lines = ["Regras a conferir (ano-calendário | key | unidade | descrição | valor que temos | norma):"]
    lines += [f"- {r['year']} | {r['key']} | {r['unit']} | {r['label']} | {r['value']} | {r['legal_basis']}" for r in due]
    return "\n".join(lines)


def apply_checks(due: list[dict], checks: list, by: str) -> int:
    """Grava o que a conferência trouxe. Devolve quantos valores mudaram."""
    from analyzer import db

    by_key = {r["key"]: r for r in due}
    changed = 0
    for c in checks:
        row = by_key.get(c.key)
        if not row or not grounded(c.value, row["unit"], c.evidence):
            continue
        old = float(row["value"])
        if not official(c.source_url):
            # notícia ou blog: só sinaliza; o número não entra na conta
            if abs(c.value - old) > 1e-9:
                db.execute("UPDATE ir_rules SET status = 'pendente', note = %s WHERE year = %s AND key = %s",
                           (f"Fonte não oficial indica {c.value:g}: {c.source_url}", row["year"], c.key))
            continue
        if abs(c.value - old) > 1e-9:
            if not plausible(old, c.value, row["unit"]):
                log.warning("regra IR %s/%s: valor %s descartado (fora do esperado)", row["year"], c.key, c.value)
                continue
            db.execute("INSERT INTO ir_rule_changes (year, key, old_value, new_value, source_url, evidence) "
                       "VALUES (%s, %s, %s, %s, %s, %s)",
                       (row["year"], c.key, db.json(old), db.json(c.value), c.source_url, c.evidence[:500]))
            changed += 1
        db.execute("UPDATE ir_rules SET value = %s, status = 'confirmado', note = '', source_url = %s, evidence = %s, "
                   "updated_at = CASE WHEN value <> %s THEN now() ELSE updated_at END WHERE year = %s AND key = %s",
                   (db.json(c.value), c.source_url, c.evidence[:500], db.json(c.value), row["year"], c.key))
    db.execute("UPDATE ir_rules SET checked_at = now(), checked_by = %s WHERE (year, key) IN "
               "(SELECT * FROM unnest(%s::int[], %s::text[]))",
               (by, [r["year"] for r in due], [r["key"] for r in due]))
    return changed


def refresh(force: bool = False, days: float = STALE_DAYS) -> int:
    """Confere as regras numéricas vencidas (ou todas, com force) nas fontes oficiais."""
    from analyzer.market import institutions
    from analyzer.planner.rules import parse

    # só o ano em curso: anos fechados não mudam, e a resposta da IA não diz o ano de cada valor
    all_rows = rows(effective_year(datetime.now().year))
    due = [r for r in all_rows if r["auto"] and r["unit"] in ("pct", "brl")] if force else stale(all_rows, days)
    if not due:
        return 0
    if institutions.claude_available():
        text, by = institutions.claude_web(SYSTEM, _prompt(due), max_uses=8), "claude-web"
    else:
        from analyzer.llm.providers import provider_for

        pages = {}
        for url in {r["source_url"] for r in due if official(r["source_url"])}:
            try:
                pages[url] = institutions.page_text(url)[:6000]
            except Exception as exc:
                log.info("regra IR: página %s indisponível: %s", url, exc)
        prompt = _prompt(due) + "".join(f"\n<pagina url=\"{u}\">\n{t}\n</pagina>" for u, t in pages.items())
        text, by = provider_for("plan").write(SYSTEM, prompt), "ia-paginas"
    return apply_checks(due, parse(text), by)
