"""Jobs do analyzer. Cada um grava uma linha em runs (status, itens, erro)."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from analyzer import db
from analyzer.collector.service import collect_all
from analyzer.crypto import market as crypto
from analyzer.ir import mei_occupations
from analyzer.ir import rules as ir_rules
from analyzer.mail import accounts as mail_accounts
from analyzer.mail import service as mail
from analyzer.market import b3, fixed_income, institutions, macro, tesouro
from analyzer.media import browser_agent
from analyzer.nlp import digest, pipeline
from analyzer.planner import alerts as price_alerts
from analyzer.planner import rules as plan_rules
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
        try:  # papéis da carteira (livro de movimentações) que não estão na watchlist
            from analyzer.portfolio import ledger_service
            run.add(ledger_service.update_quotes())
        except Exception:
            log.warning("cotações da carteira falharam", exc_info=True)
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


def _ran_recently(job: str, hours: float) -> bool:
    last = db.fetch_one("SELECT max(started_at) AS t FROM runs WHERE job = %s AND status = 'ok'", (job,))
    return bool(last and last["t"] and (datetime.now(UTC) - last["t"]).total_seconds() < hours * 3600)


def job_fees(min_days: float = 7) -> None:
    """Taxas de bancos, corretoras e gestoras (páginas oficiais + IA). Semanal."""
    if _ran_recently("fees", min_days * 24):
        return
    with db.track("fees") as run:
        run.add(institutions.update_fees())


def job_fixed_income(min_hours: float = 24) -> None:
    """Ofertas de CDB, LCI e LCA do Open Finance Brasil. Uma vez por dia."""
    if _ran_recently("fixed_income", min_hours):
        return
    with db.track("fixed_income") as run:
        run.add(fixed_income.update_offers())


def job_plan_rules(force: bool = False) -> None:
    """Regras e impostos do Plano de Ação: confere as que passaram de 7 dias (no máximo uma tentativa a cada 12 h)."""
    if force:
        with db.track("plan_rules") as run:
            run.add(plan_rules.refresh(force=True))
        return
    if not plan_rules.stale(plan_rules.rows()):
        return
    last = db.fetch_one("SELECT max(started_at) AS t FROM runs WHERE job = 'plan_rules'")
    if last and last["t"] and (datetime.now(UTC) - last["t"]).total_seconds() < 12 * 3600:
        return
    with db.track("plan_rules") as run:
        run.add(plan_rules.refresh())


def job_ir_rules(force: bool = False) -> None:
    """Regras do IR: confere as vencidas nas fontes oficiais. Semanal; diária de fevereiro a maio (época da
    declaração), no máximo uma tentativa a cada 12 h."""
    days = 1 if 2 <= datetime.now(UTC).month <= 5 else ir_rules.STALE_DAYS
    if not force:
        if not ir_rules.stale(ir_rules.rows(ir_rules.effective_year(datetime.now(UTC).year)), days):
            return
        if _ran_recently("ir_rules", 12):
            return
    with db.track("ir_rules") as run:
        run.add(ir_rules.refresh(force=force, days=days))


def job_mei_occupations() -> None:
    """Lista oficial de ocupações do MEI: atualiza uma vez por mês (ou na primeira vez)."""
    if not mei_occupations.stale():
        return
    with db.track("mei_occupations") as run:
        run.add(mei_occupations.update())


def job_institution_suggestions(min_days: float = 30, manual: bool = False) -> None:
    """Claude com busca na web sugere instituições novas. Mensal; sem Claude, o ciclo só pula."""
    if _ran_recently("institution_suggestions", min_days * 24):
        return
    if not manual and not institutions.claude_available():
        return
    with db.track("institution_suggestions") as run:
        run.add(institutions.update_suggestions())


def job_digest() -> None:
    """Roda 4x ao dia (digest_cron). O e-mail sai só no primeiro resumo do dia, para não lotar a caixa."""
    from analyzer.llm.providers import any_configured

    if not any_configured("digest"):
        log.info("sem IA configurada: o resumo diário fica para quando houver uma")
        return
    with db.track("digest") as run:
        run.add(digest.generate())
    today = db.fetch_one(
        "SELECT count(*) AS n FROM digests "
        "WHERE (created_at AT TIME ZONE 'America/Sao_Paulo')::date = (now() AT TIME ZONE 'America/Sao_Paulo')::date")
    if today and today["n"] <= 1:
        mail.send_digest()


def job_alerts() -> None:
    """Alertas de preço-teto do Plano de Ação (depois do job de mercado, com preços e taxas novos)."""
    if not db.fetch_one("SELECT 1 AS x FROM price_alerts WHERE active LIMIT 1"):
        return
    with db.track("alerts") as run:
        run.add(len(price_alerts.check()))


def job_email() -> None:
    if not mail_accounts.list_accounts():
        return
    with db.track("email") as run:
        run.add(mail.sync())


def cycle() -> None:
    """Um ciclo completo. Falha de um job não impede os outros."""
    for job in (job_market, job_alerts, job_crypto, job_signals, job_email, job_news, job_html_sources, job_fees, job_fixed_income, job_plan_rules, job_ir_rules, job_mei_occupations,
                job_institution_suggestions):
        try:
            job()
        except Exception:
            log.exception("job %s falhou", job.__name__)


def job_dca() -> None:
    """Compras recorrentes vencidas. Só grava em runs quando algum plano rodou (o job passa a cada 5 min)."""
    from analyzer.dca import engine as dca

    if not db.fetch_one("SELECT 1 FROM dca_plans WHERE active AND next_run_at <= now() LIMIT 1"):
        return
    with db.track("dca") as run:
        run.add(dca.tick())


def job_openfinance() -> None:
    """Carteira pelo Open Finance (Pluggy), só leitura. Sem chave ou sem conexão, não faz nada."""
    from analyzer.portfolio import openfinance

    if not openfinance.configured() or not db.fetch_one("SELECT 1 FROM openfinance_items LIMIT 1"):
        return
    with db.track("openfinance") as run:
        run.add(openfinance.sync())


def job_orders_sync() -> None:
    """Estado das ordens já enviadas (só consulta; nenhuma ordem nova sai daqui)."""
    from analyzer.execution import service as orders

    if not db.fetch_one("SELECT 1 FROM orders WHERE status IN ('enviando', 'enviada', 'parcial') LIMIT 1"):
        return
    with db.track("orders_sync") as run:
        run.add(orders.sync())


JOBS = {"dca": job_dca, "openfinance": job_openfinance, "orders_sync": job_orders_sync, "collect": collect_all, "email": job_email, "html_sources": lambda: job_html_sources(0), "market": job_market, "crypto": job_crypto, "signals": job_signals, "news": job_news,
        "digest": job_digest, "alerts": job_alerts, "fees": lambda: job_fees(0), "fixed_income": lambda: job_fixed_income(0),
        "plan_rules": lambda: job_plan_rules(force=True), "ir_rules": lambda: job_ir_rules(force=True), "mei_occupations": job_mei_occupations,
        "institution_suggestions": lambda: job_institution_suggestions(0, manual=True), "cycle": cycle}
