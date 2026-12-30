import json
import os

from analyzer import config
from analyzer.llm import providers


def test_compatible_provider_parses_fenced_json(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "teste")
    provider = providers.CompatibleProvider("openrouter", model="x/y")
    answer = {"summary": "Selic mantida", "sentiment": 0.0, "sentiment_label": "neutro", "tickers": [],
              "thesis": "", "horizon": "curto", "rationale": "Juros estáveis.", "relevance": 3}
    monkeypatch.setattr(provider, "_request", lambda *a, **k: {
        "choices": [{"message": {"content": "```json\n" + json.dumps(answer) + "\n```"}}]})
    assert provider.analyze_news("Copom", "fonte", "PETR4 subiu").tickers == ["PETR4"]


def test_fallback_uses_next_provider(monkeypatch):
    class Ok:
        name, model = "ollama", "m"

        def write(self, system, prompt):
            return "ok"

    def build(name):
        if name == "claude":
            raise RuntimeError("sem chave")
        return Ok()

    monkeypatch.setattr(providers, "build_provider", build)
    provider = providers.FallbackProvider(["claude", "ollama"])
    assert provider.write("s", "p") == "ok"
    assert (provider.name, provider.model) == ("ollama", "m")


def test_secrets_saved_privately_and_override_env(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.json")
    monkeypatch.setenv("OPENAI_API_KEY", "do-ambiente")
    config.save_secrets({"OPENAI_API_KEY": " da-tela "})
    assert config.secret("OPENAI_API_KEY") == "da-tela"
    if os.name != "nt":
        assert (tmp_path / "secrets.json").stat().st_mode & 0o777 == 0o600
    config.save_secrets({"OPENAI_API_KEY": None})
    assert config.secret("OPENAI_API_KEY") == "do-ambiente"


def test_plan_queue_follows_digest_until_chosen(monkeypatch):
    saved = {"llm_priority": {"news": ["ollama"], "digest": ["claude", "ollama"]}, "llm_provider": "ollama"}
    monkeypatch.setattr(config, "setting", lambda key, default=None: saved.get(key, default))
    assert config.llm_priority()["plan"] == ["claude", "ollama"]
    assert providers.provider_for("plan").names == ["claude", "ollama"]

    saved["llm_priority"]["plan"] = ["ollama"]
    assert config.llm_priority()["plan"] == ["ollama"]
    assert providers.provider_for("plan").names == ["ollama"]
    assert providers.provider_for("video_long").names == ["claude", "ollama"]


def test_ollama_host_avoids_windows_localhost(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setattr(providers, "app_config", lambda: {"llm": {"ollama": {"base_url": "http://localhost:11434"}}})
    assert providers.ollama_host() == "http://127.0.0.1:11434"
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://[::1]:11434")
    assert providers.ollama_host() == "http://127.0.0.1:11434"
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost.lan:11434")
    assert providers.ollama_host() == "http://localhost.lan:11434"


def test_without_any_ai_nothing_is_configured(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.json")
    for key in providers.CLOUD_KEYS.values():
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(providers.OllamaProvider, "available", lambda self: False)
    assert not providers.any_configured("news")
    monkeypatch.setenv("OPENROUTER_API_KEY", "teste")
    assert providers.configured("openrouter")


def test_enrich_waits_without_ai(monkeypatch):
    from analyzer.nlp import pipeline

    monkeypatch.setattr(pipeline, "any_configured", lambda task: False)
    monkeypatch.setattr(pipeline.db, "fetch_all", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deve ler a fila")))
    assert pipeline.enrich_pending() == 0


def test_api_opens_without_any_ai(monkeypatch, tmp_path):
    """Sem Ollama e sem chave a API sobe e responde: a IA se configura depois, com o app aberto."""
    import time

    from fastapi.testclient import TestClient

    from analyzer.api import app as api

    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.json")
    for key in providers.CLOUD_KEYS.values():
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")  # porta fechada: Ollama fora do ar
    with TestClient(api.create_app(with_scheduler=False)) as client:
        assert client.get("/api/health").status_code == 200
        started = time.monotonic()
        status = client.get("/api/llm/status").json()
        assert time.monotonic() - started < 5
    assert not any(v.get("available") for v in status.values() if isinstance(v, dict))
    assert not providers.any_configured("news")
