import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from analyzer import trace


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(trace, "_secret_values", lambda: ["sk-segredo-123456"])
    trace.install()
    trace.clear()
    trace.configure(enabled=True, bodies=True)
    yield
    trace.configure(enabled=False)
    trace.clear()


def test_disabled_records_nothing():
    trace.configure(enabled=False)
    trace.clear()
    assert trace.record("log", "x") is None
    assert trace.events() == []


def test_outgoing_http_is_recorded_and_masked():
    def handler(request):
        return httpx.Response(200, json={"ok": True, "access_token": "abcdef123"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        c.get("https://api.exemplo.com/dados?token=xyz123&serie=433",
              headers={"Authorization": "Bearer sk-segredo-123456"})
    [e] = trace.events(kind="saida")
    assert e["status"] == 200 and e["host"] == "api.exemplo.com"
    assert "xyz123" not in e["url"] and "serie=433" in e["url"]
    assert e["detail"]["request_headers"]["authorization"] == "***"
    assert "abcdef123" not in e["detail"]["response_body"]


def test_outgoing_failure_is_error():
    def handler(request):
        raise httpx.ConnectError("sem rede")

    with httpx.Client(transport=httpx.MockTransport(handler)) as c, pytest.raises(httpx.ConnectError):
        c.get("https://fora.do.ar/")
    [e] = trace.events(kind="falhas")
    assert e["kind"] == "saida" and e["level"] == "error" and "ConnectError" in e["detail"]["error"]


def test_logs_warnings_and_secret_values_masked():
    logging.getLogger("analyzer.teste").warning("chave sk-segredo-123456 recusada")
    logging.getLogger("httpx").warning("ignorado: já vem como saida")
    [e] = trace.events(kind="log")
    assert e["level"] == "warn" and "sk-segredo" not in e["summary"]


def test_filters_search_and_after():
    a = trace.record("job", "market começou", job="market")
    trace.record("job", "crypto começou", job="crypto")
    assert [e["job"] for e in trace.events(q="crypto")] == ["crypto"]
    assert [e["job"] for e in trace.events(after=a["id"])] == ["crypto"]


def test_api_traces_incoming_requests_and_hides_secret_bodies(monkeypatch):
    from analyzer.api import app as api

    monkeypatch.setattr(api, "save_secrets", lambda changes: None)
    monkeypatch.setattr(api, "_secrets_status", lambda: {})
    monkeypatch.setattr(api, "setting", lambda key, default=None: {"enabled": True})
    client = TestClient(api.create_app(with_scheduler=False))
    client.get("/api/llm/models?provider=nenhum")
    client.put("/api/secrets", json={"BRAPI_TOKEN": "tok-muito-secreto"})
    client.get("/api/trace")  # não se rastreia
    entrada = trace.events(kind="entrada")
    assert [e["path"] for e in entrada] == ["/api/secrets", "/api/llm/models?provider=nenhum"]
    assert entrada[1]["status"] == 404 and entrada[1]["level"] == "warn"
    assert entrada[0]["detail"]["request_body"] == "<oculto: chaves>"
    assert any(e["summary"] == "chave BRAPI_TOKEN salva" for e in trace.events(kind="config"))
    assert "tok-muito-secreto" not in str(trace.events())
