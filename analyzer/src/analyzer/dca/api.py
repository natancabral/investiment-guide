"""Rotas /api/exchange-accounts e /api/dca: contas de corretora, planos de compra recorrente e execuções."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from analyzer.dca import engine, exchanges, schedule, store

router = APIRouter(prefix="/api", tags=["dca"])
log = logging.getLogger(__name__)


def _acc(a: dict) -> dict:
    return {**a, "verified_at": a["verified_at"].isoformat() if a.get("verified_at") else None,
            "created_at": a["created_at"].isoformat()}


def _plan(p: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in p.items()}


# ---------------------------------------------------------------- contas

class AccountIn(BaseModel):
    exchange: Literal["binance", "mercado"]
    label: str = Field(min_length=1, max_length=60)
    api_key: str = Field(min_length=8, max_length=300)
    api_secret: str = Field(min_length=8, max_length=300)


@router.get("/exchange-accounts")
def accounts_list() -> list[dict]:
    return [_acc(a) for a in store.accounts()]


@router.post("/exchange-accounts")
def accounts_add(body: AccountIn) -> dict:
    """Guarda a chave no cofre e confere na corretora. Se a conferência falhar, nada fica salvo."""
    account_id = store.add_account(body.exchange, body.label.strip())
    exchanges.save_keys(account_id, body.api_key, body.api_secret)
    try:
        perms = exchanges.verify(account_id)
    except Exception as exc:
        exchanges.forget_keys(account_id)
        store.delete_account(account_id)
        raise HTTPException(400, f"chave não aceita: {exc}") from exc
    return {"id": account_id, "permissions": perms}


@router.post("/exchange-accounts/{account_id}/verify")
def accounts_verify(account_id: int) -> dict:
    try:
        return exchanges.verify(account_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/exchange-accounts/{account_id}")
def accounts_delete(account_id: int) -> dict:
    exchanges.forget_keys(account_id)
    store.delete_account(account_id)  # os planos da conta saem junto (ON DELETE CASCADE)
    return {"ok": True}


# ---------------------------------------------------------------- planos

class PlanIn(BaseModel):
    account_id: int
    symbol: Literal["BTC/BRL", "ETH/BRL"]
    amount_mode: Literal["fixo", "zona"] = "fixo"
    base_amount: float = Field(gt=0, le=1_000_000)
    frequency: Literal["diaria", "semanal", "mensal"]
    day_of_week: int | None = Field(None, ge=0, le=6)
    day_of_month: int | None = Field(None, ge=1, le=28)
    time_of_day: time = time(10, 0)
    mode: Literal["simulacao", "real"] = "simulacao"
    max_per_order: float | None = Field(None, gt=0)
    max_per_month: float | None = Field(None, gt=0)
    catchup_hours: int = Field(48, ge=0, le=24 * 14)
    active: bool = True
    confirm_real: bool = False  # ligar o modo real pede confirmação explícita da tela

    @model_validator(mode="after")
    def _check(self):
        if self.frequency == "semanal" and self.day_of_week is None:
            raise ValueError("escolha o dia da semana")
        if self.frequency == "mensal" and self.day_of_month is None:
            raise ValueError("escolha o dia do mês (1 a 28)")
        if self.mode == "real" and not self.max_per_month:
            raise ValueError("no modo real, informe o teto por mês")
        return self


def _save(body: PlanIn, plan_id: int | None) -> dict:
    if not store.account(body.account_id):
        raise HTTPException(400, "conta da corretora não encontrada")
    before = store.plan(plan_id) if plan_id else None
    if plan_id and not before:
        raise HTTPException(404, "plano não encontrado")
    if body.mode == "real" and (not before or before["mode"] != "real") and not body.confirm_real:
        raise HTTPException(409, "confirme o modo real: a partir dele o app manda ordens de compra de verdade")
    values = body.model_dump(exclude={"confirm_real"})
    nxt = schedule.next_run(values, datetime.now(UTC))
    saved = store.save_plan(values, nxt, plan_id)
    return _plan(store.plan(saved))


@router.get("/dca/plans")
def plans_list() -> list[dict]:
    return [_plan(p) for p in store.plans()]


@router.post("/dca/plans")
def plans_add(body: PlanIn) -> dict:
    return _save(body, None)


@router.put("/dca/plans/{plan_id}")
def plans_update(plan_id: int, body: PlanIn) -> dict:
    return _save(body, plan_id)


@router.delete("/dca/plans/{plan_id}")
def plans_delete(plan_id: int) -> dict:
    store.delete_plan(plan_id)
    return {"ok": True}


@router.get("/dca/preview/{plan_id}")
def plans_preview(plan_id: int) -> dict:
    """Quanto o plano compraria agora e se alguma regra bloquearia (sem gravar nada)."""
    plan = store.plan(plan_id)
    if not plan:
        raise HTTPException(404, "plano não encontrado")
    now = datetime.now(UTC)
    zone = store.zone_for(engine.SIGNAL_SYMBOL[plan["symbol"]])
    spent = store.spent_in_month(plan_id, plan["mode"], schedule.month_start(now))
    out = {"zone": zone, "spent_month": spent, "next_run_at": plan["next_run_at"].isoformat() if plan["next_run_at"] else None}
    try:
        c = exchanges.client(plan["account_id"])
        price, balance, min_cost = c.price(plan["symbol"]), c.balance("BRL"), c.min_cost(plan["symbol"])
    except Exception as exc:
        price = balance = min_cost = None
        out["exchange_error"] = str(exc)
    d = engine.decide(plan, zone, spent, store.paused(), min_cost, balance)
    return {**out, "amount": d.amount, "multiplier": d.multiplier, "blocked": d.status, "message": d.message,
            "price": price, "balance_brl": balance, "min_cost": min_cost}


class RunIn(BaseModel):
    confirm: bool = False


@router.post("/dca/plans/{plan_id}/run")
def plans_run(plan_id: int, body: RunIn) -> dict:
    """Roda o plano agora, fora do horário. No modo real, só com confirm=true."""
    plan = store.plan(plan_id)
    if not plan:
        raise HTTPException(404, "plano não encontrado")
    if plan["mode"] == "real" and not body.confirm:
        raise HTTPException(409, "confirme: esta execução manda uma ordem de compra real")
    try:
        client = exchanges.client(plan["account_id"])
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    exe = engine.run_plan(plan, now, client, now)
    if exe is None:
        raise HTTPException(409, "este plano já rodou neste minuto")
    return exe


@router.get("/dca/executions")
def executions_list(plan_id: int | None = None, limit: int = 200) -> list[dict]:
    return store.executions(plan_id, min(limit, 1000))


@router.get("/dca/problems")
def executions_problems(days: int = 7) -> list[dict]:
    return store.problems(days)


class PauseIn(BaseModel):
    paused: bool


@router.get("/dca/pause")
def pause_get() -> dict:
    return {"paused": store.paused()}


@router.put("/dca/pause")
def pause_set(body: PauseIn) -> dict:
    store.set_paused(body.paused)
    return {"paused": body.paused}
