"""Sentimento rápido de manchetes com FinBERT-PT-BR (Hugging Face), rodando local.

Opcional: se transformers/torch não estiverem instalados, devolve None.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from analyzer.config import app_config

log = logging.getLogger(__name__)
LABELS = {"POSITIVE": "positivo", "NEGATIVE": "negativo", "NEUTRAL": "neutro"}


@lru_cache
def _pipeline():
    try:
        from transformers import pipeline
    except ImportError:
        return None
    model = app_config()["llm"].get("finbert_model", "lucas-leme/FinBERT-PT-BR")
    try:
        return pipeline("text-classification", model=model, truncation=True, max_length=256)
    except Exception as exc:
        log.warning("FinBERT indisponível: %s", exc)
        return None


def classify(text: str) -> tuple[str, float] | None:
    pipe = _pipeline()
    if pipe is None or not text.strip():
        return None
    out = pipe(text[:1000])[0]
    return LABELS.get(out["label"].upper(), out["label"].lower()), float(out["score"])
