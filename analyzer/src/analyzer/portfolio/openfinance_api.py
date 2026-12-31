"""Rotas /api/openfinance: conexões da Pluggy e sincronização da carteira (só leitura)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from analyzer.portfolio import openfinance

router = APIRouter(prefix="/api/openfinance", tags=["open finance"])


def _guard(fn, *args):
    try:
        return fn(*args)
    except openfinance.OpenFinanceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("")
def status() -> dict:
    return {"configured": openfinance.configured(), "items": openfinance.items()}


class ItemIn(BaseModel):
    item_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    label: str | None = Field(None, max_length=60)


@router.post("/items")
def item_add(body: ItemIn) -> dict:
    return _guard(openfinance.add_item, body.item_id, body.label)


@router.delete("/items/{item_id}")
def item_delete(item_id: str) -> dict:
    openfinance.remove_item(item_id)
    return {"ok": True}


@router.post("/connect-token")
def connect_token() -> dict:
    """Token de 30 min para abrir o widget da Pluggy (Pluggy Connect)."""
    return {"accessToken": _guard(lambda: openfinance.Pluggy().connect_token())}


@router.post("/sync")
def sync() -> dict:
    return {"positions": _guard(openfinance.sync)}
