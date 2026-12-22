"""Sentimento rápido de manchetes com FinBERT-PT-BR (Hugging Face), rodando local.

Opcional: se transformers/torch não estiverem instalados, devolve None.
"""

from __future__ import annotations

import logging

from analyzer import resources
from analyzer.config import app_config

log = logging.getLogger(__name__)
LABELS = {"POSITIVE": "positivo", "NEGATIVE": "negativo", "NEUTRAL": "neutro"}


_pipe = None
_failed = False  # falha de verdade (sem modelo, sem rede): não tenta de novo neste processo


def _pipeline():
    global _pipe, _failed
    if _pipe is not None or _failed:
        return _pipe
    try:
        from transformers import pipeline
    except ImportError:
        _failed = True
        return None
    if not resources.room_for(resources.FINBERT_MB):  # pouca memória agora: pula e tenta na próxima manchete
        log.warning("FinBERT não carregado: pouca memória livre")
        return None
    model = app_config()["llm"].get("finbert_model", "lucas-leme/FinBERT-PT-BR")
    try:
        _pipe = pipeline("text-classification", model=model, truncation=True, max_length=256)
    except Exception as exc:
        log.warning("FinBERT indisponível: %s", exc)
        _failed = True
    return _pipe


def classify(text: str) -> tuple[str, float] | None:
    pipe = _pipeline()
    if pipe is None or not text.strip():
        return None
    out = pipe(text[:1000])[0]
    return LABELS.get(out["label"].upper(), out["label"].lower()), float(out["score"])
