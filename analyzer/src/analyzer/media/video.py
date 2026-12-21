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

from analyzer.config import app_config

log = logging.getLogger(__name__)
DOWNLOAD_TRIES = 3
VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/)([A-Za-z0-9_-]{11})")


def video_id(url: str) -> str | None:
    m = VIDEO_ID_RE.search(url)
    return m.group(1) if m else None


def captions(vid: str) -> tuple[str, str] | None:
    from youtube_transcript_api import YouTubeTranscriptApi

    try:
        fetched = YouTubeTranscriptApi().fetch(vid, languages=["pt", "pt-BR", "en"])
    except Exception as exc:
        log.info("sem legenda para %s: %s", vid, exc)
        return None
    text = " ".join(s.text for s in fetched.snippets)
    return text, fetched.language_code


def whisper(url: str) -> tuple[str, str] | None:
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
        model = WhisperModel(cfg["whisper_model"], device="cpu", compute_type="int8")
        segments, info = model.transcribe(str(files[0]), language="pt", vad_filter=True)
        return " ".join(s.text.strip() for s in segments), info.language


def transcribe(url: str) -> tuple[str, str, str] | None:
    """Devolve (texto, idioma, origem) ou None."""
    vid = video_id(url)
    if not vid:
        return None
    got = captions(vid)
    if got:
        return got[0], got[1], "captions"
    got = whisper(url)
    if got:
        return got[0], got[1], "whisper"
    return None
