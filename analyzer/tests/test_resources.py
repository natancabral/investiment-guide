from types import SimpleNamespace

import pytest

from analyzer import resources
from analyzer.llm import providers


@pytest.fixture
def memory(monkeypatch):
    """Memória livre controlada pelo teste; configurações só do app.yaml (sem banco)."""
    state = {"free": 8000.0}
    monkeypatch.setattr(resources, "available_mb", lambda: state["free"])
    monkeypatch.setattr(resources, "setting", lambda key, default=None: default)
    return state


def test_require_keeps_the_reserve(memory):
    memory["free"] = 3000
    resources.require(1000, "x")  # sobra 2000 > 1024
    assert resources.room_for(1976) is True and resources.room_for(1977) is False
    with pytest.raises(resources.LowMemory, match="reservados"):
        resources.require(2500, "o modelo")


def test_unknown_memory_never_blocks(monkeypatch):
    monkeypatch.setattr(resources, "available_mb", lambda: None)
    monkeypatch.setattr(resources, "setting", lambda key, default=None: default)
    resources.require(10**6, "x")
    assert resources.room_for(10**6)


def test_reserve_from_env(monkeypatch, memory):
    monkeypatch.setenv("INVEST_RESERVE_MB", "500")
    assert resources.reserve_mb() == 500


def test_whisper_steps_down_when_memory_is_short(memory):
    memory["free"] = 1024 + 1000
    assert resources.pick_whisper("medium") == "small"
    memory["free"] = 1024 + 300
    assert resources.pick_whisper("small") == "tiny"
    memory["free"] = 1024 + 100
    with pytest.raises(resources.LowMemory):
        resources.pick_whisper("small")


class FakeClient:
    def __init__(self, loaded=(), size_mb=3200):
        self.loaded, self.size, self.calls = loaded, size_mb * resources.MB, []

    def ps(self):
        return SimpleNamespace(models=[SimpleNamespace(model=m) for m in self.loaded])

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="gemma3:4b", size=self.size)])

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(message=SimpleNamespace(content="texto"))


def _ollama(client):
    provider = providers.OllamaProvider.__new__(providers.OllamaProvider)
    provider.model, provider.client = "gemma3:4b", client
    return provider


def test_ollama_limits_context_and_keeps_model_when_there_is_room(memory):
    client = FakeClient()
    assert _ollama(client).write("s", "p") == "texto"
    call = client.calls[0]
    assert call["options"]["num_ctx"] == 4096 and call["keep_alive"] == "5m" and call["model"] == "gemma3:4b"


def test_ollama_refuses_to_load_without_memory(memory):
    memory["free"] = 4000  # 3200 MB + 1024 de reserva não cabe
    client = FakeClient()
    with pytest.raises(resources.LowMemory, match="gemma3:4b"):
        _ollama(client).write("s", "p")
    assert client.calls == []


def test_ollama_already_loaded_needs_no_new_memory_but_unloads_after(memory):
    memory["free"] = 1500  # modelo já carregado; pouca folga: descarrega ao terminar
    client = FakeClient(loaded=("gemma3:4b",))
    _ollama(client).write("s", "p")
    assert client.calls[0]["keep_alive"] == 0


def test_low_memory_falls_back_to_next_ai(monkeypatch, memory):
    memory["free"] = 2000

    class Cloud:
        name, model = "claude", "c"

        def write(self, system, prompt):
            return "da nuvem"

    monkeypatch.setattr(providers, "build_provider", lambda name: _ollama(FakeClient()) if name == "ollama" else Cloud())
    provider = providers.FallbackProvider(["ollama", "claude"])
    assert provider.write("s", "p") == "da nuvem" and provider.name == "claude"
