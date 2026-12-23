"""Enriquece artigos/vídeos novos: transcrição → FinBERT → LLM (resumo, sentimento, tickers, tese)."""

from __future__ import annotations

import logging

from analyzer import db
from analyzer.config import sources_config
from analyzer.llm.providers import any_configured, provider_for
from analyzer.market.http import get
from analyzer.media import transcript, video
from analyzer.nlp import finbert

log = logging.getLogger(__name__)
LONG_VIDEO_CHARS = 40_000
MAX_ATTEMPTS = 3  # falhas passageiras (403 do YouTube, IA fora do ar) voltam para a fila até este limite


def sync_sources() -> None:
    """Garante que as fontes do YAML e da tela Configurações existem na tabela (usado pela coleta e pela leitura)."""
    from analyzer.collector.youtube_list import user_sources

    extra = user_sources()
    rows = [(s["slug"], s["name"], s["kind"], s["url"], s.get("feed_url"), s["category"],
             bool(s.get("preferred", False)), bool(s.get("enabled", True)))
            for s in [*sources_config()["sources"], *extra]]
    db.execute_many(
        "INSERT INTO sources (slug, name, kind, url, feed_url, category, preferred, enabled) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, "
        "kind = EXCLUDED.kind, url = EXCLUDED.url, feed_url = EXCLUDED.feed_url, category = EXCLUDED.category, "
        "preferred = EXCLUDED.preferred, enabled = EXCLUDED.enabled, updated_at = now()", rows)
    # Canal tirado da lista: para de ser coletado; os vídeos já analisados continuam.
    db.execute("UPDATE sources SET enabled = false, updated_at = now() WHERE slug LIKE 'yt-%%' AND enabled "
               "AND NOT slug = ANY(%s)", ([s["slug"] for s in extra],))


def _body(article: dict) -> str | None:
    if article["kind"] == "video":
        existing = db.fetch_one("SELECT text FROM video_transcripts WHERE article_id = %s", (article["id"],))
        if existing:
            return existing["text"]
        got = video.transcribe(article["url"])
        if not got:
            return article.get("summary") or None
        segments, lang, origin = got
        text = video.text_of(segments)
        md = transcript.to_markdown(title=article["title"], url=article["url"], source=article.get("source"),
                                    published_at=article.get("published_at"), origin=origin, language=lang,
                                    segments=segments, text=text)
        db.execute("INSERT INTO video_transcripts (article_id, language, origin, text, segments, markdown) "
                   "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (article_id) DO NOTHING",
                   (article["id"], lang, origin, text, db.json(segments), md))
        return text
    if article.get("content"):
        return article["content"]
    try:  # o coletor normalmente já extraiu; aqui é só o reserva
        import trafilatura

        return trafilatura.extract(get(article["url"]).text) or article.get("summary")
    except Exception:
        return article.get("summary")


def enrich_pending(limit: int = 40) -> int:
    if not any_configured("news"):
        log.info("sem IA configurada: notícias ficam na fila até haver uma")
        return 0
    articles = db.fetch_all("""
        SELECT a.id, a.kind, a.title, a.summary, a.content, a.url, a.published_at, s.name AS source, s.preferred
        FROM articles a JOIN sources s ON s.slug = a.source_slug
        WHERE a.status = 'new' OR (a.status = 'failed' AND a.attempts < %s)
        ORDER BY s.preferred DESC, a.attempts, a.published_at DESC NULLS LAST LIMIT %s""", (MAX_ATTEMPTS, limit))
    done = 0
    for a in articles:
        try:
            body = _body(a)
            if not body:
                db.execute("UPDATE articles SET status = 'skipped' WHERE id = %s", (a["id"],))
                continue
            task = "video_long" if a["kind"] == "video" and len(body) > LONG_VIDEO_CHARS else "news"
            provider = provider_for(task)
            result = provider.analyze_news(a["title"], a["source"], body)
            fb = finbert.classify(a["title"])
            db.execute("""
                INSERT INTO article_analyses (article_id, provider, model, sentiment, sentiment_label, finbert_label,
                    finbert_score, summary, tickers, thesis, horizon)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (article_id) DO UPDATE SET provider = EXCLUDED.provider, model = EXCLUDED.model,
                    sentiment = EXCLUDED.sentiment, sentiment_label = EXCLUDED.sentiment_label,
                    finbert_label = EXCLUDED.finbert_label, finbert_score = EXCLUDED.finbert_score,
                    summary = EXCLUDED.summary, tickers = EXCLUDED.tickers, thesis = EXCLUDED.thesis,
                    horizon = EXCLUDED.horizon, analyzed_at = now()""",
                       (a["id"], provider.name, provider.model, result.sentiment, result.sentiment_label,
                        fb[0] if fb else None, fb[1] if fb else None, result.summary, result.tickers,
                        result.thesis, result.horizon))
            db.execute("UPDATE articles SET status = 'enriched' WHERE id = %s", (a["id"],))
            done += 1
        except Exception as exc:
            log.warning("falha ao enriquecer artigo %s: %s", a["id"], exc)
            db.execute("UPDATE articles SET status = 'failed', attempts = attempts + 1 WHERE id = %s", (a["id"],))
    return done
