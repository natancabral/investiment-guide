"""Regras, impostos e custos do Plano de Ação, guardados na tabela plan_rules.

Os valores abaixo são o ponto de partida (dezembro de 2026). Toda semana, as regras conferidas há mais de
7 dias são buscadas de novo: com Claude, na web (fontes oficiais primeiro); sem Claude, a IA local lê as
notícias e RSS já coletados e as páginas de origem. Um valor só muda se o trecho citado trouxer o número novo;
cada mudança fica em plan_rule_changes.
"""

from __future__ import annotations

import json
import logging
import time
from contextvars import ContextVar
from dataclasses import dataclass

from pydantic import BaseModel

log = logging.getLogger(__name__)
STALE_DAYS = 7
# a notícia também precisa falar de imposto ou custo, senão "cripto" ou "renda fixa" trazem de tudo
TAX_WORDS = r"imposto|tribut|al[ií]quota|\mIOF\M|isen[cç]|\mIR\M|taxa de administra|cust[oó]dia|reten[cç]"


@dataclass(frozen=True)
class Rule:
    key: str
    value: float
    unit: str        # pct | brl
    category: str    # imposto | custo | hipotese
    label: str
    terms: str = ""  # palavras para achar notícias sobre a regra (regex, sem acento obrigatório)
    source_url: str | None = None
    auto: bool = True


RULES = [
    Rule("ir_rf_180", 0.225, "pct", "imposto", "IR renda fixa: até 180 dias", r"tabela regressiva|renda fixa"),
    Rule("ir_rf_360", 0.20, "pct", "imposto", "IR renda fixa: 181 a 360 dias", r"tabela regressiva|renda fixa"),
    Rule("ir_rf_720", 0.175, "pct", "imposto", "IR renda fixa: 361 a 720 dias", r"tabela regressiva|renda fixa"),
    Rule("ir_rf_long", 0.15, "pct", "imposto", "IR renda fixa: acima de 720 dias", r"tabela regressiva|renda fixa"),
    Rule("ir_acoes", 0.15, "pct", "imposto", "IR sobre ganho em ações e ETFs (operação comum)",
         r"imposto.{0,40}a[cç][oõ]es|ganho de capital|ETF"),
    Rule("isencao_acoes_mes", 20_000, "brl", "imposto", "Vendas de ações por mês sem IR (não vale para ETF)",
         r"isen[cç][aã]o.{0,40}20 mil|R\$ ?20 mil"),
    Rule("ir_fii_cota", 0.20, "pct", "imposto", "IR sobre a valorização da cota de FII", r"fundos? imobili|FII"),
    Rule("ir_cripto", 0.15, "pct", "imposto", "IR sobre ganho em cripto", r"cripto|bitcoin"),
    Rule("isencao_cripto_mes", 35_000, "brl", "imposto", "Vendas de cripto por mês sem IR",
         r"cripto.{0,60}35 mil|R\$ ?35 mil"),
    Rule("ir_exterior", 0.15, "pct", "imposto", "IR sobre ganho no exterior (Lei 14.754/2023)",
         r"offshore|aplica[cç][oõ]es? (financeiras )?no exterior|14\.754",
         "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14754.htm"),
    Rule("irrf_dividendos", 0.10, "pct", "imposto", "IR retido em dividendos acima do limite mensal (Lei 15.270/2025)",
         r"dividendos|15\.270", "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm"),
    Rule("limite_dividendos_mes", 50_000, "brl", "imposto", "Dividendos por empresa por mês sem retenção",
         r"dividendos.{0,60}50 mil|15\.270",
         "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm"),
    Rule("ir_cri_novos", 0.05, "pct", "imposto", "IR de FIIs sobre CRIs emitidos desde 2027 (Lei 15.588/2026)",
         r"\bCRIs?\b|15\.588", "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/l15588.htm"),
    Rule("iof_remessa", 0.011, "pct", "imposto", "IOF na remessa para investir no exterior", r"\bIOF\b"),
    Rule("custodia_tesouro", 0.002, "pct", "custo", "Custódia da B3 no Tesouro Direto, ao ano",
         r"Tesouro Direto.{0,60}(taxa|cust[oó]dia)|cust[oó]dia.{0,40}B3"),
    Rule("spread_cambio", 0.005, "pct", "custo", "Spread de câmbio estimado na remessa", r"spread.{0,30}c[aâ]mbio"),
    Rule("taxa_bova11", 0.001, "pct", "custo", "Taxa de administração do BOVA11, ao ano", r"BOVA11"),
    Rule("taxa_xfix11", 0.003, "pct", "custo", "Taxa de administração do XFIX11 (ETF de FIIs), ao ano", r"XFIX11",
         "https://web.xpi.com.br/etfs/wp-content/uploads/sites/10/2020/12/Regulamento-XFIX11.pdf"),
    Rule("ir_etf_fii", 0.20, "pct", "imposto", "IR sobre o ganho em ETF de FIIs (XFIX11), na venda",
         r"ETF.{0,40}(FII|fundos imobili[aá]rios|IFIX)",
         "https://investnews.com.br/investimentos/imposto-sobre-etf-bdr-exterior/"),
    Rule("taxa_ivvb11", 0.0023, "pct", "custo", "Taxa de administração do IVVB11, ao ano", r"IVVB11"),
    Rule("taxa_wrld11", 0.0036, "pct", "custo", "Taxa de administração do WRLD11, ao ano", r"WRLD11"),
    Rule("taxa_vt", 0.0006, "pct", "custo", "Taxa (expense ratio) do VT, ao ano", r"\bVT\b|Vanguard Total World"),
    Rule("taxa_bnd", 0.0003, "pct", "custo", "Taxa (expense ratio) do BND, ao ano", r"\bBND\b"),
    Rule("taxa_previdencia", 0.008, "pct", "hipotese", "Taxa de administração de um PGBL de renda fixa barato",
         auto=False),
    Rule("inflacao_longo_prazo", 0.04, "pct", "hipotese", "Inflação de longo prazo depois do Focus", auto=False),
    Rule("juro_real_neutro", 0.055, "pct", "hipotese", "Juro real do IPCA+ considerado normal", auto=False),
]
DEFAULTS = {r.key: r.value for r in RULES}
BY_KEY = {r.key: r for r in RULES}
_current: ContextVar[dict[str, float]] = ContextVar("plan_rules", default=DEFAULTS)
_cache: dict = {"at": 0.0, "values": None}


def value(key: str) -> float:
    """Valor em vigor (o do banco durante um cálculo do plano; o padrão fora dele, como nos testes)."""
    return _current.get().get(key, DEFAULTS[key])


def use(values: dict[str, float]):
    """Ativa os valores para o cálculo atual. Devolve o token para `reset`."""
    return _current.set({**DEFAULTS, **values})


def reset(token) -> None:
    _current.reset(token)


# --- banco -------------------------------------------------------------------------------------------

def seed() -> None:
    from analyzer import db

    db.execute_many(
        "INSERT INTO plan_rules (key, value, unit, category, label, auto, source_url) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (key) DO UPDATE SET label = EXCLUDED.label, "
        "unit = EXCLUDED.unit, category = EXCLUDED.category, auto = EXCLUDED.auto",
        [(r.key, r.value, r.unit, r.category, r.label, r.auto, r.source_url) for r in RULES])


def rows() -> list[dict]:
    from analyzer import db

    seed()
    out = db.fetch_all("SELECT * FROM plan_rules ORDER BY category, key")
    order = {r.key: n for n, r in enumerate(RULES)}
    return sorted(({**r, "value": float(r["value"]), "updated_at": r["updated_at"].isoformat(),
                    "checked_at": r["checked_at"].isoformat()} for r in out),
                  key=lambda r: order.get(r["key"], 999))


def current() -> dict[str, float]:
    """Valores do banco (cache de 10 minutos); os padrões se o banco não responder."""
    if _cache["values"] is None or time.monotonic() - _cache["at"] > 600:
        try:
            _cache.update(at=time.monotonic(), values={r["key"]: r["value"] for r in rows()})
        except Exception as exc:
            log.warning("regras do plano indisponíveis, usando padrões: %s", exc)
            return DEFAULTS
    return _cache["values"]


def changes(limit: int = 30) -> list[dict]:
    from analyzer import db

    out = db.fetch_all("SELECT * FROM plan_rule_changes ORDER BY changed_at DESC LIMIT %s", (limit,))
    return [{**r, "old_value": float(r["old_value"]), "new_value": float(r["new_value"]),
             "changed_at": r["changed_at"].isoformat()} for r in out]


# --- atualização semanal -----------------------------------------------------------------------------

class RuleCheck(BaseModel):
    key: str
    value: float
    source_url: str | None = None
    evidence: str = ""


SYSTEM = """Você confere regras de impostos e custos de investimento para pessoa física no Brasil.
Para cada regra recebida, diga o valor EM VIGOR HOJE (não propostas, medidas provisórias que caducaram ou
projetos ainda não aprovados). Prefira fontes oficiais (planalto.gov.br, gov.br/receitafederal, b3.com.br,
tesourodireto.com.br, site do gestor do ETF). Responda SÓ com JSON:
{"rules": [{"key": "...", "value": 0.15, "source_url": "https://...", "evidence": "trecho curto e literal da fonte com o número"}]}
Valores "pct" são frações (15% = 0.15); "brl" em reais (R$ 20 mil = 20000).
Se não encontrar confirmação para uma regra, deixe-a de fora. Nunca invente um número."""


def stale(all_rows: list[dict], days: float = STALE_DAYS) -> list[dict]:
    limit = time.time() - days * 86400
    from datetime import datetime

    return [r for r in all_rows if r["auto"] and datetime.fromisoformat(r["checked_at"]).timestamp() < limit]


def _forms(v: float, unit: str) -> list[str]:
    """Jeitos de escrever o número num texto em português."""
    if unit == "pct":
        p = round(v * 100, 4)
        s = f"{p:g}"
        return [s, s.replace(".", ",")]
    n = int(round(v))
    out = [str(n), f"{n:,}".replace(",", "."), f"{n:,}"]
    if n % 1000 == 0:
        out += [f"{n // 1000} mil", f"{n // 1000}mil"]
    return out


def grounded(check: RuleCheck, unit: str, text: str | None = None) -> bool:
    """O número precisa aparecer no trecho citado (e, se houver, no texto que a IA leu)."""
    forms = _forms(check.value, unit)
    hay = [check.evidence] + ([text] if text is not None else [])
    return all(any(f in h for f in forms) for h in hay)


def plausible(old: float, new: float, unit: str) -> bool:
    if unit == "pct":
        return 0 <= new <= 0.6 and abs(new - old) <= 0.15
    return 0 <= new <= old * 10


def news_about(due: list[dict], days: int = 60, limit: int = 30) -> list[dict]:
    """Notícias e RSS já coletados que falam das regras em dia vencido."""
    from analyzer import db

    pattern = "|".join(f"(?:{BY_KEY[r['key']].terms})" for r in due if BY_KEY.get(r["key"]) and BY_KEY[r["key"]].terms)
    if not pattern:
        return []
    return db.fetch_all(
        "SELECT a.title, a.url, coalesce(an.summary, '') AS summary, coalesce(a.published_at, a.collected_at) AS at "
        "FROM articles a LEFT JOIN article_analyses an ON an.article_id = a.id "
        "WHERE coalesce(a.published_at, a.collected_at) > now() - make_interval(days => %s) "
        "AND (a.title ~* %s OR coalesce(an.summary, '') ~* %s) "
        "AND (a.title || ' ' || coalesce(an.summary, '')) ~* %s ORDER BY at DESC LIMIT %s",
        (days, pattern, pattern, TAX_WORDS, limit))


def _prompt(due: list[dict], news: list[dict], pages: dict[str, str]) -> str:
    lines = ["Regras a conferir (key | unidade | descrição | valor que temos):"]
    lines += [f"- {r['key']} | {r['unit']} | {r['label']} | {r['value']:g}" for r in due]
    if news:
        lines.append("\nNotícias recentes (RSS e sites acompanhados):")
        lines += [f"- [{n['at']:%Y-%m-%d}] {n['title']} — {n['summary'][:400]} ({n['url']})" for n in news]
    for url, text in pages.items():
        lines.append(f"\n<pagina url=\"{url}\">\n{text}\n</pagina>")
    return "\n".join(lines)


def parse(text: str) -> list[RuleCheck]:
    """Aceita {"rules": [...]} ou objetos soltos, como modelos pequenos às vezes escrevem."""
    decoder, out, pos = json.JSONDecoder(), [], 0
    while (start := text.find("{", pos)) >= 0:
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            pos = start + 1
            continue
        pos = end
        items = obj.get("rules", []) if isinstance(obj, dict) and "rules" in obj else [obj]
        for item in items:
            try:
                out.append(RuleCheck.model_validate(item))
            except ValueError:
                continue
    return out


def refresh(force: bool = False) -> int:
    """Confere as regras vencidas (ou todas, com force). Devolve quantas mudaram."""
    from analyzer import db
    from analyzer.market import institutions

    all_rows = rows()
    due = [r for r in all_rows if r["auto"]] if force else stale(all_rows)
    if not due:
        return 0
    news = news_about(due)
    if institutions.claude_available():
        text, by, source_text = institutions.claude_web(SYSTEM, _prompt(due, news, {}), max_uses=8), "claude-web", None
    else:
        from analyzer.llm.providers import provider_for

        pages = {}
        for url in {r["source_url"] for r in due if r["source_url"]}:
            try:
                pages[url] = institutions.page_text(url)[:6000]
            except Exception as exc:
                log.info("regra: página %s indisponível: %s", url, exc)
        prompt = _prompt(due, news, pages)
        text, by, source_text = provider_for("plan").write(SYSTEM, prompt), "ia-noticias", prompt
    checks = parse(text)
    current_rows = {r["key"]: r for r in due}
    changed = 0
    for c in checks:
        row = current_rows.get(c.key)
        if not row or not grounded(c, row["unit"], source_text):
            continue
        if abs(c.value - row["value"]) > 1e-9:
            if not plausible(row["value"], c.value, row["unit"]):
                log.warning("regra %s: valor %s descartado (fora do esperado)", c.key, c.value)
                continue
            db.execute("INSERT INTO plan_rule_changes (key, old_value, new_value, source_url, evidence) "
                       "VALUES (%s, %s, %s, %s, %s)", (c.key, row["value"], c.value, c.source_url, c.evidence[:500]))
            db.execute("UPDATE plan_rules SET value = %s, updated_at = now() WHERE key = %s", (c.value, c.key))
            changed += 1
        db.execute("UPDATE plan_rules SET source_url = coalesce(%s, source_url), evidence = %s WHERE key = %s",
                   (c.source_url, c.evidence[:500], c.key))
    # todas as vencidas foram procuradas: só voltam a ser buscadas daqui a uma semana
    db.execute("UPDATE plan_rules SET checked_at = now(), checked_by = %s WHERE key = ANY(%s)",
               (by, [r["key"] for r in due]))
    _cache["values"] = None
    return changed

