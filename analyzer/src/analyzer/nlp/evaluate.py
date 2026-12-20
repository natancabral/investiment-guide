"""Compara modelos na leitura de notícias: acurácia de sentimento e F1 de tickers.

Conjunto: analyzer/eval/news_labeled.jsonl (16 exemplos sintéticos de partida).
Para uma avaliação que valha para as suas fontes, acrescente notícias reais rotuladas
à mão no mesmo formato. Resultado: docs/llm-eval.md.
"""

from __future__ import annotations

import json
import time
from datetime import datetime

from analyzer.config import ROOT

DATA = ROOT / "analyzer" / "eval" / "news_labeled.jsonl"
REPORT = ROOT / "docs" / "llm-eval.md"


def _load() -> list[dict]:
    return [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]


def _f1(pred: set[str], gold: set[str]) -> float:
    if not pred and not gold:
        return 1.0
    tp = len(pred & gold)
    if tp == 0:
        return 0.0
    p, r = tp / len(pred), tp / len(gold)
    return 2 * p * r / (p + r)


def _predict(spec: str):
    if spec == "finbert":
        from analyzer.nlp import finbert

        def run(item):
            out = finbert.classify(item["title"])
            return (out[0] if out else "erro"), set()
        return run
    kind, _, model = spec.partition(":")
    if kind == "ollama":
        from analyzer.llm.providers import OllamaProvider

        provider = OllamaProvider(model or None)
    elif kind == "claude":
        from analyzer.llm.providers import ClaudeProvider

        provider = ClaudeProvider(model or None)
    else:
        raise ValueError(f"modelo desconhecido: {spec}")

    def run(item):
        r = provider.analyze_news(item["title"], "avaliação", item["body"])
        return r.sentiment_label, set(r.tickers)
    return run


def run_eval(specs: list[str]) -> str:
    items = _load()
    rows = []
    for spec in specs:
        predict = _predict(spec.strip())
        hits, f1s, errors, t0 = 0, [], 0, time.monotonic()
        for item in items:
            try:
                label, tickers = predict(item)
            except Exception:
                errors += 1
                f1s.append(0.0)
                continue
            hits += label == item["sentiment_label"]
            f1s.append(_f1(tickers, set(item["tickers"])) if spec != "finbert" else float("nan"))
        elapsed = time.monotonic() - t0
        f1 = [x for x in f1s if x == x]
        rows.append((spec, hits / len(items), (sum(f1) / len(f1)) if f1 else None, errors, elapsed / len(items)))
    lines = [
        "# Avaliação de modelos para leitura de notícias",
        "",
        f"Gerado em {datetime.now():%d/%m/%Y %H:%M} com `analyzer eval` sobre {len(items)} exemplos de "
        f"`analyzer/eval/news_labeled.jsonl` (sintéticos; acrescente notícias reais rotuladas).",
        "",
        "| Modelo | Acurácia de sentimento | F1 de tickers | Erros | Segundos por item |",
        "| --- | --- | --- | --- | --- |",
    ]
    for spec, acc, f1, err, sec in rows:
        lines.append(f"| `{spec}` | {acc:.0%} | {'—' if f1 is None else f'{f1:.2f}'} | {err} | {sec:.1f} |")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "\n".join(lines)
