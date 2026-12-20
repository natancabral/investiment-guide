import json
from pathlib import Path

from analyzer.collector.feeds import canonical, extract_article, parse_copom, parse_feed
from analyzer.collector.service import is_blocked_url, mentions_blocked_name, parse_robots
from analyzer.config import sources_config

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_rss_and_limit():
    items = parse_feed(_read("portal.xml"), False, 10)
    assert len(items) == 2
    assert items[0].title == "Copom mantém Selic em 13,75%"
    assert items[0].summary == "Decisão unânime do comitê."
    assert items[0].published_at and not items[0].video
    assert len(parse_feed(_read("portal.xml"), False, 1)) == 1


def test_youtube_media_description():
    [item] = parse_feed(_read("youtube.xml"), True, 10)
    assert item.url == "https://www.youtube.com/watch?v=abcdefghijk"
    assert "reserva de emergência" in item.summary
    assert item.video


def test_article_body_without_noise():
    text = extract_article(_read("article.html"))
    assert "O Tesouro IPCA+ 2045 pagava" in text
    assert "Assine a newsletter" not in text and "Menu principal" not in text


def test_copom():
    body = {"conteudo": [{"nro_reuniao": 283, "dataReferencia": "2026-12-09", "titulo": "283ª reunião - Copom"}]}
    [item] = parse_copom(json.dumps(body))
    assert item.title.startswith("283ª") and item.url.endswith("#283")


def test_canonical_robots_and_blocklist():
    assert canonical("https://site.com/a-b?utm_source=x&id=2#top") == "https://site.com/a-b?id=2"
    assert parse_robots("User-agent: *\nDisallow: /privado # x\nUser-agent: bot\nDisallow: /") == ["/privado"]
    block = sources_config()["blocklist"]
    assert is_blocked_url("https://www.infomoney.com.br/mercados/x", block)
    assert is_blocked_url("https://conteudos.xpi.com.br/acoes/y", block)
    assert not is_blocked_url("https://www.moneytimes.com.br/z", block)
    assert mentions_blocked_name("Primo Rico revela carteira", block)
