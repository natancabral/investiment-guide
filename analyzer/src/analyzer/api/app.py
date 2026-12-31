"""API HTTP consumida pelo dashboard React. Roda o agendador junto (lifespan)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import unicodedata
from contextlib import asynccontextmanager
from datetime import date
from datetime import date as Day
from pathlib import Path
from time import monotonic
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from analyzer import DISCLAIMER, backup, db, trace
from analyzer.collector import youtube_list
from analyzer.config import (
    PROVIDERS,
    SECRET_KEYS,
    analysis_interval_minutes,
    app_config,
    collect_interval_minutes,
    env,
    llm_model,
    llm_priority,
    llm_provider_name,
    save_secrets,
    secret,
    setting,
    sources_config,
    stored_secrets,
)
from analyzer.crypto.market import fear_greed_latest
from analyzer.dca.api import router as dca_router
from analyzer.execution.api import router as execution_router
from analyzer.ir import plan_link as ir_plan_link
from analyzer.ir import rules as ir_rules
from analyzer.ir import store as ir_store
from analyzer.ir.api import router as ir_router
from analyzer.jobs import JOBS
from analyzer.mail import accounts as mail_accounts
from analyzer.mail import service as mail
from analyzer.market import cotahist, fii_screener, institutions, long_history, macro, tesouro
from analyzer.market import fixed_income as fi_offers
from analyzer.media import transcript
from analyzer.planner import action_plan, ai_view, evaluate, ir_bolsa, projection, rebalance, tax
from analyzer.planner import alerts as price_alerts
from analyzer.planner import fixed_income as fi_compare
from analyzer.planner import history as plan_history
from analyzer.planner import rules as plan_rules
from analyzer.planner.retirement_mc import DEFAULT_ALLOCATION
from analyzer.portfolio import importer, ledger_service, purchases
from analyzer.portfolio import ledger as ledger_rules
from analyzer.portfolio.openfinance_api import router as openfinance_router
from analyzer.signals import chart_view
from analyzer.signals.service import latest_signals

log = logging.getLogger(__name__)
STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if app.state.with_scheduler:
        from analyzer.scheduler import Scheduler

        STATE["scheduler"] = Scheduler()
        STATE["scheduler"].start(run_now=app.state.run_now)
    yield
    if "scheduler" in STATE:
        STATE["scheduler"].shutdown()


def create_app(with_scheduler: bool = True, run_now: bool = True) -> FastAPI:
    app = FastAPI(title="Investiment Guide API", lifespan=lifespan)
    app.state.with_scheduler = with_scheduler
    app.state.run_now = run_now
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:36254", "http://127.0.0.1:36254"],
                       allow_methods=["*"], allow_headers=["*"])
    # sem login: só aceita pedidos endereçados à própria máquina (barra DNS rebinding)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    trace.install(setting("trace"))
    app.middleware("http")(_trace_request)
    app.include_router(router)
    app.include_router(ir_router)
    app.include_router(dca_router)
    app.include_router(execution_router)
    app.include_router(openfinance_router)
    if dashboard := os.getenv("DASHBOARD_DIR"):
        _serve_dashboard(app, Path(dashboard).resolve())
    return app


def _serve_dashboard(app: FastAPI, root: Path) -> None:
    """No app instalado não há Vite: a própria API entrega o dashboard compilado."""

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        file = (root / path).resolve()
        if file.is_relative_to(root / "assets") and file.is_file():
            # nome com hash: o conteúdo nunca muda, pode ficar no cache para sempre
            return FileResponse(file, headers={"Cache-Control": "public, max-age=31536000, immutable"})
        page = file if file.is_relative_to(root) and file.is_file() else root / "index.html"
        # index.html aponta para os assets da versão atual: sem isso a janela do app guardava a página da versão
        # anterior e, depois de atualizar, seguia mostrando as telas antigas
        return FileResponse(page, headers={"Cache-Control": "no-cache"})


# o próprio /api/trace e o SSE (conexão longa) ficariam só fazendo barulho
_UNTRACED = ("/api/trace", "/api/events")
_SECRET_BODIES = ("/api/secrets", "/api/exchange-accounts")


async def _trace_request(request: Request, call_next):
    path = request.url.path
    if not trace.enabled() or not path.startswith("/api") or path.startswith(_UNTRACED):
        return await call_next(request)
    started = monotonic()
    body = await request.body()
    detail: dict = {"request_headers": trace.redact_headers(request.headers)}
    # rotas que recebem chaves (IA, corretora): o corpo nunca entra no trace
    detail["request_body"] = ("<oculto: chaves>" if path.startswith(_SECRET_BODIES) and body
                              else trace.body_text(body, request.headers.get("content-type")))
    full = trace.redact_url(str(request.url.path) + (f"?{request.url.query}" if request.url.query else ""))
    try:
        response = await call_next(request)
    except Exception as exc:
        trace.record("entrada", f"{request.method} {path} ✗ {type(exc).__name__}", level="error",
                     method=request.method, path=full, status=500, ms=round((monotonic() - started) * 1000),
                     detail={**detail, "error": trace.redact_text(f"{type(exc).__name__}: {exc}")})
        raise
    ms = round((monotonic() - started) * 1000)
    content_type = response.headers.get("content-type", "")
    if trace.STATE["bodies"] and "json" in content_type:
        chunks = [chunk async for chunk in response.body_iterator]  # type: ignore[attr-defined]
        raw = b"".join(c if isinstance(c, bytes) else c.encode() for c in chunks)
        detail["response_body"] = trace.body_text(raw, content_type)
        response = Response(raw, status_code=response.status_code, headers=dict(response.headers),
                            media_type=response.media_type)
    status = response.status_code
    trace.record("entrada", f"{request.method} {path} → {status}",
                 level="error" if status >= 500 else "warn" if status >= 400 else "info",
                 method=request.method, path=full, status=status, ms=ms, detail=detail)
    return response


from fastapi import APIRouter  # noqa: E402 (router após create_app, por legibilidade)

router = APIRouter(prefix="/api")


def _f(v):
    return float(v) if v is not None else None


@router.get("/health")
def health() -> dict:
    db.fetch_one("SELECT 1")
    return {"ok": True, "disclaimer": DISCLAIMER}


_copom_cache: dict = {"at": 0.0, "data": []}


def _copom() -> list[dict]:
    if monotonic() - _copom_cache["at"] > 3600:
        try:
            _copom_cache.update(at=monotonic(), data=macro.copom_statements(3))
        except Exception as exc:
            log.info("comunicados do Copom indisponíveis: %s", exc)
    return _copom_cache["data"]


_focus_cache: dict = {"at": 0.0, "data": []}


def _focus() -> list[dict]:
    if monotonic() - _focus_cache["at"] > 3600 or not _focus_cache["data"]:
        try:
            _focus_cache.update(at=monotonic(), data=macro.focus())
        except Exception as exc:
            log.info("Focus indisponível: %s", exc)
    return _focus_cache["data"]


def _last_two(symbol: str) -> dict | None:
    rows = db.fetch_all("SELECT ts, close FROM quotes WHERE symbol = %s ORDER BY ts DESC LIMIT 2", (symbol,))
    if not rows:
        return None
    last = float(rows[0]["close"])
    prev = float(rows[1]["close"]) if len(rows) > 1 else last
    return {"symbol": symbol, "date": rows[0]["ts"].date().isoformat(), "close": last,
            "change": last / prev - 1 if prev else 0}


@router.get("/overview")
def overview() -> dict:
    bonds = [b for b in tesouro.latest()
             if b["bond"] in ("Tesouro Selic 2031", "Tesouro IPCA+ 2035", "Tesouro IPCA+ 2045", "Tesouro IPCA+ 2050",
                              "Tesouro Prefixado 2031", "Tesouro Renda+ Aposentadoria Extra 2065")]
    last_run = db.fetch_one("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1")
    return {
        "macro": macro.latest(),
        "bonds": bonds,
        "markets": [m for m in (_last_two(s) for s in ("IBOV", "USDBRL", "SP500", "BTCUSDT", "ETHUSDT")) if m],
        "fear_greed": fear_greed_latest(),
        "copom": _copom(),
        "focus": _focus(),
        "last_run": _run_dict(last_run) if last_run else None,
        "disclaimer": DISCLAIMER,
    }


@router.get("/macro/{code}")
def macro_series(code: str, days: int = 730) -> list[dict]:
    rows = db.fetch_all("SELECT date, value FROM macro_series WHERE code = %s AND date > current_date - %s "
                        "ORDER BY date", (code, days))
    return [{"date": r["date"].isoformat(), "value": float(r["value"])} for r in rows]


@router.get("/tesouro")
def tesouro_latest() -> list[dict]:
    return tesouro.latest()


def _fi_path() -> tuple[list[tuple[float, float]], float]:
    """Caminho de (inflação, Selic) do Plano de Ação e a diferença CDI − Selic de hoje."""
    latest = macro.latest()
    focus = {(f["indicador"], f["ano"]): f["mediana"] / 100 for f in _focus()}
    market = {"focus_ipca": {y: v for (n, y), v in focus.items() if n == "IPCA"},
              "focus_selic": {y: v for (n, y), v in focus.items() if n == "Selic"},
              "history": long_history.summary(),
              "selic_now": (latest.get("selic_meta") or {}).get("value", 0) / 100 or None}
    cdi_now = (latest.get("cdi_anual") or {}).get("value", 0) / 100 or None
    spread = (cdi_now - market["selic_now"]) if cdi_now and market["selic_now"] else -0.001
    return action_plan.macro_path(market, 30), spread


@router.get("/fixed-income/options")
def fixed_income_options(amount: float = Query(..., gt=0), cls: str = "selic",
                         horizon_years: int = Query(10, ge=1, le=30), daily: bool = False,
                         per_group: int = Query(6, ge=1, le=200), unusual: bool = False) -> dict:
    """Para o modal do Plano de Ação: o que dá para comprar com esse valor, por tipo, e o lucro líquido no prazo."""
    cache = _fi_rows()
    path = cache["path"]
    rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in cache["rows"]]
    bonds = fi_compare.tesouro_rows(tesouro.latest(), path, plan_rules.value("custodia_tesouro"))
    out = fi_compare.options(rows, bonds, amount, cls, horizon_years * 365, per_group=per_group, daily=daily,
                             include_unusual=unusual)
    sources = fi_offers.sources()
    return {**out, "collected_at": max((s["collected_at"] for s in sources), default=None), "sources": len(sources), "cls": cls, "horizon_years": horizon_years, "letters_exempt": date.today() < tax.CUTOFF_2027,
            "disclaimer": DISCLAIMER}


_fi_path_cache: dict = {"at": 0.0, "data": None}
_fi_rows_cache: dict = {"key": None, "rows": [], "distributors": [], "issuers": []}


def _fi_path_cached() -> tuple[list[tuple[float, float]], float]:
    """O caminho de juros muda no máximo uma vez por dia; recalcular a cada página pesava sem mudar nada."""
    if monotonic() - _fi_path_cache["at"] > 600 or _fi_path_cache["data"] is None:
        _fi_path_cache.update(at=monotonic(), data=_fi_path())
    return _fi_path_cache["data"]


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def _fi_rows() -> dict:
    """Ofertas com o rendimento já calculado, refeitas só quando a coleta ou o caminho de juros mudam."""
    path, spread = _fi_path_cached()
    sig = db.fetch_one("SELECT count(*) AS n, max(collected_at) AS at FROM fixed_income_offers") or {}
    key = (sig.get("n"), sig.get("at"), tuple(map(tuple, path)), spread)
    if _fi_rows_cache["key"] != key:
        rows = fi_compare.offer_rows(fi_offers.offers(), path, spread)
        for r in rows:
            r["_text"] = _plain(f"{r['product']} {r['issuer']} {r['distributor']}")
            r["_issuer"] = _plain(r["issuer"])
        _fi_rows_cache.update(
            key=key, rows=rows,
            distributors=sorted({r["distributor"] for r in rows}, key=fi_offers.name_key),
            issuers=sorted({r["issuer"] for r in rows}, key=fi_offers.name_key))
    return {**_fi_rows_cache, "path": path, "spread": spread}


@router.get("/fixed-income")
def fixed_income_offers(product: str = "", indexer: str = "", daily: bool = False, max_minimum: float | None = None,
                        term: str = "", distributor: str = "", issuer: str = "", q: str = "", exclude: str = "",
                        sort: str = "real", unusual: bool = False, limit: int = Query(100, ge=1, le=500),
                        offset: int = Query(0, ge=0)) -> dict:
    """Ofertas de CDB/RDB/LCI/LCA do Open Finance e títulos do Tesouro, com o rendimento líquido até o vencimento.

    `q` busca em título, emissor e onde comprar (sem acento, todas as palavras); `exclude` some com emissores.
    O que não muda entre páginas (Tesouro, fontes, listas dos filtros) só vem com `offset=0`.
    """
    cache = _fi_rows()
    all_rows, path, spread = cache["rows"], cache["path"], cache["spread"]
    words = _plain(q).split()
    iq = _plain(issuer.strip())
    # "Excluir emissor": termos separados por vírgula; some a oferta cujo emissor tem uma palavra começando por um
    # deles ("pan" tira o Banco Pan, mas não a "Companhia Hipotecária").
    terms = [re.escape(t) for t in (_plain(x).strip() for x in exclude.split(",")) if t]
    skip = re.compile(r"\b(?:" + "|".join(terms) + ")") if terms else None
    rows = [r for r in all_rows if (not product or r["product"] == product) and (not indexer or r["indexer"] == indexer)
            and (not daily or r["daily"]) and (max_minimum is None or (r["minimum_amount"] or 0) <= max_minimum)
            and (not term or r["term_bucket"] == term) and (not distributor or r["distributor"] == distributor)
            and (not iq or iq in r["_issuer"]) and all(w in r["_text"] for w in words)
            and not (skip and skip.search(r["_issuer"])) and (unusual or not r["unusual"])]
    key = {"real": "real_annual", "net": "net_annual"}.get(sort, "real_annual")
    page = sorted(rows, key=lambda r: r[key], reverse=True)[offset:offset + limit]
    out = {
        "offers": [{k: v for k, v in r.items() if not k.startswith("_")} for r in page],
        "offset": offset,
        "total": len(rows),
        "hidden_unusual": 0 if unusual else sum(1 for r in all_rows if r["unusual"]),
    }
    if offset == 0:
        out.update({
            "tesouro": fi_compare.tesouro_rows(tesouro.latest(), path, plan_rules.value("custodia_tesouro")),
            "distributors": cache["distributors"],
            "issuers": cache["issuers"],
            "sources": fi_offers.sources(),
            "path": [{"year": date.today().year + 1 + i, "ipca": p[0], "selic": p[1]} for i, p in enumerate(path[:8])],
            "cdi_spread": spread,
            "letters_exempt": date.today() < tax.CUTOFF_2027,
            "disclaimer": DISCLAIMER,
        })
    return out


@router.get("/tesouro/history")
def tesouro_history(bond: str, days: int = 365) -> list[dict]:
    rows = db.fetch_all("SELECT date, buy_rate, sell_rate FROM treasury_rates WHERE bond = %s "
                        "AND date > current_date - %s ORDER BY date", (bond, days))
    return [{"date": r["date"].isoformat(), "buy_rate": _f(r["buy_rate"]), "sell_rate": _f(r["sell_rate"])}
            for r in rows]


@router.get("/quotes/{symbol}")
def quotes(symbol: str, days: int = 400) -> list[dict]:
    rows = db.fetch_all("SELECT ts, open, high, low, close, volume FROM quotes WHERE symbol = %s "
                        "AND ts > now() - make_interval(days => %s) ORDER BY ts", (symbol.upper(), days))
    return [{"time": r["ts"].date().isoformat(), "open": _f(r["open"]), "high": _f(r["high"]), "low": _f(r["low"]),
             "close": _f(r["close"]), "volume": _f(r["volume"])} for r in rows]


@router.get("/signals")
def signals() -> list[dict]:
    return latest_signals()


def _chart_inputs(symbol: str) -> tuple:
    """Sinal atual e fechamentos diários (sem fuso) do ativo."""
    from analyzer.market import b3

    symbol = symbol.upper()
    close = b3.load_closes(symbol, days=1900)
    if close.empty:
        raise HTTPException(404, "sem cotações para este ativo")
    if close.index.tz is not None:
        close.index = close.index.tz_localize(None)
    signal = next((s for s in latest_signals() if s["symbol"] == symbol), None)
    return signal, close


@router.get("/chart-analysis/{symbol}")
def chart_analysis_cached(symbol: str) -> dict:
    """Leitura já feita para o candle e o sinal atuais; null se ainda não pediram."""
    signal, close = _chart_inputs(symbol)
    return {"analysis": chart_view.cached(symbol.upper(), signal, close), "disclaimer": DISCLAIMER}


@router.post("/chart-analysis/{symbol}")
def chart_analysis(symbol: str) -> dict:
    """A IA principal da fila do Plano compara o modelo da plataforma com o desenho do gráfico."""
    signal, close = _chart_inputs(symbol)
    try:
        analysis = chart_view.ask(symbol.upper(), signal, close)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)[:500]) from None
    return {"analysis": analysis, "disclaimer": DISCLAIMER}


@router.get("/signals/{symbol}/history")
def signal_history(symbol: str, limit: int = 200) -> list[dict]:
    rows = db.fetch_all("SELECT created_at, zone, score FROM signals WHERE symbol = %s ORDER BY created_at DESC "
                        "LIMIT %s", (symbol.upper(), limit))
    return [{"created_at": r["created_at"].isoformat(), "zone": r["zone"], "score": float(r["score"])}
            for r in reversed(rows)]


@router.get("/news")
def news(category: str | None = None, source: str | None = None, ticker: str | None = None,
         kind: str | None = None, preferred: bool | None = None, limit: int = 60) -> list[dict]:
    where, params = ["1=1"], []
    for cond, value in (("s.category = %s", category), ("s.slug = %s", source), ("a.kind = %s", kind),
                        ("%s = ANY(an.tickers)", ticker.upper() if ticker else None),
                        ("s.preferred = %s", preferred)):
        if value is not None:
            where.append(cond)
            params.append(value)
    rows = db.fetch_all(f"""
        SELECT a.id, a.kind, a.title, a.url, a.published_at, a.collected_at, a.status, s.slug AS source_slug,
               s.name AS source, s.category, s.preferred, an.summary, an.sentiment, an.sentiment_label,
               an.finbert_label, an.tickers, an.thesis, an.horizon, an.provider, an.model,
               EXISTS (SELECT 1 FROM video_transcripts t WHERE t.article_id = a.id) AS has_transcript
        FROM articles a JOIN sources s ON s.slug = a.source_slug
        LEFT JOIN article_analyses an ON an.article_id = a.id
        WHERE {' AND '.join(where)}
        ORDER BY coalesce(a.published_at, a.collected_at) DESC LIMIT %s""", (*params, limit))
    return [{**r, "sentiment": _f(r["sentiment"]), "tickers": r["tickers"] or [],
             "published_at": r["published_at"].isoformat() if r["published_at"] else None,
             "collected_at": r["collected_at"].isoformat()} for r in rows]


@router.get("/news/sentiment")
def news_sentiment(days: int = 14) -> list[dict]:
    rows = db.fetch_all("""
        SELECT s.name AS source, s.preferred, count(*) AS n, avg(an.sentiment) AS avg_sentiment
        FROM article_analyses an JOIN articles a ON a.id = an.article_id JOIN sources s ON s.slug = a.source_slug
        WHERE an.analyzed_at > now() - make_interval(days => %s) GROUP BY s.name, s.preferred
        ORDER BY s.preferred DESC, n DESC""", (days,))
    return [{**r, "avg_sentiment": _f(r["avg_sentiment"])} for r in rows]


@router.get("/videos")
def videos(q: str | None = None, source: str | None = None, limit: int = Query(100, le=500)) -> dict:
    """Vídeos já transcritos (mais novos primeiro); `q` procura no título e no texto da transcrição."""
    where, params = ["1=1"], []
    if source:
        where.append("s.slug = %s")
        params.append(source)
    if q and q.strip():
        where.append("(a.title ILIKE %s OR t.text ILIKE %s)")
        params += [f"%{q.strip()}%"] * 2
    rows = db.fetch_all(f"""
        SELECT a.id, a.title, a.url, a.published_at, a.collected_at, s.slug AS source_slug, s.name AS source,
               t.origin, t.language, length(t.text) AS chars, t.created_at AS transcribed_at,
               an.summary, an.sentiment_label, an.tickers
        FROM video_transcripts t JOIN articles a ON a.id = t.article_id JOIN sources s ON s.slug = a.source_slug
        LEFT JOIN article_analyses an ON an.article_id = a.id
        WHERE {' AND '.join(where)}
        ORDER BY coalesce(a.published_at, a.collected_at) DESC LIMIT %s""", (*params, limit))
    channels = db.fetch_all("""
        SELECT s.slug, s.name, count(t.article_id) AS transcribed,
               count(*) FILTER (WHERE a.status = 'new' OR (a.status = 'failed' AND a.attempts < 3)) AS waiting
        FROM articles a JOIN sources s ON s.slug = a.source_slug
        LEFT JOIN video_transcripts t ON t.article_id = a.id
        WHERE a.kind = 'video' GROUP BY s.slug, s.name ORDER BY s.name""")
    iso = lambda v: v.isoformat() if v else None  # noqa: E731
    return {"items": [{**r, "tickers": r["tickers"] or [], "published_at": iso(r["published_at"]),
                       "collected_at": iso(r["collected_at"]), "transcribed_at": iso(r["transcribed_at"])}
                      for r in rows],
            "channels": channels}


def _transcript(article_id: int) -> dict:
    r = db.fetch_one("""
        SELECT a.id, a.title, a.url, a.published_at, s.name AS source, t.origin, t.language, t.text, t.segments,
               t.markdown, an.summary, an.sentiment_label, an.tickers, an.thesis, an.horizon
        FROM video_transcripts t JOIN articles a ON a.id = t.article_id JOIN sources s ON s.slug = a.source_slug
        LEFT JOIN article_analyses an ON an.article_id = a.id WHERE a.id = %s""", (article_id,))
    if not r:
        raise HTTPException(404, "vídeo sem transcrição")
    if not r["markdown"]:  # transcrição de antes do Markdown: monta uma vez e guarda
        r["markdown"] = transcript.to_markdown(title=r["title"], url=r["url"], source=r["source"],
                                               published_at=r["published_at"], origin=r["origin"],
                                               language=r["language"], segments=r["segments"], text=r["text"])
        db.execute("UPDATE video_transcripts SET markdown = %s WHERE article_id = %s", (r["markdown"], article_id))
    r["paragraphs"] = transcript.paragraphs(r["segments"], r["text"])
    return r


@router.get("/videos/{article_id}")
def video_detail(article_id: int) -> dict:
    r = _transcript(article_id)
    return {k: v for k, v in r.items() if k not in ("text", "segments")} | {
        "published_at": r["published_at"].isoformat() if r["published_at"] else None,
        "tickers": r["tickers"] or [], "has_srt": bool(r["segments"])}


def _download_name(title: str, ext: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return (re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-").lower()[:80] or "video") + ext


@router.get("/videos/{article_id}/transcript.md")
def video_markdown(article_id: int) -> Response:
    r = _transcript(article_id)
    return Response(r["markdown"], media_type="text/markdown; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{_download_name(r["title"], ".md")}"'})


@router.get("/videos/{article_id}/transcript.srt")
def video_srt(article_id: int) -> Response:
    r = _transcript(article_id)
    if not r["segments"]:
        raise HTTPException(404, "transcrição antiga, sem os tempos de cada trecho")
    return Response(transcript.to_srt(r["segments"]), media_type="application/x-subrip; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{_download_name(r["title"], ".srt")}"'})


@router.get("/sources")
def sources() -> list[dict]:
    return db.fetch_all("SELECT slug, name, kind, url, category, preferred, enabled FROM sources "
                        "ORDER BY preferred DESC, category, name")


@router.get("/digest/latest")
def digest_latest() -> dict | None:
    r = db.fetch_one("SELECT * FROM digests ORDER BY created_at DESC LIMIT 1")
    return {**r, "created_at": r["created_at"].isoformat()} if r else None


class StepIn(BaseModel):
    start: str = Field(pattern=r"^\d{4}-\d{2}$")
    monthly: float = Field(ge=0)


class PlanIn(BaseModel):
    initial: float = Field(ge=0)
    steps: list[StepIn]
    months: int = Field(240, ge=12, le=600)
    pgbl_monthly: float = Field(0, ge=0)
    inflation: float = Field(0.035, ge=0, le=0.5)
    restitution: float = Field(0, ge=0)
    age_now: int = Field(40, ge=18, le=90)
    inss_age: int = Field(65, ge=50, le=90)
    monthly_expense: float = Field(12000, ge=0)
    rates: list[float] = Field(default_factory=lambda: [0.05, 0.06, 0.07])
    inss_monthly: float = Field(0, ge=0)
    end_age: int = Field(95, ge=60, le=110)
    allocation: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ALLOCATION))


def _profile_plan() -> PlanIn:
    p = app_config()["profile"]
    return PlanIn(initial=p["initial"], steps=[StepIn(start=s["from"], monthly=s["monthly"]) for s in p["contributions"]],
                  pgbl_monthly=p["pgbl_monthly"], inflation=p["inflation"], age_now=p["age"],
                  monthly_expense=p["monthly_expense"],
                  months=(p["retirement_year"] - int(p["contributions"][0]["from"][:4]) + 1) * 12)


@router.get("/projection/default")
def projection_default() -> dict:
    plan = _profile_plan()
    return {"input": plan.model_dump(), "result": _run_plan(plan)}


@router.post("/projection")
def projection_run(plan: PlanIn) -> dict:
    return {"input": plan.model_dump(), "result": _run_plan(plan)}


def _run_plan(plan: PlanIn) -> dict:
    steps = [projection.Step(s.start, s.monthly) for s in plan.steps]
    return projection.Plan(initial=plan.initial, steps=steps, start=min(s.start for s in plan.steps),
                           months=plan.months, pgbl_monthly=plan.pgbl_monthly, inflation=plan.inflation,
                           restitution=plan.restitution, age_now=plan.age_now, inss_age=plan.inss_age,
                           monthly_expense=plan.monthly_expense, rates=plan.rates,
                           inss_monthly=plan.inss_monthly, end_age=plan.end_age, allocation=plan.allocation,
                           history=long_history.monthly_columns()).run()


class ActionPlanIn(BaseModel):
    profile: str = Field(pattern="^(conservador|moderado|arrojado)$")
    horizon_years: int = Field(10, ge=1, le=30)
    initial: float = Field(0, ge=0)
    monthly: float = Field(0, ge=0)
    reserve: bool = False
    reserve_pct: float | None = Field(None, ge=0, le=0.9)
    exterior: str = Field("pouco", pattern="^(nao|pouco|bastante)$")
    exterior_via: str = Field("b3", pattern="^(b3|fora)$")
    cripto: bool = False
    drop_reaction: str = Field("espero", pattern="^(vendo|espero|compro)$")
    max_drop: float | None = Field(None, ge=0.01, le=0.6)
    pgbl: bool = False
    use_portfolio: bool = True
    ai: bool = False  # análise da IA ajusta os percentuais (lê notícias e o cenário de hoje; mais lenta)
    # IAs escolhidas para a análise (analisam em paralelo e os ajustes são juntados pela média); vazio = fila "plan"
    ai_providers: list[str] = Field(default_factory=list, max_length=4)
    gross_income: float = Field(0, ge=0)
    # perfil do questionário de IR: o PGBL do plano passa a usar INSS, dependentes, saúde, MEI e o já aportado
    ir_profile_id: int | None = None


def _plan_answers(body: ActionPlanIn) -> action_plan.Answers:
    """Respostas do plano com o contexto do IR (perfil escolhido ou só a renda), com as regras do banco."""
    answers = action_plan.Answers(**body.model_dump(exclude={"ai", "ai_providers", "ir_profile_id"}))
    if body.ir_profile_id is not None:
        profile = ir_store.get_profile(body.ir_profile_id)
        if not profile:
            raise HTTPException(404, "perfil de IR não encontrado")
        answers.ir = ir_plan_link.from_profile(profile)
    elif body.gross_income > 0:
        answers.ir = ir_plan_link.from_income(body.gross_income, meta=ir_rules.load(date.today().year))
    return answers


def _plan_market(horizon_years: int) -> dict:
    """Dados atuais e históricos usados pelo Plano de Ação."""
    latest = macro.latest()
    this_year = date.today().year
    focus = {(f["indicador"], f["ano"]): f["mediana"] / 100 for f in _focus()}
    bonds = tesouro.latest()
    end = date(this_year + horizon_years, 12, 31)
    contracted = {}
    for cls, kind in (("ipca", "IPCA+"), ("pre", "Prefixado")):
        bond = action_plan.pick_bond(bonds, kind, end)
        if bond:
            contracted[cls] = {"rate": bond["buy_rate"] / 100, "until": int(bond["maturity"][:4]),
                               "maturity": bond["maturity"]}
    wl = app_config()["market"]["watchlist"]
    signals = {s["symbol"]: s for s in latest_signals()}

    def candidates(group: str) -> list[dict]:
        return [{"symbol": s, "zone": signals[s]["zone"], "score": signals[s]["score"],
                 "sector": ((signals[s]["indicators"] or {}).get("fundamentos") or {}).get("setor")}
                for s in wl.get(group, []) if s in signals]

    symbols = [*wl.get("acoes", []), *wl.get("fiis", []), *wl.get("etfs", []), "BTCUSDT", "ETHUSDT"]
    quotes_now = {s: _last_two(s) for s in symbols}
    return {
        "focus_ipca": {year: v for (name, year), v in focus.items() if name == "IPCA"},
        "focus_selic": {year: v for (name, year), v in focus.items() if name == "Selic"},
        "contracted": contracted,
        "history": long_history.summary(),
        "monthly": long_history.monthly_columns(),
        "selic_now": (latest.get("selic_meta") or {}).get("value", 0) / 100 or None,
        "cdi_now": (latest.get("cdi_anual") or {}).get("value", 0) / 100 or None,
        "fii_metrics": _fii_metrics(wl.get("fiis", [])),
        "bonds": bonds,
        "acoes": candidates("acoes"),
        "fiis": candidates("fiis"),
        "prices": {s: q["close"] for s, q in quotes_now.items() if q},
        "price_date": max((q["date"] for q in quotes_now.values() if q), default=None),
        "usdbrl": latest.get("usdbrl_ptax", {}).get("value"),
        "institutions": institutions.overview()["institutions"],
        "rules": plan_rules.current(),
        "rules_unchecked": _unchecked_rules(),
    }


def _unchecked_rules() -> int:
    """Regras buscadas automaticamente que ainda estão com o valor inicial do projeto (nunca conferidas)."""
    try:
        return sum(1 for r in plan_rules.rows() if r["auto"] and r["checked_by"] == "inicial")
    except Exception:
        return 0


def _fii_metrics(symbols: list[str]) -> list[dict]:
    """DY, P/VP e preço dos FIIs da lista (informe da CVM); vazio se a CVM estiver fora do ar."""
    try:
        return [r for r in fii_screener.latest() if r["ticker"] in set(symbols)]
    except Exception as exc:
        log.warning("métricas de FIIs indisponíveis: %s", exc)
        return []


@router.post("/plan")
def action_plan_run(body: ActionPlanIn) -> dict:
    market = _plan_market(body.horizon_years)
    answers, positions = _plan_answers(body), importer.latest_positions()
    if unknown := set(body.ai_providers) - set(PROVIDERS):
        raise HTTPException(400, f"IA desconhecida: {', '.join(sorted(unknown))}")
    out = action_plan.build(answers, market, positions)
    ai = None
    if body.ai:
        try:
            data, news = _plan_context(body, out, market)
            view = ai_view.ask(data, news, {x["asset_class"] for x in out["allocation"]},
                               list(dict.fromkeys(body.ai_providers)))
            before = {x["asset_class"]: x["weight"] for x in out["allocation"]}
            out = action_plan.build(answers, market, positions, view["adjust"])
            ai = {**view, "before": before, "applied": out["ai_applied"]}
        except Exception as exc:
            log.warning("análise da IA do plano falhou: %s", exc)
            ai = {"error": str(exc)}
    result = {**out, "ai": ai, "price_date": market["price_date"], "disclaimer": DISCLAIMER}
    try:
        result["run_id"] = plan_history.save(body.model_dump(), result, market)
    except Exception as exc:  # o plano aparece mesmo se o histórico falhar
        log.warning("não foi possível guardar o plano no histórico: %s", exc)
        result["run_id"] = None
    return result


class PlanRunPatch(BaseModel):
    label: str | None = Field(None, max_length=120)
    note: str | None = Field(None, max_length=2000)


@router.get("/plan/runs")
def plan_runs_list() -> list[dict]:
    """Planos montados, do mais novo ao mais antigo (sem o resultado completo)."""
    return plan_history.list_all()


def _plan_run(run_id: int) -> dict:
    run = plan_history.get(run_id)
    if not run:
        raise HTTPException(404, "plano não encontrado no histórico")
    return run


@router.get("/plan/runs/{run_id}")
def plan_runs_get(run_id: int) -> dict:
    return _plan_run(run_id)


@router.get("/plan/runs/{run_id}/json")
def plan_runs_json(run_id: int) -> Response:
    run = _plan_run(run_id)
    return Response(json.dumps(run, ensure_ascii=False, indent=2), media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{plan_history.file_name(run)}"'})


@router.patch("/plan/runs/{run_id}")
def plan_runs_patch(run_id: int, body: PlanRunPatch) -> dict:
    if not plan_history.update(run_id, body.model_dump(exclude_unset=True)):
        raise HTTPException(404, "plano não encontrado no histórico")
    return {"ok": True}


@router.delete("/plan/runs/{run_id}")
def plan_runs_delete(run_id: int) -> dict:
    if not plan_history.delete(run_id):
        raise HTTPException(404, "plano não encontrado no histórico")
    return {"ok": True}


def _plan_news() -> list[dict]:
    """Notícias dos últimos 10 dias sobre juros, inflação, câmbio, bolsa e impostos (RSS e sites acompanhados)."""
    return db.fetch_all(
        "SELECT a.title, coalesce(an.summary, '') AS summary FROM articles a "
        "LEFT JOIN article_analyses an ON an.article_id = a.id "
        "WHERE coalesce(a.published_at, a.collected_at) > now() - interval '10 days' "
        "AND (a.title || ' ' || coalesce(an.summary, '')) ~* "
        "'selic|copom|infla|ipca|fiscal|juros|imposto|tribut|d[oó]lar|c[aâ]mbio|ibovespa|tesouro' "
        "ORDER BY coalesce(a.published_at, a.collected_at) DESC LIMIT 12")


def _plan_context(body: ActionPlanIn, out: dict, market: dict) -> tuple[dict, list[dict]]:
    """Números do dia e do plano que a IA lê (para explicar ou para ajustar)."""
    latest = macro.latest()
    mc = out["monte_carlo"]
    data = {
        "selic_hoje": (latest.get("selic_meta") or {}).get("value"),
        "ipca_12m": (latest.get("ipca_12m") or {}).get("value"),
        "dolar": (latest.get("usdbrl_ptax") or {}).get("value"),
        "focus_e_longo_prazo": out["macro_path"][:5],
        "titulos_de_hoje": market["contracted"],
        "perfil": body.profile, "prazo_anos": body.horizon_years,
        "carteira": {x["asset_class"]: x["weight"] for x in out["allocation"]},
        "nomes_das_classes": {x["asset_class"]: x["label"] for x in out["allocation"]},
        "retorno_medio_ao_ano_pessimista_base_otimista": out["rates"],
        "ajuste_pelo_cenario": (out["market_note"] or {}).get("text"),
        "queda_maxima_que_aguenta": body.max_drop,
        "ajuste_a_queda_maxima": out["fit"],
        "testes_de_estresse": [{"cenario": x["detail"], "queda": x["drop"]} for x in out["stress"]],
        "projecao_final": out["projection"][-1],
        "simulacao": None if not mc else {"chance_de_ganhar_da_inflacao": mc["prob_real_gain"],
                                          "chance_de_perder_dinheiro": mc["prob_nominal_loss"],
                                          "ultimo_ano_em_dinheiro_de_hoje": mc["years"][-1],
                                          "maior_queda_no_caminho": mc["max_drop"]},
        "regras": {r.key: market["rules"].get(r.key) for r in plan_rules.RULES},
    }
    return data, _plan_news()


PLAN_EXPLAIN_SYSTEM = """Você explica, em português simples, por que um plano de investimentos educacional saiu assim.
Use SÓ os números do bloco <dados>; não invente taxas, previsões nem nomes de ativos. Não recomende comprar
ou vender nada específico e não prometa ganhos. Em 3 parágrafos curtos: (1) como está o Brasil agora (Selic,
inflação, juro real, o que o Focus espera e o que as notícias mostram); (2) por que a carteira tem essa divisão
e o que mudou por causa do cenário; (3) o que pode dar errado e o que as probabilidades da simulação dizem.
Fale direto com a pessoa, na segunda pessoa ("você", "sua carteira"); nunca "a pessoa", "o investidor" nem "nós".
Datas no formato brasileiro (18/12/2026) e números com vírgula decimal (7,10%).
Termine lembrando que é um simulador educacional e não uma recomendação."""


@router.post("/plan/explain")
def action_plan_explain(body: ActionPlanIn) -> dict:
    """Texto da IA sobre o cenário do Brasil e o plano. Os números vêm do cálculo; a IA só explica."""
    from analyzer.llm.providers import provider_for

    market = _plan_market(body.horizon_years)
    out = action_plan.build(_plan_answers(body), market, [])
    data, news = _plan_context(body, out, market)
    news_text = "\n".join(f"- {n['title']}: {n['summary'][:300]}" for n in news)
    prompt = f"<dados>\n{json.dumps(data, ensure_ascii=False, default=str)}\n</dados>\n<noticias>\n{news_text}\n</noticias>"
    provider = provider_for("digest")
    try:
        text = provider.write(PLAN_EXPLAIN_SYSTEM, prompt)
    except Exception as exc:
        raise HTTPException(502, f"nenhuma IA respondeu: {exc}") from exc
    return {"text": text.strip(), "provider": provider.name, "model": provider.model, "news": len(news)}


@router.get("/plan/rules")
def plan_rules_list() -> dict:
    """Regras, impostos e custos do Plano de Ação, com a data da última conferência e as mudanças."""
    return {"rules": plan_rules.rows(), "changes": plan_rules.changes(), "stale_days": plan_rules.STALE_DAYS}


@router.post("/plan/rules/refresh")
def plan_rules_refresh() -> dict:
    """Confere agora todas as regras automáticas (fontes, notícias e RSS)."""
    try:
        changed = plan_rules.refresh(force=True)
    except Exception as exc:
        raise HTTPException(502, f"não foi possível conferir as regras: {exc}") from exc
    return {"changed": changed, **plan_rules_list()}


class EvaluateIn(BaseModel):
    symbols: str = Field(max_length=300)


@router.post("/evaluate")
def evaluate_stocks(body: EvaluateIn) -> list[dict]:
    symbols = evaluate.parse(body.symbols)
    if not symbols or len(symbols) > evaluate.MAX_SYMBOLS:
        raise HTTPException(400, f"informe de 1 a {evaluate.MAX_SYMBOLS} códigos separados por vírgula")
    return evaluate.evaluate(symbols)


@router.get("/tax/compare")
def tax_compare(days: int = 730) -> dict:
    cdi = macro.latest().get("cdi_anual", {}).get("value", 13.65) / 100
    return {"cdi": cdi, "days": days, "status_pl_6155": tax.PL_6155_STATUS, "rows": tax.compare_products(cdi, days)}


@router.get("/fiis/screener")
def fiis_screener() -> list[dict]:
    try:
        return fii_screener.latest()
    except Exception as exc:
        log.warning("screener de FIIs falhou", exc_info=True)
        raise HTTPException(502, f"dados da CVM/B3 indisponíveis: {exc}") from exc


@router.post("/ir/calculate")
async def ir_calculate(file: UploadFile) -> dict:
    """Calcula em memória: o arquivo de negociações não é gravado."""
    content = await file.read()
    try:
        trades = await asyncio.to_thread(ir_bolsa.read_trades, content, file.filename or "")
    except Exception as exc:
        raise HTTPException(400, f"arquivo não reconhecido: {exc}") from exc
    return await asyncio.to_thread(ir_bolsa.calculate, trades, _kinds(set(trades["symbol"])))


def _kinds(symbols: set[str]) -> dict[str, str]:
    """Classe de cada código pelo COTAHIST; na falta, pela watchlist."""
    year = date.today().year
    try:
        cotahist.year_file(year)
    except Exception as exc:
        log.warning("COTAHIST indisponível: %s", exc)
    instruments = cotahist.instruments(year)
    wl = app_config()["market"]["watchlist"]
    fallback = {s: k for group, k in (("acoes", "acao"), ("fiis", "fii"), ("etfs", "etf")) for s in wl.get(group, [])}
    return {s: (instruments.get(s) or {}).get("kind") or fallback.get(s) for s in symbols}


@router.get("/portfolio")
def portfolio() -> dict:
    positions = importer.latest_positions()
    by_class: dict[str, float] = {}
    for p in positions:
        by_class[p["asset_class"]] = by_class.get(p["asset_class"], 0) + p["value"]
    target = app_config().get("portfolio_target", {})
    return {"positions": positions, "total": sum(by_class.values()),
            "allocation": rebalance.deviations(by_class, target) if positions else [], "target": target}


@router.post("/portfolio/import")
async def portfolio_import(file: UploadFile) -> dict:
    content = await file.read()
    name = (file.filename or "").lower()
    try:
        parse = importer.parse_b3_xlsx if name.endswith((".xlsx", ".xls")) else importer.parse_csv
        rows = await asyncio.to_thread(parse, content)
    except Exception as exc:
        raise HTTPException(400, f"arquivo não reconhecido: {exc}") from exc
    if not rows:
        raise HTTPException(400, "nenhuma posição encontrada no arquivo")
    # fora do laço de eventos: ler a planilha e gravar no banco não pode travar as outras telas
    return {"import_id": await asyncio.to_thread(importer.save, rows), "positions": len(rows)}


# ---------- livro de movimentações (Carteira) ----------

def _kinds_safe(symbols: set[str]) -> dict[str, str | None]:
    try:
        return _kinds(symbols)
    except Exception as exc:  # sem COTAHIST, a classe sai pelo código (ledger.asset_class)
        log.warning("classes do COTAHIST indisponíveis: %s", exc)
        return {}


def _ledger_quotes(only: list[str] | None = None) -> None:
    try:
        ledger_service.update_quotes(only)
    except Exception:
        log.warning("cotações do livro falharam", exc_info=True)


@router.get("/portfolio/summary")
def portfolio_summary() -> dict:
    return ledger_service.summary(app_config().get("portfolio_target", {}), importer.latest_positions())


@router.get("/portfolio/history")
def portfolio_history() -> dict:
    rows = ledger_service.rows()
    syms = sorted({r["symbol"] for r in rows})
    return ledger_rules.equity_series(rows, ledger_service.closes(syms))


@router.get("/ledger")
def ledger_list() -> list[dict]:
    return [{**r, "date": r["date"].isoformat(), "created_at": r["created_at"].isoformat()}
            for r in reversed(ledger_service.rows())]


class LedgerIn(BaseModel):
    date: Day
    symbol: str = Field(min_length=4, max_length=12)
    kind: Literal["compra", "venda", "bonificacao", "desdobramento", "grupamento"]
    quantity: float = Field(gt=0)
    price: float = Field(0, ge=0)
    fees: float = Field(0, ge=0)
    broker: str | None = Field(None, max_length=80)


@router.post("/ledger")
def ledger_add(body: LedgerIn, background: BackgroundTasks) -> dict:
    symbol = ledger_rules.ticker_of(body.symbol)
    if not symbol:
        raise HTTPException(400, "código de negociação inválido (ex.: PETR4, HGLG11, BOVA11)")
    if body.kind in ("compra", "venda") and not body.price:
        raise HTTPException(400, "informe o preço")
    if body.kind in ("desdobramento", "grupamento") and body.quantity <= 1:
        raise HTTPException(400, "o fator precisa ser maior que 1 (ex.: 2 para 1 virou 2)")
    mov = {**body.model_dump(), "symbol": symbol, "source": "manual", "origin": "lançamento manual",
           "broker": (body.broker or "").strip().upper() or None}
    added = ledger_service.insert(ledger_service._with_class([mov], _kinds_safe))
    background.add_task(_ledger_quotes, [symbol])
    return {"added": added}


@router.delete("/ledger/{ledger_id}")
def ledger_delete(ledger_id: int) -> dict:
    ledger_service.delete(ledger_id)
    return {"ok": True}


@router.delete("/ledger")
def ledger_clear() -> dict:
    ledger_service.clear()
    return {"ok": True}


@router.post("/ledger/import")
async def ledger_import(file: UploadFile, background: BackgroundTasks) -> dict:
    """Extrato de Negociação ou de Movimentação da Área do Investidor B3 (.xlsx ou .csv)."""
    content = await file.read()
    try:
        result = await asyncio.to_thread(ledger_service.import_statement, content, _kinds_safe)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.warning("extrato não importado", exc_info=True)
        raise HTTPException(400, f"arquivo não reconhecido: {exc}") from exc
    background.add_task(_ledger_quotes)
    return result


@router.post("/ledger/quotes")
async def ledger_quotes() -> dict:
    return {"rows": await asyncio.to_thread(ledger_service.update_quotes)}


@router.get("/ledger/income")
def ledger_income() -> list[dict]:
    return ledger_service.income_rows()


@router.get("/ticker-strip")
def ticker_strip() -> dict:
    """Faixa do topo: Selic, dólar, Ibovespa e os papéis da carteira com a variação do dia."""
    latest = macro.latest()
    syms = [p["symbol"] for p in ledger_rules.positions(ledger_service.rows())["positions"] if p["quantity"] > 0]
    prices = ledger_service.last_prices(syms[:20])
    return {"selic": (latest.get("selic_meta") or {}).get("value"),
            "markets": [m for m in (_last_two(s) for s in ("IBOV", "USDBRL")) if m],
            "assets": [{"symbol": s, "close": prices[s][1], "change": prices[s][1] / prices[s][2] - 1 if prices[s][2] else 0}
                       for s in syms[:20] if s in prices]}


class SnapshotIn(BaseModel):
    answers: dict
    allocation: list[dict] = Field(max_length=20)
    monthly: list[dict] = Field(max_length=60)
    fii_symbols: list[str] = Field(default_factory=list, max_length=20)
    ipca_bond: dict | None = None
    run_id: int | None = None  # execução do histórico de onde o plano saiu


@router.post("/plan/snapshot")
def plan_snapshot(body: SnapshotIn) -> dict:
    """Guarda o plano do mês (referência para o "planejado × comprado") e cria os alertas padrão que faltam."""
    snapshot_id = purchases.save_snapshot(body.answers, body.allocation, body.monthly, body.run_id)
    neutral = float(plan_rules.current().get("juro_real_neutro", plan_rules.DEFAULTS["juro_real_neutro"]))
    fiis = sorted({purchases.key(s) for s in body.fii_symbols} & set(action_plan.FII_KIND)
                  | {purchases.key(s) for s in body.fii_symbols if purchases.key(s) in app_config()["market"]["watchlist"].get("fiis", [])})
    created = price_alerts.add_defaults(price_alerts.default_alerts(fiis, body.ipca_bond, neutral))
    return {"id": snapshot_id, "alerts_created": created}


@router.get("/plan/snapshot/latest")
def plan_snapshot_latest() -> dict | None:
    return purchases.latest_snapshot()


class PurchaseIn(BaseModel):
    date: Day
    symbol: str = Field(min_length=1, max_length=80)
    asset_class: str = Field(pattern="^(reserva|selic|ipca|pre|acoes|fiis|exterior|cripto|pgbl)$")
    quantity: float = Field(gt=0)
    price: float = Field(ge=0)
    fees: float = Field(0, ge=0)
    note: str | None = Field(None, max_length=300)


@router.get("/purchases")
def purchases_list() -> list[dict]:
    return purchases.list_all()


@router.post("/purchases")
def purchases_add(body: PurchaseIn) -> dict:
    snap = purchases.latest_snapshot()
    return {"added": purchases.add([body.model_dump()], snapshot_id=snap["id"] if snap else None)}


@router.delete("/purchases/{purchase_id}")
def purchases_delete(purchase_id: int) -> dict:
    purchases.delete(purchase_id)
    return {"ok": True}


@router.post("/purchases/import")
async def purchases_import(file: UploadFile) -> dict:
    """Só as compras da nota de negociação da B3 (XLSX) ou de um CSV date,symbol,side,qty,price[,fees]."""
    content = await file.read()
    try:
        rows = await asyncio.to_thread(purchases.parse_b3, content, file.filename or "",
                                       app_config()["market"]["watchlist"], action_plan.FII_KIND)
    except Exception as exc:
        raise HTTPException(400, f"arquivo não reconhecido: {exc}") from exc
    if not rows:
        raise HTTPException(400, "nenhuma compra encontrada no arquivo")
    return {"found": len(rows), "added": await asyncio.to_thread(purchases.add, rows, source="b3")}


@router.get("/purchases/summary")
def purchases_summary() -> dict:
    rows = purchases.list_all()
    return {"positions": purchases.positions(rows), "months": purchases.by_month(rows)}


@router.get("/purchases/vs-plan")
def purchases_vs_plan() -> dict | None:
    return purchases.vs_plan()


class AlertIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=80)
    kind: str = Field(pattern="^(fii|ipca|pre)$")
    rule: str = Field(pattern="^(bazin|pvp_max|premium_min|real_rate_min|rate_min)$")
    threshold: float = Field(ge=-1, le=5)
    active: bool = True


@router.get("/alerts")
def alerts_list() -> list[dict]:
    return price_alerts.list_alerts()


@router.post("/alerts")
def alerts_upsert(body: AlertIn) -> dict:
    try:
        price_alerts.upsert(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@router.delete("/alerts/{alert_id}")
def alerts_delete(alert_id: int) -> dict:
    price_alerts.delete(alert_id)
    return {"ok": True}


@router.get("/alerts/events")
def alerts_events(unseen: bool = False) -> list[dict]:
    return price_alerts.events(only_unseen=unseen)


@router.post("/alerts/events/seen")
def alerts_seen_all() -> dict:
    price_alerts.mark_seen()
    return {"ok": True}


@router.post("/alerts/events/{event_id}/seen")
def alerts_seen(event_id: int) -> dict:
    price_alerts.mark_seen(event_id)
    return {"ok": True}


def _run_dict(r: dict) -> dict:
    return {**r, "started_at": r["started_at"].isoformat(),
            "finished_at": r["finished_at"].isoformat() if r["finished_at"] else None}


class EmailPrefs(BaseModel):
    statement_senders: list[str] = Field(max_length=50)
    newsletter_senders: list[str] = Field(max_length=50)
    send_digest: bool
    send_alerts: bool = True


@router.get("/email")
def email_overview() -> dict:
    docs = db.fetch_all("SELECT id, account, sender, subject, received_at, filename, imported_at FROM email_documents "
                        "ORDER BY received_at DESC NULLS LAST LIMIT 100")
    return {"accounts": mail_accounts.list_accounts(), "preferences": mail.preferences(),
            "documents": [{**d, "received_at": d["received_at"].isoformat() if d["received_at"] else None,
                           "imported_at": d["imported_at"].isoformat() if d["imported_at"] else None} for d in docs]}


@router.put("/email/preferences")
def email_preferences(prefs: EmailPrefs) -> dict:
    value = prefs.model_dump()
    for key in ("statement_senders", "newsletter_senders"):
        value[key] = [s for s in (v.strip().lower() for v in value[key]) if len(s) > 3 and "." in s]
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES ('email_preferences', %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (db.json(value),))
    return email_overview()


@router.post("/email/documents/{doc_id}/import")
def email_import(doc_id: int) -> dict:
    doc = db.fetch_one("SELECT path, filename FROM email_documents WHERE id = %s", (doc_id,))
    if not doc or doc["filename"].lower().endswith(".pdf"):
        raise HTTPException(400, "só é possível importar planilhas XLSX ou CSV")
    content = Path(doc["path"]).read_bytes()
    try:
        is_csv = doc["filename"].lower().endswith(".csv")
        rows = importer.parse_csv(content) if is_csv else importer.parse_b3_xlsx(content)
    except Exception as exc:
        raise HTTPException(400, f"arquivo não reconhecido: {exc}") from exc
    if not rows:
        raise HTTPException(400, "nenhuma posição encontrada no arquivo")
    importer.save(rows)
    db.execute("UPDATE email_documents SET imported_at = now() WHERE id = %s", (doc_id,))
    return {"positions": len(rows)}


@router.get("/runs")
def runs(limit: int = 50) -> list[dict]:
    return [_run_dict(r) for r in db.fetch_all("SELECT * FROM runs ORDER BY started_at DESC LIMIT %s", (limit,))]


class ConfigIn(BaseModel):
    analysis_interval_minutes: int | None = Field(None, ge=1, le=1440)
    collect_interval_minutes: int | None = Field(None, ge=1, le=1440)
    llm_provider: str | None = Field(None, pattern="^(ollama|claude|openai|openrouter|auto)$")
    llm_model_ollama: str | None = Field(None, max_length=120)
    llm_model_claude: str | None = Field(None, max_length=120)
    llm_model_openai: str | None = Field(None, max_length=120)
    llm_model_openrouter: str | None = Field(None, max_length=120)
    llm_priority: dict[Literal["news", "digest", "plan"], list[Literal["ollama", "claude", "openai", "openrouter"]]] | None = None


@router.get("/config")
def get_config() -> dict:
    sched = STATE.get("scheduler")
    return {
        "analysis_interval_minutes": analysis_interval_minutes(),
        "collect_interval_minutes": collect_interval_minutes(),
        "llm_priority": llm_priority(),
        "llm_provider": llm_provider_name(),
        **{f"llm_model_{p}": llm_model(p) or "" for p in PROVIDERS},
        "scheduler": sched.status() if sched else None,
        "watchlist": app_config()["market"]["watchlist"],
        "crypto": app_config()["market"]["crypto"],
    }


@router.put("/config")
def put_config(cfg: ConfigIn) -> dict:
    for key, value in cfg.model_dump(exclude_none=True).items():
        if trace.enabled():
            trace.record("config", f"{key} alterado", key=key, detail={"novo valor": value, "anterior": setting(key)})
        db.execute("INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, now()) "
                   "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (key, db.json(value)))
    return get_config()


@router.get("/backup")
def backup_summary() -> dict:
    return backup.summary()


@router.get("/backup/export")
def backup_export(format: Literal["json", "sql"] = "json", market: bool = True) -> StreamingResponse:
    """Baixa todos os dados (transcrições, análises, regras, taxas, compras…); sem chaves nem senhas."""
    stamp = date.today().isoformat()
    gen = backup.export_json(market) if format == "json" else backup.export_sql(market)
    media = "application/json" if format == "json" else "application/sql"
    if trace.enabled():
        trace.record("config", f"backup exportado ({format})", detail={"dados de mercado": market})
    return StreamingResponse((c.encode() for c in gen), media_type=f"{media}; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="investiment-guide-{stamp}.{format}"'})


@router.post("/backup/import")
async def backup_import(file: UploadFile, mode: Literal["merge", "replace"] = "merge") -> dict:
    content = await file.read()
    try:
        result = await asyncio.to_thread(backup.import_backup, content, file.filename or "", mode)
    except backup.BackupError as exc:
        raise HTTPException(400, str(exc)) from exc
    if trace.enabled():
        trace.record("config", f"backup importado ({result['format']}, {mode})",
                     detail={"inseridas": result["inserted"], "puladas": result["skipped"]})
    return result


def _youtube_state() -> dict:
    lines = youtube_list.parse_lines(setting(youtube_list.LIST_KEY, "") or "")
    resolved = setting(youtube_list.RESOLVED_KEY, {}) or {}
    included = [{"name": s["name"], "url": s["url"]} for s in sources_config()["sources"]
                if s["kind"] == "youtube" and s.get("enabled", True)]
    return {"text": setting(youtube_list.LIST_KEY, "") or "",
            "items": [{"line": ln, **resolved.get(ln, {"ok": False, "error": "ainda não verificado"})} for ln in lines],
            "included": included}


class YoutubeIn(BaseModel):
    text: str = Field(max_length=40_000)


@router.get("/youtube")
def get_youtube() -> dict:
    return _youtube_state()


@router.put("/youtube")
def put_youtube(body: YoutubeIn) -> dict:
    """Salva a lista de canais/vídeos e resolve cada linha (pode levar alguns segundos)."""
    resolved = youtube_list.save(body.text)
    if trace.enabled():
        trace.record("config", "lista do YouTube alterada", key=youtube_list.LIST_KEY,
                     detail={"linhas": len(resolved), "com erro": sum(not r["ok"] for r in resolved.values())})
    return _youtube_state()


def _secrets_status() -> dict:
    """Nunca devolve a chave: só se existe, de onde vem e os 4 últimos caracteres."""
    stored = stored_secrets()

    def status(name: str) -> dict:
        value = stored.get(name) or env(name)
        return {"configured": bool(value), "source": "tela" if stored.get(name) else "ambiente" if value else None,
                "hint": value[-4:] if value and len(value) >= 12 else None}

    return {name: status(name) for name in SECRET_KEYS}


@router.get("/secrets")
def get_secrets() -> dict:
    return _secrets_status()


@router.put("/secrets")
def put_secrets(changes: dict[str, str | None]) -> dict:
    if unknown := set(changes) - set(SECRET_KEYS):
        raise HTTPException(400, f"chave desconhecida: {', '.join(sorted(unknown))}")
    if any(v and len(v) > 500 for v in changes.values()):
        raise HTTPException(400, "chave longa demais")
    save_secrets(changes)
    for name, value in changes.items():
        trace.record("config", f"chave {name} {'salva' if value else 'removida'}", key=name)
    return _secrets_status()


@router.get("/llm/models")
def llm_models(provider: str) -> dict:
    if provider not in ("ollama", "claude", "openai", "openrouter"):
        raise HTTPException(404, "provedor desconhecido")
    try:
        from analyzer.llm.providers import list_models

        return {"models": list_models(provider), "error": None}
    except Exception as exc:
        key = {"claude": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "openrouter": "OPENROUTER_API_KEY"}.get(provider)
        if key and not secret(key):
            return {"models": [], "error": "Informe a chave para ver a lista de modelos."}
        return {"models": [], "error": str(exc)[:200]}


@router.get("/llm/status")
def llm_status() -> dict:
    out: dict = {"provider": llm_provider_name()}
    try:
        from analyzer.llm.providers import OllamaProvider

        o = OllamaProvider()
        available = o.available()
        installed = []
        if available:
            try:
                installed = [m.model for m in o.client.list().models]
            except Exception:
                installed = []
        out["ollama"] = {"model": o.model, "available": available, "installed": installed}
    except Exception as exc:
        out["ollama"] = {"available": False, "error": str(exc)}
    try:
        from analyzer.llm.providers import ClaudeProvider

        c = ClaudeProvider()
        out["claude"] = {"model": c.model, "digest_model": c.digest_model, "available": c.available()}
    except Exception as exc:
        out["claude"] = {"available": False, "error": str(exc)[:200]}
    for name in ("openai", "openrouter"):
        try:
            from analyzer.llm.providers import CompatibleProvider

            c = CompatibleProvider(name)
            out[name] = {"model": c.model, "available": c.available()}
        except Exception as exc:
            out[name] = {"available": False, "error": str(exc)[:200]}
    return out


@router.get("/institutions")
def institutions_list() -> dict:
    return institutions.overview()


class ReviewIn(BaseModel):
    accept: bool


@router.post("/institutions/fees/{fee_id}/review")
def institution_fee_review(fee_id: int, body: ReviewIn) -> dict:
    institutions.review_fee(fee_id, body.accept)
    return {"ok": True}


@router.post("/institutions/suggestions/{suggestion_id}/review")
def institution_suggestion_review(suggestion_id: int, body: ReviewIn) -> dict:
    try:
        institutions.review_suggestion(suggestion_id, body.accept)
    except KeyError:
        raise HTTPException(404, "sugestão não encontrada ou já revisada") from None
    return {"ok": True}


@router.post("/run/{job}")
def run_job(job: str) -> dict:
    if job not in JOBS:
        raise HTTPException(404, f"job desconhecido; opções: {sorted(JOBS)}")
    trace.record("job", f"{job} pedido manualmente", job=job)
    threading.Thread(target=JOBS[job], daemon=True, name=f"manual-{job}").start()
    return {"started": job}


@router.get("/events")
async def events():
    """SSE: avisa o dashboard quais jobs estão rodando e quando um termina,
    para ele mostrar o indicador de atualização e recarregar os dados."""

    async def gen():
        last = None
        running_last = None
        while True:
            rows = await asyncio.to_thread(db.fetch_all, "SELECT service, job, started_at FROM runs WHERE status = 'running' "
                                                         "AND started_at > now() - interval '2 hours' ORDER BY started_at")
            running = [{"service": r["service"], "job": r["job"], "started_at": r["started_at"].isoformat()} for r in rows]
            if running != running_last:
                yield {"event": "running", "data": json.dumps(running)}
                running_last = running
            row = await asyncio.to_thread(db.fetch_one, "SELECT id, job, status, finished_at FROM runs "
                                                        "WHERE finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT 1")
            key = (row["id"], row["status"]) if row else None
            if key != last and row:
                if last is not None:
                    yield {"event": "run", "data": json.dumps({"job": row["job"], "status": row["status"]})}
                last = key
            await asyncio.sleep(5)

    return EventSourceResponse(gen())


class TraceIn(BaseModel):
    enabled: bool | None = None
    bodies: bool | None = None


@router.get("/trace")
def trace_get(after: int = 0, kind: str | None = None, level: str | None = None, q: str | None = None,
              limit: int = Query(300, ge=1, le=3000)) -> dict:
    return {**trace.STATE, **trace.stats(),
            "events": trace.events(after=after, kind=kind, level=level, q=q, limit=limit)}


@router.put("/trace")
def trace_put(body: TraceIn) -> dict:
    state = trace.configure(**body.model_dump())
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES ('trace', %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (db.json(state),))
    return {**state, **trace.stats()}


@router.delete("/trace")
def trace_clear() -> dict:
    trace.clear()
    return {**trace.STATE, **trace.stats()}
