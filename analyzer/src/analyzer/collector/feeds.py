"""Leitura de fontes: RSS/Atom, Copom (JSON) e extração do texto de matérias."""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
from bs4 import BeautifulSoup

SELECTORS = ("[itemprop=articleBody]", "article .entry-content", ".entry-content", ".post-content",
             ".article-body", ".content-text", ".materia-conteudo", "article", "main")
NOISE = "script, style, nav, header, footer, aside, form, figure, .ads, .advertisement, .newsletter, .related, .share, .comments"
MIN_CHARS = 400


@dataclass
class FeedItem:
    title: str
    url: str
    summary: str | None
    author: str | None
    published_at: datetime | None
    video: bool = False


def _plain(html: str | None) -> str | None:
    if not html:
        return None
    return " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split()) or None


def parse_feed(xml: str, youtube: bool, limit: int) -> list[FeedItem]:
    feed = feedparser.parse(xml.encode("utf-8"))
    if feed.bozo and not feed.entries:
        raise ValueError(f"feed inválido: {feed.bozo_exception}")
    out: list[FeedItem] = []
    for e in feed.entries:
        if len(out) >= limit:
            break
        url, title = e.get("link") or e.get("id"), e.get("title")
        if not url or not title:
            continue
        when = e.get("published_parsed") or e.get("updated_parsed")
        out.append(FeedItem(title.strip(), url.strip(), _plain(e.get("summary") or e.get("media_description")),
                            e.get("author"), datetime.fromtimestamp(calendar.timegm(when), UTC) if when else None,
                            youtube))
    return out


def parse_copom(text: str) -> list[FeedItem]:
    out = []
    for c in json.loads(text).get("conteudo", []):
        title = " ".join(c["titulo"].split())
        day = date.fromisoformat(c["dataReferencia"][:10])
        url = f"https://www.bcb.gov.br/publicacoes/comunicadoscopom/cronologicos#{c['nro_reuniao']}"
        published = datetime(day.year, day.month, day.day, tzinfo=ZoneInfo("America/Sao_Paulo"))
        out.append(FeedItem(title, url, title, "Banco Central do Brasil", published))
    return out


def _paragraphs(root) -> str:
    texts = (" ".join(p.get_text(" ").split()) for p in root.select("p, h2, h3, li"))
    return "\n\n".join(t for t in texts if len(t) > 30)


def extract_article(html: str) -> str | None:
    doc = BeautifulSoup(html, "html.parser")
    for noise in doc.select(NOISE):
        noise.extract()
    for selector in SELECTORS:
        el = doc.select_one(selector)
        if el is not None and len(text := _paragraphs(el)) >= MIN_CHARS:
            return text
    best = max((_paragraphs(el) for el in doc.select("div, section")), key=len, default="")
    return best if len(best) >= MIN_CHARS else None


def canonical(url: str) -> str:
    """Remove fragmentos e parâmetros de rastreamento (utm_*) para deduplicar."""
    p = urlsplit(url.strip())
    query = "&".join(q for q in p.query.split("&") if q and not re.match(r"utm_", q, re.I))
    return urlunsplit((p.scheme, p.netloc, p.path, query, ""))


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()
