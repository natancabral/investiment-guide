"""Transcrição de vídeos do YouTube.

1. Legenda (manual ou automática) via youtube-transcript-api: rápido e sem custo.
2. Sem legenda: yt-dlp baixa só o áudio e faster-whisper transcreve localmente.
"""

from __future__ import annotations

import logging
import re
import tempfile
import time
from pathlib import Path

from analyzer import resources
from analyzer.config import app_config

log = logging.getLogger(__name__)
DOWNLOAD_TRIES = 3
VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/)([A-Za-z0-9_-]{11})")


def video_id(url: str) -> str | None:
    m = VIDEO_ID_RE.search(url)
    return m.group(1) if m else None


Segment = dict  # {"start": segundos, "dur": segundos, "text": str}


def captions(vid: str) -> tuple[list[Segment], str] | None:
    from youtube_transcript_api import YouTubeTranscriptApi

    try:
        fetched = YouTubeTranscriptApi().fetch(vid, languages=["pt", "pt-BR", "en"])
    except Exception as exc:
        log.info("sem legenda para %s: %s", vid, exc)
        return None
    segs = [{"start": round(s.start, 2), "dur": round(s.duration, 2), "text": s.text} for s in fetched.snippets]
    return segs, fetched.language_code


def whisper(url: str) -> tuple[list[Segment], str] | None:
    try:
        import yt_dlp
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    cfg = app_config()["video"]
    with tempfile.TemporaryDirectory() as tmp:
        opts = {"format": "bestaudio/best", "outtmpl": str(Path(tmp) / "audio.%(ext)s"), "quiet": True,
                "match_filter": yt_dlp.utils.match_filter_func(f"duration < {cfg['max_minutes'] * 60}")}
        for attempt in range(DOWNLOAD_TRIES):  # o YouTube devolve 403 de forma intermitente
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
                break
            except yt_dlp.utils.DownloadError:
                if attempt == DOWNLOAD_TRIES - 1:
                    raise
                time.sleep(3 * (attempt + 1))
        files = list(Path(tmp).glob("audio.*"))
        if not files:
            return None
        with resources.heavy("a transcrição local (Whisper)"):
            name = resources.pick_whisper(cfg["whisper_model"])  # menor se faltar memória
            model = WhisperModel(name, device="cpu", compute_type="int8")
            segments, info = model.transcribe(str(files[0]), language="pt", vad_filter=True)
            segs = [{"start": round(s.start, 2), "dur": round(s.end - s.start, 2), "text": s.text.strip()}
                    for s in segments]
            del model
        return segs, info.language


def text_of(segments: list[Segment]) -> str:
    return " ".join(" ".join(str(s["text"]).split()) for s in segments if str(s["text"]).strip())


def transcribe(url: str) -> tuple[list[Segment], str, str] | None:
    """Devolve (trechos com tempo, idioma, origem) ou None."""
    vid = video_id(url)
    if not vid:
        return None
    got = captions(vid)
    if got and got[0]:
        return got[0], got[1], "captions"
    got = whisper(url)
    if got and got[0]:
        return got[0], got[1], "whisper"
    return None
