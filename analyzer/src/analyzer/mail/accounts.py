"""Contas de e-mail. Senha de app e token ficam no cofre do sistema (keyring); no banco, só o endereço."""

from __future__ import annotations

import json
import time

import httpx
import keyring

from analyzer import db
from analyzer.config import env

SERVICE = "investment-guide"
CHUNK = 1000  # o Credential Manager do Windows recusa segredos com mais de ~1280 caracteres
SCOPES = "offline_access User.Read Mail.Read Mail.Send"
MS = "https://login.microsoftonline.com/common/oauth2/v2.0"


def list_accounts() -> list[dict]:
    row = db.fetch_one("SELECT value FROM settings WHERE key = 'email_accounts'")
    return row["value"] if row else []


def _save(accounts: list[dict]) -> None:
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES ('email_accounts', %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (db.json(accounts),))


def _store(key: str, value: str) -> None:
    _forget(key)
    if len(value) <= CHUNK:
        keyring.set_password(SERVICE, key, value)
        return
    parts = [value[i:i + CHUNK] for i in range(0, len(value), CHUNK)]
    for n, part in enumerate(parts):
        keyring.set_password(SERVICE, f"{key}#{n}", part)
    keyring.set_password(SERVICE, key, f"partes:{len(parts)}")


def _part_names(key: str, head: str | None) -> list[str]:
    return [f"{key}#{n}" for n in range(int(head[7:]))] if head and head.startswith("partes:") else []


def _load(key: str) -> str | None:
    head = keyring.get_password(SERVICE, key)
    names = _part_names(key, head)
    return "".join(keyring.get_password(SERVICE, n) or "" for n in names) if names else head


def _forget(key: str) -> None:
    for name in [*_part_names(key, keyring.get_password(SERVICE, key)), key]:
        try:
            keyring.delete_password(SERVICE, name)
        except keyring.errors.PasswordDeleteError:
            pass


def add(provider: str, address: str, secret: str) -> None:
    _store(f"{provider}:{address}", secret)
    others = [a for a in list_accounts() if (a["provider"], a["address"]) != (provider, address)]
    _save([*others, {"provider": provider, "address": address}])


def remove(provider: str, address: str) -> None:
    _save([a for a in list_accounts() if (a["provider"], a["address"]) != (provider, address)])
    _forget(f"{provider}:{address}")


def secret(account: dict) -> str:
    value = _load(f"{account['provider']}:{account['address']}")
    if not value:
        raise RuntimeError(f"credencial de {account['address']} não está no cofre de senhas: conecte de novo")
    return value


def _client_id() -> str:
    client_id = env("MS_CLIENT_ID")
    if not client_id:
        raise RuntimeError("informe o Client ID da Microsoft na etapa de chaves")
    return client_id


def outlook_connect(show_code) -> str:
    """Login por código de dispositivo: o usuário autoriza no site da Microsoft."""
    client_id = _client_id()
    start = httpx.post(f"{MS}/devicecode", data={"client_id": client_id, "scope": SCOPES}).json()
    if "device_code" not in start:
        raise RuntimeError(start.get("error_description", "a Microsoft recusou o Client ID"))
    show_code(start["user_code"], start["verification_uri"])
    deadline = time.monotonic() + start["expires_in"]
    interval = start.get("interval", 5)
    while time.monotonic() < deadline:
        time.sleep(interval)
        token = httpx.post(f"{MS}/token", data={
            "client_id": client_id, "device_code": start["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}).json()
        if "access_token" in token:
            me = httpx.get("https://graph.microsoft.com/v1.0/me",
                           headers={"Authorization": f"Bearer {token['access_token']}"}).json()
            address = me.get("mail") or me["userPrincipalName"]
            add("outlook", address, json.dumps({"refresh_token": token["refresh_token"]}))
            return address
        if token.get("error") == "slow_down":
            interval += 5
        elif token.get("error") != "authorization_pending":
            raise RuntimeError(token.get("error_description", "autorização negada"))
    raise RuntimeError("o código expirou antes da autorização")


def outlook_token(account: dict) -> str:
    refresh = json.loads(secret(account))["refresh_token"]
    token = httpx.post(f"{MS}/token", data={"client_id": _client_id(), "grant_type": "refresh_token",
                                            "refresh_token": refresh, "scope": SCOPES}).json()
    if "access_token" not in token:
        raise RuntimeError("a autorização da Microsoft expirou: conecte a conta de novo")
    if token.get("refresh_token"):  # a Microsoft rotaciona o token
        _store(f"outlook:{account['address']}", json.dumps({"refresh_token": token["refresh_token"]}))
    return token["access_token"]
