"""Cofre de senhas do sistema (keyring): senhas de e-mail, tokens e chaves de corretora. Nada disso vai para o banco."""

from __future__ import annotations

import keyring
import keyring.errors

SERVICE = "investment-guide"
CHUNK = 1000  # o Credential Manager do Windows recusa segredos com mais de ~1280 caracteres


def store(key: str, value: str) -> None:
    forget(key)
    if len(value) <= CHUNK:
        keyring.set_password(SERVICE, key, value)
        return
    parts = [value[i:i + CHUNK] for i in range(0, len(value), CHUNK)]
    for n, part in enumerate(parts):
        keyring.set_password(SERVICE, f"{key}#{n}", part)
    keyring.set_password(SERVICE, key, f"partes:{len(parts)}")


def _part_names(key: str, head: str | None) -> list[str]:
    return [f"{key}#{n}" for n in range(int(head[7:]))] if head and head.startswith("partes:") else []


def load(key: str) -> str | None:
    head = keyring.get_password(SERVICE, key)
    names = _part_names(key, head)
    return "".join(keyring.get_password(SERVICE, n) or "" for n in names) if names else head


def forget(key: str) -> None:
    for name in [*_part_names(key, keyring.get_password(SERVICE, key)), key]:
        try:
            keyring.delete_password(SERVICE, name)
        except keyring.errors.PasswordDeleteError:
            pass
