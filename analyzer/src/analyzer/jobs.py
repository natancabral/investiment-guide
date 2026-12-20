"""Jobs do analyzer. Cada um grava uma linha em runs (status, itens, erro)."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from analyzer import db
from analyzer.collector.service import collect_all
from analyzer.crypto import market as crypto
from analyzer.mail import accounts as mail_accounts
from analyzer.mail import service as mail
from analyzer.market import b3, macro, tesouro
from analyzer.media import browser_agent
from analyzer.nlp import digest, pipeline
from analyzer.signals import service as signals

log = logging.getLogger(__name__)


def _last_date(sql: str) -> date | None:
    row = db.fetch_one(sql)
    return row["d"] if row and row["d"] else None


def job_market() -> None:
    with db.track("market") as run:
        run.add(macro.update_macro())
        last_td = _last_date("SELECT max(date) AS d FROM treasury_rates")
        if not last_td or last_td < date.today() - timedelta(days=1):
            run.add(tesouro.update_tesouro())
        has_history = db.fetch_one("SELECT count(*) AS n FROM quotes WHERE source = 'yfinance'")["n"] > 1000
        run.add(b3.update_quotes("1mo" if has_history else "5y"))
        try:
            run.add(b3.validate_with_b3())
        except Exception:  # B3 fora do ar não derruba o resto do job
            log.warning("validação com o COTAHIST falhou", exc_info=True)
        last_f = _last_date("SELECT max(as_of) AS d FROM fundamentals")
        if last_f != date.today():
            run.add(b3.update_fundamentals())


def job_crypto() -> None:
    with db.track("crypto") as run:
        run.add(crypto.update_crypto())


def job_signals() -> None:
    with db.track("signals") as run:
        run.add(signals.update_signals())


def job_news() -> None:
    with db.track("news_enrich") as run:
        pipeline.sync_sources()
        run.add(pipeline.enrich_pending())


def job_html_sources(min_hours: float = 6) -> None:
    """Sites sem RSS (AUVP). Lento e dependente do LLM: roda no máximo a cada `min_hours`."""
    last = db.fetch_one("SELECT max(started_at) AS t FROM runs WHERE job = 'html_sources' AND status = 'ok'")
    if last and last["t"] and (datetime.now(UTC) - last["t"]).total_seconds() < min_hours * 3600:
        return
    with db.track("html_sources") as run:
        pipeline.sync_sources()
        run.add(browser_agent.collect_html_sources())


def job_digest() -> None:
    with db.track("digest") as run:
        run.add(digest.generate())
    mail.send_digest()


def job_email() -> None:
    if not mail_accounts.list_accounts():
        return
    with db.track("email") as run:
        run.add(mail.sync())


def cycle() -> None:
    """Um ciclo completo. Falha de um job não impede os outros."""
    for job in (job_market, job_crypto, job_signals, job_email, job_news, job_html_sources):
        try:
            job()
        except Exception:
            log.exception("job %s falhou", job.__name__)


JOBS = {"collect": collect_all, "email": job_email, "html_sources": lambda: job_html_sources(0), "market": job_market, "crypto": job_crypto, "signals": job_signals, "news": job_news,
        "digest": job_digest, "cycle": cycle}
