"""Trace: registro em memória do que o analyzer faz, ligado na tela Configurações › Trace.

Captura, enquanto ligado:
- entrada: pedidos que o dashboard faz à API (método, caminho, status, tempo, corpo);
- saida: chamadas HTTP feitas via httpx (fontes de dados, IAs, e-mail);
- job: início e fim de cada execução agendada ou manual;
- config: mudanças de configuração e chaves (só os nomes das chaves);
- log: avisos e erros de qualquer módulo, e mensagens informativas do analyzer.

Desligado, o custo é um `if`. Chaves, tokens e senhas são mascarados antes de guardar.
Fica só na memória (últimos CAPACITY eventos) e some ao reiniciar o serviço.
"""

from __future__ import annotations

import itertools
import logging
import re
import threading
import time
import traceback
from collections import deque
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

CAPACITY = 3000
BODY_LIMIT = 4000
KINDS = ("entrada", "saida", "job", "config", "log")

_events: deque[dict] = deque(maxlen=CAPACITY)
_ids = itertools.count(1)
_lock = threading.Lock()
STATE = {"enabled": False, "bodies": True}

SENSITIVE_HEADERS = {"authorization", "proxy-authorization", "x-api-key", "api-key", "cookie", "set-cookie",
                     "x-goog-api-key"}
SENSITIVE_PARAM = re.compile(r"token|key|secret|password|senha|code|auth", re.I)
_SECRET_IN_TEXT = re.compile(
    r'(?i)("?(?:[\w-]*token|api[_-]?key|[\w-]*secret|password|senha|refresh_token|access_token)"?\s*[:=]\s*"?)'
    r'([^"&\s,}]{4,})')


# ---------------------------------------------------------------- estado

def configure(enabled: bool | None = None, bodies: bool | None = None) -> dict:
    if enabled is not None:
        if enabled and not STATE["enabled"]:
            STATE["enabled"] = True
            record("config", "Trace ligado")
        elif not enabled and STATE["enabled"]:
            record("config", "Trace desligado")
            STATE["enabled"] = False
    if bodies is not None:
        STATE["bodies"] = bool(bodies)
    return dict(STATE)


def enabled() -> bool:
    return STATE["enabled"]


def clear() -> None:
    with _lock:
        _events.clear()


def record(kind: str, summary: str, *, level: str = "info", **fields: Any) -> dict | None:
    if not STATE["enabled"]:
        return None
    event = {"id": 0, "ts": datetime.now(UTC).isoformat(timespec="milliseconds"), "kind": kind, "level": level,
             "summary": redact_text(summary)[:500], **{k: v for k, v in fields.items() if v is not None}}
    with _lock:
        event["id"] = next(_ids)
        _events.append(event)
    return event


def events(*, after: int = 0, kind: str | None = None, level: str | None = None, q: str | None = None,
           limit: int = 500) -> list[dict]:
    """Mais recentes primeiro. `kind` aceita 'falhas' (warn + error de qualquer tipo)."""
    with _lock:
        items = list(_events)
    out = []
    needle = (q or "").lower()
    for e in reversed(items):
        if e["id"] <= after:
            break
        if kind == "falhas":
            if e["level"] == "info":
                continue
        elif kind and e["kind"] != kind:
            continue
        if level and e["level"] != level:
            continue
        if needle and needle not in _haystack(e):
            continue
        out.append(e)
        if len(out) >= limit:
            break
    return out


def stats() -> dict:
    with _lock:
        items = list(_events)
    by_kind = {k: 0 for k in KINDS}
    errors = 0
    for e in items:
        by_kind[e["kind"]] = by_kind.get(e["kind"], 0) + 1
        errors += e["level"] == "error"
    return {"total": len(items), "capacity": CAPACITY, "by_kind": by_kind, "errors": errors,
            "last_id": items[-1]["id"] if items else 0}


def _haystack(e: dict) -> str:
    return " ".join(str(e.get(k, "")) for k in ("summary", "method", "url", "path", "status", "logger", "job")).lower()


# ---------------------------------------------------------------- mascaramento

_secrets_cache: dict = {"at": -1e9, "values": []}


def _secret_values() -> list[str]:
    """Valores das chaves configuradas, para apagá-los de qualquer texto (relido a cada 30 s)."""
    if time.monotonic() - _secrets_cache["at"] > 30:
        try:
            from analyzer.config import SECRET_KEYS, secret

            values = [v for v in (secret(k) for k in SECRET_KEYS) if v and len(v) >= 6]
        except Exception:
            values = []
        _secrets_cache.update(at=time.monotonic(), values=values)
    return _secrets_cache["values"]


def redact_text(text: str) -> str:
    if not text:
        return text
    for value in _secret_values():
        text = text.replace(value, "***")
    return _SECRET_IN_TEXT.sub(r"\1***", text)


def redact_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query:
        return url
    query = urlencode([(k, "***" if SENSITIVE_PARAM.search(k) else v) for k, v in parse_qsl(parts.query, keep_blank_values=True)],
                      safe="*:/,")
    return urlunsplit(parts._replace(query=query))


def redact_headers(headers: Any) -> dict[str, str]:
    return {k: ("***" if k.lower() in SENSITIVE_HEADERS else redact_text(v)) for k, v in dict(headers).items()}


def body_text(content: bytes | None, content_type: str | None) -> str | None:
    """Só texto (JSON, HTML, XML, formulário); binário vira uma nota com o tamanho."""
    if not STATE["bodies"] or not content:
        return None
    ct = (content_type or "").lower()
    if not any(t in ct for t in ("json", "text", "xml", "html", "x-www-form-urlencoded", "javascript")) and ct:
        return f"<{len(content)} bytes, {ct.split(';')[0]}>"
    text = content[:BODY_LIMIT * 2].decode("utf-8", errors="replace")
    text = redact_text(text)
    if len(content) > BODY_LIMIT:
        return text[:BODY_LIMIT] + f"\n… (+{len(content) - BODY_LIMIT} bytes)"
    return text


# ---------------------------------------------------------------- saída: httpx

_orig_send = httpx.Client.send
_orig_async_send = httpx.AsyncClient.send


def _req_body(request: httpx.Request) -> str | None:
    try:
        return body_text(request.content, request.headers.get("content-type"))
    except httpx.RequestNotRead:
        return "<corpo em streaming>"


def _out_event(request: httpx.Request, response: httpx.Response | None, started: float, stream: bool,
               error: BaseException | None) -> None:
    ms = round((time.perf_counter() - started) * 1000)
    url = redact_url(str(request.url))
    detail: dict[str, Any] = {"request_headers": redact_headers(request.headers), "request_body": _req_body(request)}
    if response is not None:
        detail["response_headers"] = redact_headers(response.headers)
        if not stream:
            try:
                detail["response_body"] = body_text(response.content, response.headers.get("content-type"))
            except httpx.ResponseNotRead:
                pass
        else:
            detail["response_body"] = "<resposta em streaming>"
        status = response.status_code
        level = "error" if status >= 500 else "warn" if status >= 400 else "info"
        summary = f"{request.method} {request.url.host}{request.url.path} → {status}"
    else:
        status, level = None, "error"
        detail["error"] = f"{type(error).__name__}: {error}"
        summary = f"{request.method} {request.url.host}{request.url.path} ✗ {type(error).__name__}"
    record("saida", summary, level=level, method=request.method, url=url, host=request.url.host, status=status,
           ms=ms, detail=detail)


def _send(self, request, *args, **kwargs):
    if not STATE["enabled"]:
        return _orig_send(self, request, *args, **kwargs)
    started = time.perf_counter()
    try:
        response = _orig_send(self, request, *args, **kwargs)
    except BaseException as exc:
        _out_event(request, None, started, False, exc)
        raise
    _out_event(request, response, started, kwargs.get("stream", False), None)
    return response


async def _async_send(self, request, *args, **kwargs):
    if not STATE["enabled"]:
        return await _orig_async_send(self, request, *args, **kwargs)
    started = time.perf_counter()
    try:
        response = await _orig_async_send(self, request, *args, **kwargs)
    except BaseException as exc:
        _out_event(request, None, started, False, exc)
        raise
    _out_event(request, response, started, kwargs.get("stream", False), None)
    return response


# ---------------------------------------------------------------- logs

# httpx/httpcore repetem o que já vem de "saida"; uvicorn.access repete "entrada"
_SKIP_LOGGERS = ("httpx", "httpcore", "uvicorn.access", "sse_starlette", "watchfiles")


class TraceHandler(logging.Handler):
    def emit(self, rec: logging.LogRecord) -> None:
        if not STATE["enabled"] or rec.name.startswith(_SKIP_LOGGERS):
            return
        if rec.levelno < logging.WARNING and not rec.name.startswith("analyzer"):
            return
        try:
            level = "error" if rec.levelno >= logging.ERROR else "warn" if rec.levelno >= logging.WARNING else "info"
            detail = None
            if rec.exc_info:
                detail = {"error": redact_text("".join(traceback.format_exception(*rec.exc_info))[-6000:])}
            record("log", rec.getMessage(), level=level, logger=rec.name, detail=detail)
        except Exception:  # o trace nunca derruba quem loga
            pass


_handler = TraceHandler(level=logging.INFO)


# ---------------------------------------------------------------- instalação

def install(initial: dict | None = None) -> None:
    """Liga os ganchos (idempotente). `initial` vem da tabela settings."""
    httpx.Client.send = _send  # type: ignore[method-assign]
    httpx.AsyncClient.send = _async_send  # type: ignore[method-assign]
    root = logging.getLogger()
    if _handler not in root.handlers:
        root.addHandler(_handler)
    analyzer_logger = logging.getLogger("analyzer")
    if analyzer_logger.level == logging.NOTSET or analyzer_logger.level > logging.INFO:
        analyzer_logger.setLevel(logging.INFO)
    if initial:
        STATE["bodies"] = bool(initial.get("bodies", STATE["bodies"]))
        STATE["enabled"] = bool(initial.get("enabled", False))
