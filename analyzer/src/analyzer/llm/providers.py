"""Provedores de LLM plugáveis: Ollama (local, padrão) e Claude (API da Anthropic).

Roteamento (tela Configurações): cada tarefa (notícias; resumo diário e vídeos longos) tem uma ordem
de provedores. Se o primeiro falhar ou estiver sem chave, tenta o próximo da lista.
"""

from __future__ import annotations

import json
import logging
from typing import Protocol

import httpx

from analyzer import resources
from analyzer.config import app_config, env, llm_model, llm_priority, secret, setting
from analyzer.llm.schemas import SYSTEM_NEWS, NewsAnalysis, news_prompt, tickers_in_text

log = logging.getLogger(__name__)


def _with_text_tickers(result: NewsAnalysis, title: str, body: str) -> NewsAnalysis:
    merged = set(result.tickers) | tickers_in_text(f"{title} {body}")
    return result.model_copy(update={"tickers": sorted(merged)})


class LLMProvider(Protocol):
    name: str
    model: str

    def analyze_news(self, title: str, source: str, body: str) -> NewsAnalysis: ...

    def write(self, system: str, prompt: str) -> str: ...


def ollama_host() -> str:
    """No Windows, localhost costuma ir para ::1 e a conexão pode ficar pendurada se o Ollama não está no ar."""
    cfg = app_config()["llm"]["ollama"]
    host = env("OLLAMA_BASE_URL") or cfg["base_url"]
    from urllib.parse import urlsplit

    url = urlsplit(host)
    if url.hostname not in ("localhost", "::1"):
        return host  # só troca o nome exato: localhost.algo ou outro servidor ficam como estão
    port = f":{url.port}" if url.port else ""
    return url._replace(netloc=f"127.0.0.1{port}").geturl()


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str | None = None):
        import ollama

        self.model = model or llm_model("ollama")
        self.client = ollama.Client(host=ollama_host())

    def _need_mb(self) -> float:
        """Memória que o modelo vai ocupar ao carregar; zero se já estiver carregado no Ollama."""
        try:
            if any(m.model == self.model for m in self.client.ps().models):
                return 0
            size = next((m.size for m in self.client.list().models if m.model == self.model), None)
        except Exception:
            return 0  # Ollama fora do ar: o erro de conexão aparece na chamada
        return (size or 0) / resources.MB * resources.OLLAMA_OVERHEAD

    def _chat(self, **kwargs):
        """Chamada ao Ollama com contexto limitado, um modelo local por vez e conferindo a RAM antes de carregar."""
        with resources.heavy(f"o modelo {self.model} do Ollama", self._need_mb()):
            # com pouca folga, descarrega o modelo logo depois de responder
            keep = resources.config("ollama_keep_alive") if resources.room_for(resources.reserve_mb()) else 0
            options = {"num_ctx": int(resources.config("ollama_num_ctx")), **kwargs.pop("options", {})}
            return self.client.chat(model=self.model, options=options, keep_alive=keep, **kwargs)

    def analyze_news(self, title: str, source: str, body: str) -> NewsAnalysis:
        last_error: Exception | None = None
        for _ in range(2):  # modelos pequenos às vezes erram o JSON: uma nova tentativa
            resp = self._chat(
                messages=[{"role": "system", "content": SYSTEM_NEWS},
                          {"role": "user", "content": news_prompt(title, source, body, max_chars=6000)}],
                format=NewsAnalysis.model_json_schema(),
                options={"temperature": 0},
            )
            try:
                return _with_text_tickers(NewsAnalysis.model_validate_json(resp.message.content), title, body)
            except ValueError as exc:
                last_error = exc
        raise RuntimeError(f"Ollama devolveu JSON inválido: {last_error}")

    def write(self, system: str, prompt: str) -> str:
        resp = self._chat(messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
        return resp.message.content

    def available(self) -> bool:
        try:
            import ollama

            names = {m.model for m in ollama.Client(host=ollama_host(), timeout=2.0).list().models}
            return self.model in names
        except Exception:
            return False


class ClaudeProvider:
    """Claude via SDK oficial. Notícias: Haiku 5.5 com esforço baixo; resumo diário: Sonnet 5.5."""

    name = "claude"

    def __init__(self, model: str | None = None):
        import anthropic

        cfg = app_config()["llm"]["claude"]
        self.model = model or llm_model("claude")
        # quem escolhe um modelo na tela Configurações usa o mesmo para o resumo
        self.digest_model = model or setting("llm_model_claude") or env("CLAUDE_DIGEST_MODEL") or cfg["digest_model"]
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=secret("ANTHROPIC_API_KEY"))  # sem chave: perfil do `ant auth login`

    def analyze_news(self, title: str, source: str, body: str) -> NewsAnalysis:
        request = {"model": self.model, "max_tokens": 2048, "system": SYSTEM_NEWS, "output_format": NewsAnalysis,
                   "messages": [{"role": "user", "content": news_prompt(title, source, body)}]}
        try:
            response = self.client.messages.parse(**request, output_config={"effort": "low"})
        except self.anthropic.BadRequestError:  # modelo escolhido sem suporte a esforço
            response = self.client.messages.parse(**request)
        if response.stop_reason == "refusal":
            raise RuntimeError(f"Claude recusou a análise ({response.stop_details})")
        if response.parsed_output is None:
            raise RuntimeError(f"resposta sem JSON válido (stop_reason={response.stop_reason})")
        return _with_text_tickers(response.parsed_output, title, body)

    def write(self, system: str, prompt: str) -> str:
        # Sonnet 5.5 com fallback do servidor em caso de recusa (beta server-side-fallback).
        request = {"model": self.digest_model, "max_tokens": 8000, "system": system,
                   "messages": [{"role": "user", "content": prompt}]}
        try:
            response = self.client.beta.messages.create(**request, output_config={"effort": "medium"},
                                                        betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        except self.anthropic.BadRequestError:  # modelo escolhido sem esforço ou fallback
            response = self.client.messages.create(**request)
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude recusou o texto")
        return "".join(b.text for b in response.content if b.type == "text")

    def available(self) -> bool:
        try:
            self.client.models.retrieve(self.model)
            return True
        except Exception:
            return False


COMPATIBLE = {"openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
              "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY")}


class CompatibleProvider:
    """OpenAI (ChatGPT) e OpenRouter, que falam a mesma API de chat."""

    def __init__(self, name: str, model: str | None = None):
        self.name = name
        self.base_url, key_name = COMPATIBLE[name]
        self.key = secret(key_name)
        if not self.key:
            raise RuntimeError(f"sem chave: informe {key_name}")
        self.model = model or llm_model(name)

    def _request(self, method: str, path: str, **kwargs) -> dict:
        r = httpx.request(method, self.base_url + path, headers={"Authorization": f"Bearer {self.key}"},
                          timeout=180, **kwargs)
        if r.is_error:
            raise RuntimeError(f"{self.name}: HTTP {r.status_code} {r.text[:300]}")
        return r.json()

    def _chat(self, system: str, prompt: str, **extra) -> str:
        if not self.model:
            raise RuntimeError(f"escolha o modelo de {self.name} na tela Configurações")
        data = self._request("POST", "/chat/completions", json={
            "model": self.model, **extra,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        return data["choices"][0]["message"]["content"] or ""

    def analyze_news(self, title: str, source: str, body: str) -> NewsAnalysis:
        system = (f"{SYSTEM_NEWS}\nResponda só com um objeto JSON neste formato (JSON Schema): "
                  f"{json.dumps(NewsAnalysis.model_json_schema(), ensure_ascii=False)}")
        last_error: Exception | None = None
        for _ in range(2):
            text = self._chat(system, news_prompt(title, source, body), response_format={"type": "json_object"})
            try:  # alguns modelos embrulham o JSON em ```
                return _with_text_tickers(
                    NewsAnalysis.model_validate_json(text[text.find("{"):text.rfind("}") + 1]), title, body)
            except ValueError as exc:
                last_error = exc
        raise RuntimeError(f"{self.name} devolveu JSON inválido: {last_error}")

    def write(self, system: str, prompt: str) -> str:
        return self._chat(system, prompt)

    def models(self) -> list[str]:
        return sorted(m["id"] for m in self._request("GET", "/models")["data"])

    def available(self) -> bool:
        try:  # a lista do OpenRouter é pública: a chave se confere em /key
            self._request("GET", "/key" if self.name == "openrouter" else "/models")
            return True
        except Exception:
            return False


def list_models(provider: str) -> list[str]:
    if provider == "ollama":
        return sorted(m.model for m in OllamaProvider().client.list().models)
    if provider == "claude":
        return [m.id for m in ClaudeProvider().client.models.list(limit=100)]
    return CompatibleProvider(provider).models()


def build_provider(name: str) -> LLMProvider:
    if name == "ollama":
        return OllamaProvider()
    if name == "claude":
        return ClaudeProvider()
    return CompatibleProvider(name)


class FallbackProvider:
    """Tenta os provedores na ordem; name/model passam a ser os de quem respondeu."""

    def __init__(self, names: list[str]):
        self.names = names
        self.name = names[0]
        self.model = ""
        self.digest_model = ""

    def _first(self, call):
        errors = []
        for name in self.names:
            try:
                provider = build_provider(name)
                result = call(provider)
            except Exception as exc:
                log.warning("IA %s falhou: %s", name, exc)
                errors.append(f"{name}: {exc}")
                continue
            self.name, self.model = provider.name, provider.model
            self.digest_model = getattr(provider, "digest_model", provider.model)
            return result
        raise RuntimeError("nenhuma IA respondeu — " + " | ".join(errors))

    def analyze_news(self, title: str, source: str, body: str) -> NewsAnalysis:
        return self._first(lambda p: p.analyze_news(title, source, body))

    def write(self, system: str, prompt: str) -> str:
        return self._first(lambda p: p.write(system, prompt))


CLOUD_KEYS = {"claude": "ANTHROPIC_API_KEY", **{name: key for name, (_, key) in COMPATIBLE.items()}}


def configured(name: str) -> bool:
    """Sem rede: o Ollama com o modelo baixado, ou a IA na nuvem com a chave salva."""
    if name == "ollama":
        try:
            return OllamaProvider().available()
        except Exception:
            return False
    return bool(secret(CLOUD_KEYS.get(name, "")))


def any_configured(task: str) -> bool:
    """Há alguma IA para a tarefa? Sem nenhuma, os jobs esperam em vez de gastar tentativas."""
    priority = llm_priority()
    return any(configured(n) for n in (priority.get(task) or priority["digest"]))


def provider_for(task: str) -> FallbackProvider:
    """task: news | digest | plan | video_long (vídeos longos usam a fila do resumo)"""
    priority = llm_priority()
    return FallbackProvider(priority.get(task) or priority["digest"])
