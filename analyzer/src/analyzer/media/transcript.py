"""Formatos de leitura da transcrição: Markdown (com o minuto de cada parágrafo) e legenda .srt.

Um trecho (segment) é {"start": segundos, "dur": segundos, "text": str}. Transcrições antigas não têm
trechos, só o texto corrido: aí o Markdown sai em parágrafos sem tempo e não há .srt.
"""

from __future__ import annotations

import re
from datetime import datetime

PARAGRAPH_S = 60  # um parágrafo por minuto de vídeo, mais ou menos
PLAIN_PARAGRAPH_CHARS = 900
ORIGINS = {"captions": "legenda do YouTube", "whisper": "transcrição local (Whisper)"}


def clock(seconds: float) -> str:
    s = int(seconds)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def paragraphs(segments: list[dict] | None, text: str) -> list[dict]:
    """[{"start": segundos | None, "text": str}] para ler na tela ou montar o Markdown."""
    if segments:
        out: list[dict] = []
        for seg in segments:
            piece = " ".join(str(seg.get("text") or "").split())
            if not piece:
                continue
            if not out or seg["start"] - out[-1]["start"] >= PARAGRAPH_S:
                out.append({"start": float(seg["start"]), "text": piece})
            else:
                out[-1]["text"] += " " + piece
        return out
    # Texto corrido: corta em frases até ~PLAIN_PARAGRAPH_CHARS.
    out, cur = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        cur = f"{cur} {sentence}".strip()
        if len(cur) >= PLAIN_PARAGRAPH_CHARS:
            out.append({"start": None, "text": cur})
            cur = ""
    if cur:
        out.append({"start": None, "text": cur})
    return out


def _watch_at(url: str, start: float) -> str:
    return f"{url}{'&' if '?' in url else '?'}t={int(start)}s"


def to_markdown(*, title: str, url: str, source: str | None, published_at: datetime | None, origin: str,
                language: str | None, segments: list[dict] | None, text: str) -> str:
    meta = [f"**Canal:** {source}" if source else None,
            f"**Publicado:** {published_at:%d/%m/%Y}" if published_at else None,
            f"**Fonte do texto:** {ORIGINS.get(origin, origin)}" + (f" ({language})" if language else ""),
            f"**Vídeo:** <{url}>"]
    lines = [f"# {title}", "", "  \n".join(m for m in meta if m), "", "## Transcrição", ""]
    for p in paragraphs(segments, text):
        if p["start"] is not None:
            lines.append(f"[{clock(p['start'])}]({_watch_at(url, p['start'])}) {p['text']}")
        else:
            lines.append(p["text"])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def to_srt(segments: list[dict]) -> str:
    blocks = []
    for i, seg in enumerate((s for s in segments if str(s.get("text") or "").strip()), 1):
        start = float(seg["start"])
        end = start + max(float(seg.get("dur") or 0), 0.5)
        blocks.append(f"{i}\n{_srt_time(start)} --> {_srt_time(end)}\n{' '.join(str(seg['text']).split())}\n")
    return "\n".join(blocks)
