"""Canais e vídeos do YouTube indicados na tela Configurações (uma linha por item).

Cada linha é resolvida ao salvar e o resultado fica em settings:
- canal (@handle, /channel/UC…, /c/…, /user/… ou o id UC…): vira uma fonte com o feed RSS do canal;
- vídeo (watch?v=, youtu.be, /shorts/, /live/): entra na fila uma vez, na fonte "Vídeos indicados".
A transcrição e a análise seguem o mesmo caminho dos canais do sources.yaml.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from analyzer import db
from analyzer.config import setting, sources_config
from analyzer.media.video import video_id

log = logging.getLogger(__name__)
LIST_KEY = "youtube_list"
RESOLVED_KEY = "youtube_resolved"
MANUAL_SLUG = "youtube-indicados"
MAX_LINES = 200
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
CHANNEL_URL_RE = re.compile(r"youtube\.com/(@[\w.\-%]+|channel/UC[A-Za-z0-9_-]{22}|c/[\w.\-%]+|user/[\w.\-%]+)")
PAGE_ID_RE = re.compile(r'"(?:externalId|channelId)":"(UC[A-Za-z0-9_-]{22})"')
PAGE_TITLE_RE = re.compile(r'<meta property="og:title" content="([^"]+)"')
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR,pt;q=0.9"}


def feed_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def parse_lines(text: str) -> list[str]:
    """Linhas não vazias, sem comentários (#) e sem repetição, na ordem digitada."""
    seen: dict[str, None] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            seen.setdefault(line, None)
    return list(seen)[:MAX_LINES]


def classify(line: str) -> tuple[str, str] | None:
    """('video', id) | ('channel', id UC…) | ('handle', caminho a resolver) | None."""
    if line.startswith("@"):
        return "handle", line
    if CHANNEL_ID_RE.match(line):
        return "channel", line
    if "youtu" not in line:
        return None
    if (vid := video_id(line)) and "/channel/" not in line:
        return "video", vid
    m = CHANNEL_URL_RE.search(line)
    if not m:
        return None
    path = m.group(1)
    return ("channel", path.removeprefix("channel/")) if path.startswith("channel/") else ("handle", path)


def _channel_page(client: httpx.Client, path: str) -> tuple[str, str | None]:
    r = client.get(f"https://www.youtube.com/{path}")
    if r.status_code == 404:
        raise ValueError("canal não encontrado")
    r.raise_for_status()
    m = PAGE_ID_RE.search(r.text)
    if not m:
        raise ValueError("canal não encontrado")
    t = PAGE_TITLE_RE.search(r.text)
    return m.group(1), t.group(1) if t else None


def _channel_title(client: httpx.Client, channel_id: str) -> str | None:
    r = client.get(feed_url(channel_id))
    r.raise_for_status()
    m = re.search(r"<title>([^<]+)</title>", r.text)
    return m.group(1) if m else None


def _video_info(client: httpx.Client, vid: str) -> dict:
    r = client.get("https://www.youtube.com/oembed",
                   params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"})
    if r.status_code in (400, 401, 403, 404):
        raise ValueError("vídeo privado, removido ou inexistente")
    r.raise_for_status()
    j = r.json()
    return {"title": j.get("title"), "author": j.get("author_name")}


def resolve(text: str, previous: dict[str, dict] | None = None) -> dict[str, dict]:
    """Resolve cada linha (reaproveita o que já foi resolvido) e devolve {linha: resultado}."""
    previous = previous or {}
    yaml_ids = {s["feed_url"].rsplit("=", 1)[-1] for s in sources_config()["sources"]
                if s["kind"] == "youtube" and s.get("feed_url")}
    out: dict[str, dict] = {}
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=20) as client:
        for line in parse_lines(text):
            if line in previous and previous[line].get("ok"):
                out[line] = previous[line]
                continue
            kind = classify(line)
            try:
                if kind is None:
                    raise ValueError("não parece um canal ou vídeo do YouTube")
                if kind[0] == "video":
                    out[line] = {"ok": True, "kind": "video", "id": kind[1], **_video_info(client, kind[1])}
                    continue
                if kind[0] == "handle":
                    cid, name = _channel_page(client, kind[1])
                else:
                    cid, name = kind[1], None
                name = name or _channel_title(client, cid) or cid
                out[line] = {"ok": True, "kind": "channel", "id": cid, "name": name,
                             "duplicate": cid in yaml_ids}
            except Exception as exc:
                msg = str(exc) if isinstance(exc, ValueError) else f"não consegui abrir ({type(exc).__name__})"
                out[line] = {"ok": False, "error": msg}
    return out


def save(text: str) -> dict[str, dict]:
    resolved = resolve(text, setting(RESOLVED_KEY, {}) or {})
    for key, value in ((LIST_KEY, text), (RESOLVED_KEY, resolved)):
        db.execute("INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, now()) "
                   "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (key, db.json(value)))
    return resolved


def _resolved() -> dict[str, dict]:
    return setting(RESOLVED_KEY, {}) or {}


def user_sources() -> list[dict[str, Any]]:
    """Fontes no formato do sources.yaml: um item por canal novo e uma fonte para os vídeos avulsos."""
    out = [{"slug": f"yt-{r['id'].lower()}", "name": r["name"], "kind": "youtube",
            "url": f"https://www.youtube.com/channel/{r['id']}", "feed_url": feed_url(r["id"]),
            "feed_ignores_robots": True, "category": "investidor", "preferred": True}
           for r in _resolved().values() if r.get("ok") and r["kind"] == "channel" and not r.get("duplicate")]
    out.append({"slug": MANUAL_SLUG, "name": "Vídeos indicados", "kind": "youtube",
                "url": "https://www.youtube.com/", "category": "investidor", "preferred": True})
    return out


def manual_videos() -> list[dict]:
    return [r for r in _resolved().values() if r.get("ok") and r["kind"] == "video"]
