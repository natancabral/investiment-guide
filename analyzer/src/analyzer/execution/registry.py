"""Escolhe o adaptador de uma ordem: simulação (PaperBroker) ou a corretora de verdade da rota."""

from __future__ import annotations

import json

from analyzer import vault
from analyzer.execution import store
from analyzer.execution.base import Broker, BrokerError
from analyzer.execution.paper import PaperBroker


def token_key(conn_id: int) -> str:
    return f"broker:{conn_id}"


def save_token(conn_id: int, token: str) -> None:
    vault.store(token_key(conn_id), json.dumps({"token": token.strip()}))


def forget_token(conn_id: int) -> None:
    vault.forget(token_key(conn_id))


def _token(conn_id: int) -> str:
    raw = vault.load(token_key(conn_id))
    return json.loads(raw)["token"] if raw else ""


def live(route: str, account_id: int | None) -> Broker:
    if route == "cripto":
        from analyzer.execution.crypto import CryptoBroker

        if not account_id:
            raise BrokerError("escolha a conta de cripto (Ajustes → Corretoras)")
        return CryptoBroker.for_account(account_id)
    conn = store.connection(account_id) if account_id else None
    if not conn or conn["kind"] != route:
        raise BrokerError("conexão da corretora não encontrada (Ajustes → Ordens)")
    cfg = conn["settings"] or {}
    if route == "mt5":
        from analyzer.execution.mt5 import Mt5Broker

        return Mt5Broker(cfg.get("url", ""), _token(conn["id"]))
    if route == "ibkr":
        from analyzer.execution.ibkr import IbkrBroker

        return IbkrBroker(cfg.get("host", "127.0.0.1"), cfg.get("port", 4002), cfg.get("client_id", 17),
                          cfg.get("account"))
    raise BrokerError(f"rota sem envio: {route}")


def _sim_price(route: str, account_id: int | None):
    if route == "cripto":
        from analyzer.execution.crypto import CryptoBroker, public_price_minor

        if account_id:
            try:
                return CryptoBroker.for_account(account_id).price_minor
            except Exception:
                pass
        return public_price_minor
    if route == "mt5":
        return store.last_close_minor
    return lambda symbol: None  # exterior: simula pelo preço-limite


def for_order(order: dict) -> Broker:
    if order["mode"] == "simulacao":
        return PaperBroker(order["route"], _sim_price(order["route"], order.get("account_id")))
    return live(order["route"], order.get("account_id"))
