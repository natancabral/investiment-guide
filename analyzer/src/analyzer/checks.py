"""Testa as APIs externas com as chaves atuais (usado pelo assistente do app)."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from analyzer.config import app_config, llm_model, secret


def _ok(url: str, **kwargs) -> str:
    httpx.get(url, timeout=20, follow_redirects=True, **kwargs).raise_for_status()
    return "respondendo"


def _brapi() -> str:
    token = secret("BRAPI_TOKEN")
    base = app_config()["market"]["brapi_base_url"]
    # PETR4 é liberada sem token; BBAS3 prova que o token funciona
    symbol = "BBAS3" if token else "PETR4"
    _ok(f"{base}/quote/{symbol}", headers={"Authorization": f"Bearer {token}"} if token else {})
    return "token válido" if token else "respondendo (sem token)"


def _claude() -> str | None:
    if not secret("ANTHROPIC_API_KEY"):
        return None
    import anthropic

    anthropic.Anthropic(api_key=secret("ANTHROPIC_API_KEY")).models.retrieve(llm_model("claude"))
    return "chave válida"


def _ollama() -> str:
    from analyzer.llm.providers import OllamaProvider

    provider = OllamaProvider()
    if not provider.available():
        raise RuntimeError(f"Ollama fechado ou modelo {provider.model} não baixado")
    return f"modelo {provider.model} pronto"


def _compatible(name: str) -> str | None:
    if not secret(f"{name.upper()}_API_KEY"):
        return None
    from analyzer.llm.providers import CompatibleProvider

    if not CompatibleProvider(name).available():
        raise RuntimeError("chave recusada ou serviço fora do ar")
    return "chave válida"


CHECKS: dict[str, Callable[[], str | None]] = {
    "Banco Central": lambda: _ok("https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"),
    "Binance (cripto)": lambda: _ok("https://api.binance.com/api/v3/ping"),
    "brapi.dev (B3)": _brapi,
    "Claude": _claude,
    "Ollama": _ollama,
    "OpenAI (ChatGPT)": lambda: _compatible("openai"),
    "OpenRouter": lambda: _compatible("openrouter"),
}


def run_checks() -> list[dict]:
    out = []
    for name, check in CHECKS.items():
        try:
            message = check()
            out.append({"name": name, "ok": message is not None, "skipped": message is None,
                        "message": message or "sem chave (opcional)"})
        except Exception as exc:
            out.append({"name": name, "ok": False, "skipped": False, "message": str(exc)[:200]})
    return out
