"""Leitura do cenário pela IA, a cada consulta do Plano de Ação.

A IA recebe os números do dia (Selic, Focus, títulos à venda, estresse, simulação, regras) e as notícias
recentes, e propõe quanto mover cada classe em relação à carteira calculada, com o motivo. O cálculo limita
o tamanho de cada ajuste (planner/action_plan.apply_view), refaz tudo e mantém a queda máxima informada.
A IA não cria taxas nem preços: ela só desloca percentuais dentro de limites.
"""

from __future__ import annotations

import json
import logging

log = logging.getLogger(__name__)

SYSTEM = """Você é um analista que revisa uma carteira modelo de um simulador educacional brasileiro.
Recebe no bloco <dados> a carteira calculada (percentuais por classe), os números do dia e no bloco <noticias>
as notícias recentes. Decida se o cenário de HOJE justifica mover alguma classe para cima ou para baixo.

Regras:
- Use só os números e notícias recebidos. Não invente taxas, previsões, preços ou fatos.
- Cada ajuste é uma fração entre -0.10 e 0.10 (0.03 = +3 pontos percentuais). Use só as classes que já estão
  na carteira. A soma dos ajustes deve ser zero (o que sai de uma classe vai para outra).
- Prefira ajustes pequenos. Se o cenário não pede mudança, devolva ajustes vazios.
- Respeite o perfil e o prazo da pessoa: prazo curto ou perfil conservador pedem menos risco, não mais.
- No resumo, fale direto com a pessoa, na segunda pessoa ("você", "seu limite", "sua carteira"). Nunca escreva
  "a pessoa", "o investidor" nem "nós"/"propomos": escreva, por exemplo, "não há motivo para mudar a divisão hoje".
- Datas no formato brasileiro (18/12/2026) e números com vírgula decimal (7,10%).
- Cada motivo cita o dado que o sustenta (por exemplo "IPCA+ 2035 a 7,42%" ou o título de uma notícia).

Responda SÓ com JSON neste formato:
{"ajustes": {"ipca": 0.03, "acoes": -0.03}, "motivos": [{"classe": "ipca", "motivo": "...", "dado": "..."}],
 "resumo": "dois ou três parágrafos curtos em português simples sobre o cenário do Brasil hoje e o porquê dos
 ajustes, terminando com o lembrete de que é um simulador educacional e não uma recomendação"}"""


def _first_json(text: str) -> dict:
    decoder = json.JSONDecoder()
    pos = 0
    while (start := text.find("{", pos)) >= 0:
        try:
            obj, _ = decoder.raw_decode(text, start)
        except ValueError:
            pos = start + 1
            continue
        if isinstance(obj, dict) and ("ajustes" in obj or "resumo" in obj):
            return obj
        pos = start + 1
    raise ValueError("a IA não devolveu o JSON pedido")


def parse(text: str, classes: set[str]) -> dict:
    """Ajustes válidos (só classes da carteira, números), motivos e resumo."""
    obj = _first_json(text)
    adjust = {}
    for cls, value in (obj.get("ajustes") or {}).items():
        try:
            v = float(value)
        except (TypeError, ValueError):
            continue
        if cls in classes and abs(v) > 1e-6:
            adjust[cls] = v
    reasons = [{"classe": str(r.get("classe", "")), "motivo": str(r.get("motivo", ""))[:400],
                "dado": str(r.get("dado", ""))[:200]}
               for r in obj.get("motivos") or [] if isinstance(r, dict) and r.get("motivo")]
    return {"adjust": adjust, "reasons": reasons, "summary": str(obj.get("resumo") or "").strip()}


MERGE_SYSTEM = """Você junta as análises de várias IAs sobre a mesma carteira modelo de um simulador educacional
brasileiro. Recebe no bloco <analises> o resumo e os ajustes de cada IA e no bloco <ajuste_final> os ajustes que o
cálculo aplicou (a média das IAs). Escreva dois ou três parágrafos curtos em português simples, falando direto
com a pessoa ("você"): onde as IAs concordam, onde discordam e por que o ajuste final ficou assim. Use só o que está
nas análises; não invente números, taxas nem notícias. Datas no formato brasileiro e vírgula decimal. Termine
lembrando que é um simulador educacional e não uma recomendação. Responda só com o texto, sem JSON."""


def _prompt(context: dict, news: list[dict]) -> str:
    news_text = "\n".join(f"- {n['title']}: {n['summary'][:300]}" for n in news)
    return (f"<dados>\n{json.dumps(context, ensure_ascii=False, default=str)}\n</dados>\n"
            f"<noticias>\n{news_text}\n</noticias>")


def _one(provider, prompt: str, classes: set[str]) -> dict:
    text = provider.write(SYSTEM, prompt)
    try:
        view = parse(text, classes)
    except ValueError:  # modelos pequenos às vezes erram o JSON: uma nova tentativa
        view = parse(provider.write(SYSTEM, prompt), classes)
    return {**view, "provider": provider.name, "model": provider.model}


def combine(views: list[dict]) -> dict[str, float]:
    """Média dos ajustes das IAs que responderam (quem não mexeu numa classe conta como zero).

    A soma de cada IA é zero, então a média também é; os limites vêm depois, em action_plan.apply_view.
    """
    ok = [v for v in views if "error" not in v]
    if not ok:
        return {}
    classes = {c for v in ok for c in v["adjust"]}
    avg = {c: sum(v["adjust"].get(c, 0.0) for v in ok) / len(ok) for c in classes}
    return {c: round(d, 4) for c, d in avg.items() if abs(d) >= 0.0005}


def agreement(views: list[dict]) -> dict[str, dict[str, int]]:
    """Por classe: quantas IAs subiram, baixaram ou não mexeram."""
    ok = [v for v in views if "error" not in v]
    classes = {c for v in ok for c in v["adjust"]}
    return {c: {"up": sum(v["adjust"].get(c, 0) > 0 for v in ok), "down": sum(v["adjust"].get(c, 0) < 0 for v in ok),
                "same": sum(v["adjust"].get(c, 0) == 0 for v in ok)} for c in classes}


def ask(context: dict, news: list[dict], classes: set[str], providers: list[str] | None = None) -> dict:
    """Uma IA (fila da tarefa "plan") ou várias escolhidas, que analisam em paralelo e são juntadas pela média."""
    from analyzer.llm.providers import build_provider, provider_for

    prompt = _prompt(context, news)
    if not providers:
        view = _one(provider_for("plan"), prompt, classes)
        return {**view, "news": len(news), "views": [view]}

    from concurrent.futures import ThreadPoolExecutor

    def run(name: str) -> dict:
        try:
            return _one(build_provider(name), prompt, classes)
        except Exception as exc:
            log.warning("IA %s falhou na análise do plano: %s", name, exc)
            return {"provider": name, "error": str(exc)[:300]}

    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        views = list(pool.map(run, providers))
    ok = [v for v in views if "error" not in v]
    if not ok:
        raise RuntimeError("nenhuma IA respondeu — " + " | ".join(f"{v['provider']}: {v['error']}" for v in views))
    adjust = combine(views)
    reasons = [{**r, "ia": v["provider"]} for v in ok for r in v["reasons"]]
    summary = ok[0]["summary"]
    if len(ok) > 1:
        summary = _merge_summary(ok, adjust) or "\n\n".join(f"{v['provider']}: {v['summary']}" for v in ok)
    return {"adjust": adjust, "reasons": reasons, "summary": summary,
            "provider": " + ".join(v["provider"] for v in ok), "model": " · ".join(v["model"] for v in ok if v["model"]),
            "news": len(news), "views": views, "agreement": agreement(views),
            "method": "média dos ajustes" if len(ok) > 1 else None}


def _merge_summary(views: list[dict], adjust: dict[str, float]) -> str | None:
    """A primeira IA que respondeu junta os textos; se falhar, o chamador concatena os resumos."""
    from analyzer.llm.providers import build_provider

    analyses = [{"ia": f"{v['provider']} ({v['model']})", "ajustes": v["adjust"], "resumo": v["summary"]} for v in views]
    prompt = (f"<analises>\n{json.dumps(analyses, ensure_ascii=False)}\n</analises>\n"
              f"<ajuste_final>\n{json.dumps(adjust)}\n</ajuste_final>")
    try:
        return build_provider(views[0]["provider"]).write(MERGE_SYSTEM, prompt).strip() or None
    except Exception as exc:
        log.warning("junção das análises falhou: %s", exc)
        return None
