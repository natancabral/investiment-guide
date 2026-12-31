"""Configuração: config/app.yaml + .env, com sobrescrita pela tabela settings."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]  # investiment-guide/
CONFIG_DIR = ROOT / "config"

load_dotenv(ROOT / ".env")


@lru_cache
def app_config() -> dict[str, Any]:
    with open(CONFIG_DIR / "app.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache
def sources_config() -> dict[str, Any]:
    with open(CONFIG_DIR / "sources.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


SECRETS_FILE = ROOT / "analyzer" / "data" / "secrets.json"  # fora do git, só o dono lê
SECRET_KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "BRAPI_TOKEN", "PLUGGY_CLIENT_ID",
               "PLUGGY_CLIENT_SECRET")
PROVIDERS = ("ollama", "claude", "openai", "openrouter")
TASKS = ("news", "digest", "plan")


def stored_secrets() -> dict[str, str]:
    try:
        return json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def secret(name: str) -> str | None:
    """Chave salva na tela Configurações; sem ela, vale a do ambiente (.env ou Keychain do app)."""
    return stored_secrets().get(name) or env(name)


def save_secrets(changes: dict[str, str | None]) -> None:
    """Valor vazio ou None apaga a chave salva."""
    values = stored_secrets()
    for name, value in changes.items():
        if name not in SECRET_KEYS:
            raise ValueError(f"chave desconhecida: {name}")
        if value and value.strip():
            values[name] = value.strip()
        else:
            values.pop(name, None)
    SECRETS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SECRETS_FILE.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(values, f)
    tmp.replace(SECRETS_FILE)


def database_url() -> str:
    return env("DATABASE_URL", "postgresql://invest:invest@localhost:25439/invest")  # type: ignore[return-value]


def setting(key: str, default: Any = None) -> Any:
    """Lê um valor da tabela settings (editável pelo dashboard); cai no default se faltar."""
    from analyzer import db

    try:
        row = db.fetch_one("SELECT value FROM settings WHERE key = %s", (key,))
    except Exception:  # banco fora do ar: usa o padrão
        return default
    return row["value"] if row else default


def analysis_interval_minutes() -> int:
    default = int(env("ANALYSIS_INTERVAL_MINUTES") or app_config()["schedule"]["analysis_interval_minutes"])
    return int(setting("analysis_interval_minutes", default))


def collect_interval_minutes() -> int:
    default = int(env("COLLECT_INTERVAL_MINUTES") or app_config()["schedule"]["collect_interval_minutes"])
    return int(setting("collect_interval_minutes", default))


def llm_model(provider: str) -> str | None:
    """Modelo escolhido na tela Config; sem escolha, vale o .env e depois o app.yaml."""
    cfg = app_config()["llm"].get(provider, {})
    env_name = {"ollama": "OLLAMA_MODEL", "claude": "CLAUDE_MODEL"}.get(provider, f"{provider.upper()}_MODEL")
    return setting(f"llm_model_{provider}") or env(env_name) or cfg.get("model")


def llm_provider_name() -> str:
    default = env("LLM_PROVIDER") or app_config()["llm"]["provider"]
    return str(setting("llm_provider", default))


def llm_priority() -> dict[str, list[str]]:
    """Ordem de tentativa das IAs por tarefa. Sem escolha salva, deriva do provedor antigo (llm_provider)."""
    saved = setting("llm_priority")
    mode = llm_provider_name()
    default = {t: [mode] for t in TASKS} if mode != "auto" else {"news": ["ollama"], "digest": ["claude", "ollama"]}
    if not isinstance(saved, dict):
        saved = {}
    # Plano de Ação sem fila própria segue a do resumo diário (era o comportamento antes de existir a escolha).
    plan = [p for p in saved.get("digest") or [] if p in PROVIDERS] or default["digest"]
    default = {**default, "plan": plan}
    return {t: [p for p in saved.get(t) or [] if p in PROVIDERS] or default[t] for t in TASKS}
