"""Coletor de notícias: uma passada por todas as fontes habilitadas.

Cliente HTTP educado: pausa mínima por domínio, respeita robots.txt (User-agent: *)
e recua em 429/5xx. A lista de bloqueio do YAML vale para qualquer URL.
"""

from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlsplit

import httpx
import yaml

from analyzer import db
from analyzer.collector import youtube_backfill, youtube_list
from analyzer.collector.feeds import FeedItem, canonical, extract_article, parse_copom, parse_feed, url_hash
from analyzer.config import CONFIG_DIR
from analyzer.nlp.pipeline import sync_sources

log = logging.getLogger(__name__)
UA = "investiment-guide-collector/0.1 (personal research)"
DOMAIN_DELAY_S = 1.5
MAX_ITEMS = 15
_running = threading.Lock()


class Fetcher:
    def __init__(self) -> None:
        self.client = httpx.Client(headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5"},
                                   follow_redirects=True, timeout=30)
        self.last_hit: dict[str, float] = {}
        self.robots: dict[str, list[str]] = {}

    def get(self, url: str, ignore_robots: bool = False) -> str:
        if not ignore_robots and not self.allowed(url):
            raise RuntimeError(f"bloqueado por robots.txt: {url}")
        host = urlsplit(url).netloc
        status = 0
        for attempt in range(3):
            wait = self.last_hit.get(host, 0) + DOMAIN_DELAY_S - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last_hit[host] = time.monotonic()
            r = self.client.get(url)
            status = r.status_code
            if status == 429 or status >= 500:
                time.sleep(2 ** attempt * 2)
                continue
            if status >= 400:
                break
            return r.text
        raise RuntimeError(f"HTTP {status} em {url}")

    def allowed(self, url: str) -> bool:
        p = urlsplit(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self.robots:
            try:
                r = self.client.get(origin + "/robots.txt")
                self.robots[origin] = parse_robots(r.text) if r.status_code == 200 else []
            except httpx.HTTPError:
                self.robots[origin] = []
        return not any(rule and (p.path or "/").startswith(rule) for rule in self.robots[origin])


def parse_robots(body: str) -> list[str]:
    """Regras Disallow do grupo "User-agent: *"."""
    rules, in_star = [], False
    for raw in body.splitlines():
        key, sep, value = raw.split("#")[0].strip().partition(":")
        if not sep:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            in_star = value == "*"
        elif in_star and key == "disallow":
            rules.append(value)
    return rules


def is_blocked_url(url: str, block: dict) -> bool:
    host = (urlsplit(url.strip()).hostname or "").lower()
    return not host or any(host == d or host.endswith("." + d) for d in block.get("domains", []))


def mentions_blocked_name(text: str | None, block: dict) -> bool:
    return bool(text) and any(n.lower() in text.lower() for n in block.get("names", []))


def _store(slug: str, item: FeedItem, url: str, content: str | None) -> bool:
    return db.fetch_one(
        "INSERT INTO articles (source_slug, url, url_hash, kind, title, summary, content, author, published_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (url_hash) DO NOTHING RETURNING id",
        (slug, url, url_hash(url), "video" if item.video else "article", item.title, item.summary, content,
         item.author, item.published_at)) is not None


def _collect_source(http: Fetcher, source: dict, block: dict) -> int:
    body = http.get(source["feed_url"], bool(source.get("feed_ignores_robots")))
    items = parse_copom(body) if source["kind"] == "official" else parse_feed(body, source["kind"] == "youtube", MAX_ITEMS)
    return _store_items(http, source, items, block)


def _backfill_channel(http: Fetcher, source: dict, block: dict) -> int:
    """Vídeos dos últimos meses que o RSS não alcança (no máximo a cada backfill_every_hours)."""
    cid = youtube_backfill.channel_id(source)
    if source["kind"] != "youtube" or not cid or not youtube_backfill.due(source["slug"]):
        return 0
    try:
        items = youtube_backfill.channel_videos(cid, source.get("name"))
    except Exception as exc:  # 403/rede: tenta de novo na próxima coleta
        log.warning("histórico do canal %s falhou: %s", source["slug"], exc)
        return 0
    inserted = _store_items(http, source, items, block)
    youtube_backfill.mark_done(source["slug"])
    if inserted:
        log.info("canal %s: %d vídeo(s) dos últimos meses na fila", source["slug"], inserted)
    return inserted


def _store_items(http: Fetcher, source: dict, items: list[FeedItem], block: dict) -> int:
    inserted = 0
    for item in items:
        if is_blocked_url(item.url, block) or mentions_blocked_name(item.title, block) \
                or mentions_blocked_name(item.author, block):
            continue
        url = canonical(item.url)
        if db.fetch_one("SELECT 1 AS x FROM articles WHERE url_hash = %s", (url_hash(url),)):
            continue
        content = None
        if source["kind"] == "rss":
            try:
                content = extract_article(http.get(item.url))
            except (RuntimeError, httpx.HTTPError) as exc:
                log.debug("sem corpo para %s: %s", item.url, exc)
        inserted += _store(source["slug"], item, url, content)
    return inserted


def _store_manual_videos() -> int:
    """Vídeos avulsos da tela Configurações: entram na fila uma vez (o url_hash evita repetir)."""
    inserted = 0
    for v in youtube_list.manual_videos():
        url = canonical(f"https://www.youtube.com/watch?v={v['id']}")
        item = FeedItem(v.get("title") or url, url, None, v.get("author"), None, video=True)
        inserted += _store(youtube_list.MANUAL_SLUG, item, url, None)
    return inserted


def collect_all() -> int:
    """Devolve quantos itens novos gravou, ou -1 se já havia uma coleta rodando."""
    if not _running.acquire(blocking=False):
        return -1
    try:
        with open(CONFIG_DIR / "sources.yaml", encoding="utf-8") as f:  # relê a cada coleta
            cfg = yaml.safe_load(f)
        sync_sources()
        http, errors = Fetcher(), 0
        with db.track("collect") as run, http.client:
            run.add(_store_manual_videos())
            for s in [*cfg["sources"], *youtube_list.user_sources()]:
                if not s.get("enabled", True) or not s.get("feed_url") or s["kind"] == "html":
                    continue
                try:
                    run.add(_collect_source(http, s, cfg.get("blocklist", {})))
                except Exception as exc:  # uma fonte fora do ar não derruba as outras
                    errors += 1
                    log.warning("fonte %s falhou: %s", s["slug"], exc)
                run.add(_backfill_channel(http, s, cfg.get("blocklist", {})))
            total = run.items
        if errors:
            db.execute("UPDATE runs SET message = %s WHERE id = %s", (f"{errors} fonte(s) com erro", run.id))
        return total
    finally:
        _running.release()
