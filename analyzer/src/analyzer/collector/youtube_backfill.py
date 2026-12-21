"""Vídeos dos últimos meses de cada canal (o feed RSS do YouTube só traz os 15 mais recentes).

Lista a aba "Vídeos" do canal com o yt-dlp, sem baixar nada (shorts e lives ficam de fora), e devolve
os vídeos publicados nos últimos `video.backfill_days` dias. A data vem do texto "há 3 semanas" do
YouTube, então é aproximada (por dia). Cada canal é revisto no máximo a cada `backfill_every_hours`.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

from analyzer import db
from analyzer.collector.feeds import FeedItem
from analyzer.config import app_config, setting

log = logging.getLogger(__name__)
STATE_KEY = "youtube_backfill"
CHANNEL_ID_RE = re.compile(r"channel_id=(UC[A-Za-z0-9_-]{22})")
MIN_SECONDS = 90   # trechos curtos quase nunca têm análise
MAX_LISTED = 200   # teto de itens lidos da aba por canal


def options() -> tuple[int, int]:
    cfg = app_config().get("video", {})
    return int(cfg.get("backfill_days", 90)), int(cfg.get("backfill_every_hours", 12))


def channel_id(source: dict) -> str | None:
    m = CHANNEL_ID_RE.search(source.get("feed_url") or "")
    return m.group(1) if m else None


def due(slug: str, now: datetime | None = None) -> bool:
    last = (setting(STATE_KEY, {}) or {}).get(slug)
    if not last:
        return True
    return (now or datetime.now(UTC)) - datetime.fromisoformat(last) >= timedelta(hours=options()[1])


def mark_done(slug: str) -> None:
    state = setting(STATE_KEY, {}) or {}
    state[slug] = datetime.now(UTC).isoformat()
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (STATE_KEY, db.json(state)))


def recent_items(entries: list[dict], since: datetime, author: str | None) -> list[FeedItem]:
    """Entradas do yt-dlp (extract_flat) → FeedItem dos vídeos publicados desde `since`."""
    out = []
    for e in entries:
        ts, vid = e.get("timestamp"), e.get("id")
        if not vid or not e.get("title") or ts is None:
            continue
        when = datetime.fromtimestamp(ts, UTC)
        if when < since:
            break  # a aba vem do mais novo para o mais antigo
        if (e.get("duration") or MIN_SECONDS) < MIN_SECONDS:
            continue
        out.append(FeedItem(e["title"].strip(), f"https://www.youtube.com/watch?v={vid}",
                            e.get("description") or None, author, when, video=True))
    return out


def channel_videos(cid: str, author: str | None) -> list[FeedItem]:
    try:
        import yt_dlp
    except ImportError:  # extras "ai" não instalados: fica só com o RSS
        return []
    days = options()[0]
    opts = {"extract_flat": "in_playlist", "quiet": True, "no_warnings": True, "playlistend": MAX_LISTED,
            "extractor_args": {"youtubetab": {"approximate_date": [""]}}}
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(f"https://www.youtube.com/channel/{cid}/videos", download=False)
        except yt_dlp.utils.DownloadError as exc:
            if "does not have a videos tab" in str(exc):  # canal só de shorts/lives: o RSS já cobre
                return []
            raise
    return recent_items(list(info.get("entries") or []), datetime.now(UTC) - timedelta(days=days), author)
