"""Leitura de páginas sem RSS (kind: html em sources.yaml), como o site da AUVP.

1. Caminho rápido: baixa o HTML e extrai links de artigos do mesmo domínio.
2. Se a página depende de JavaScript e o caminho rápido não acha nada, usa o
   browser-use (navegador headless guiado por LLM) para listar os posts recentes.

Só páginas públicas: sem login, sem burlar paywall ou CAPTCHA.
"""

from __future__ import annotations

import asyncio
import glob
import hashlib
import logging
import os
import re
import sys
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel

from analyzer import db
from analyzer.config import app_config, env, llm_model, llm_priority, secret, sources_config
from analyzer.market.http import get

log = logging.getLogger(__name__)
AGENT_TIMEOUT_S = 150
HREF_RE = re.compile(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")


class Post(BaseModel):
    title: str
    url: str


class PostList(BaseModel):
    posts: list[Post]


def _blocked(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in sources_config()["blocklist"]["domains"])


def quick_links(page_url: str, limit: int = 20) -> list[Post]:
    html = get(page_url).text
    base = urlparse(page_url).netloc
    seen, out = set(), []
    for href, inner in HREF_RE.findall(html):
        url = urljoin(page_url, href)
        p = urlparse(url)
        title = " ".join(TAG_RE.sub(" ", inner).split())
        # heurística de artigo: mesmo domínio, caminho com hífen e título com pelo menos 5 palavras
        if p.netloc != base or "-" not in p.path or len(title.split()) < 5 or url in seen:
            continue
        seen.add(url)
        out.append(Post(title=title[:300], url=url))
        if len(out) >= limit:
            break
    return out


def _browser_llm():
    # o agente de navegador só fala com Claude ou Ollama: usa o que vier primeiro na ordem de notícias
    first = next((p for p in llm_priority()["news"] if p in ("claude", "ollama")), "ollama")
    if first == "claude" and secret("ANTHROPIC_API_KEY"):
        from browser_use.llm.anthropic.chat import ChatAnthropic

        return ChatAnthropic(model=llm_model("claude"), api_key=secret("ANTHROPIC_API_KEY"))
    from browser_use.llm.ollama.chat import ChatOllama

    cfg = app_config()["llm"]["ollama"]
    return ChatOllama(model=llm_model("ollama"), host=env("OLLAMA_BASE_URL") or cfg["base_url"])


def _downloaded_chromium() -> str | None:
    """Chromium que o app baixa com o Playwright quando não há Chrome no sistema. O browser-use não conhece
    o formato novo das pastas do Playwright, então o caminho vai explícito; sem ele, o browser-use procura sozinho."""
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if sys.platform == "darwin":
        base = base or os.path.expanduser("~/Library/Caches/ms-playwright")
        pattern = "chromium-*/chrome-mac*/*.app/Contents/MacOS/*"
    elif sys.platform == "win32":
        base = base or os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
        pattern = "chromium-*/chrome-win*/chrome.exe"
    else:
        base = base or os.path.expanduser("~/.cache/ms-playwright")
        pattern = "chromium-*/chrome-linux*/chrome"
    found = sorted(glob.glob(os.path.join(base, pattern)))
    return found[-1] if found else None


async def _agent_links(page_url: str, limit: int) -> list[Post]:
    from browser_use import Agent
    from browser_use.browser.profile import BrowserProfile

    task = (f"Abra {page_url}. Liste até {limit} artigos, posts ou vídeos mais recentes publicados no site, "
            "com título e URL absoluta. Não faça login, não preencha formulários e não clique em anúncios.")
    agent = Agent(task=task, llm=_browser_llm(), browser_profile=BrowserProfile(headless=True, executable_path=_downloaded_chromium()),
                  output_model_schema=PostList, use_vision=False, use_judge=False)
    history = await agent.run(max_steps=12)
    result = history.final_result()
    return PostList.model_validate_json(result).posts[:limit] if result else []


def list_posts(page_url: str, limit: int = 20) -> list[Post]:
    posts = quick_links(page_url, limit)
    if posts:
        return posts
    try:
        # limite duro: um modelo pequeno pode entrar em loop navegando
        return asyncio.run(asyncio.wait_for(_agent_links(page_url, limit), timeout=AGENT_TIMEOUT_S))
    except TimeoutError:
        log.warning("browser agent estourou %ss em %s", AGENT_TIMEOUT_S, page_url)
    except ImportError:
        log.info("browser-use não instalado (uv sync --extra browser); pulando %s", page_url)
    except Exception as exc:
        log.warning("browser agent falhou em %s: %s", page_url, exc)
    return []


def collect_html_sources() -> int:
    """Grava em articles os posts de fontes kind=html. O enriquecimento vem depois."""
    n = 0
    for s in sources_config()["sources"]:
        if s.get("kind") != "html" or not s.get("enabled", True):
            continue
        for post in list_posts(s["url"]):
            if _blocked(post.url):
                continue
            h = hashlib.sha256(post.url.encode()).hexdigest()
            row = db.fetch_one(
                "INSERT INTO articles (source_slug, url, url_hash, kind, title) VALUES (%s, %s, %s, 'article', %s) "
                "ON CONFLICT (url_hash) DO NOTHING RETURNING id", (s["slug"], post.url, h, post.title))
            n += 1 if row else 0
    return n
