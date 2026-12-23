"""Rotas /api/ir: regras com fonte, perfis do questionário e simulação (com cache por respostas + regras)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from analyzer.ir import engine, mei_occupations, store
from analyzer.ir import rules as ir_rules
from analyzer.ir.schemas import Answers

router = APIRouter(prefix="/api/ir", tags=["ir"])
log = logging.getLogger(__name__)


@router.get("/mei/occupations")
def mei_occupations_list() -> dict:
    """Ocupações permitidas ao MEI (Anexo XI). Na primeira vez, baixa do Portal do Empreendedor."""
    rows = mei_occupations.all_rows()
    if not rows:
        try:
            mei_occupations.update()
        except Exception as exc:
            raise HTTPException(502, f"não foi possível baixar a lista oficial de ocupações do MEI: {exc}") from exc
        rows = mei_occupations.all_rows()
    modified = max((r["page_modified"] for r in rows if r["page_modified"]), default=None)
    return {"occupations": rows, "source_url": mei_occupations.PAGE, "page_modified": modified,
            "fetched_at": min(r["fetched_at"] for r in rows), "total": len(rows)}


@router.post("/mei/occupations/refresh")
def mei_occupations_refresh() -> dict:
    try:
        mei_occupations.update()
    except Exception as exc:
        raise HTTPException(502, f"não foi possível atualizar a lista de ocupações do MEI: {exc}") from exc
    return mei_occupations_list()


def _occupation_check(a: Answers) -> bool | None:
    """A ocupação informada está na lista oficial? None quando não há ocupação ou a lista não carregou."""
    if not a.mei.ativo or not a.mei.ocupacao.strip():
        return None
    try:
        names = [r["occupation"] for r in mei_occupations.all_rows()]
    except Exception as exc:
        log.info("lista de ocupações do MEI indisponível: %s", exc)
        return None
    return mei_occupations.is_allowed(a.mei.ocupacao, names)


@router.get("/rules")
def rules_list(year: int | None = None) -> dict:
    """Regras (todas ou de um ano), com status, fonte, trecho conferido e as mudanças recentes."""
    return {"rules": ir_rules.rows(year), "changes": ir_rules.changes(), "years": ir_rules.YEARS,
            "stale_days": ir_rules.STALE_DAYS}


@router.post("/rules/refresh")
def rules_refresh() -> dict:
    """Confere agora, nas fontes oficiais, as regras numéricas do ano em curso."""
    try:
        changed = ir_rules.refresh(force=True)
    except Exception as exc:
        raise HTTPException(502, f"não foi possível conferir as regras: {exc}") from exc
    return {"changed": changed, **rules_list()}


class ProfileIn(BaseModel):
    year: int = Field(ge=2025, le=2035)
    label: str = Field("", max_length=120)
    scenario: bool = False
    step: int = Field(0, ge=0, le=20)
    answers: dict


class ProfilePatch(BaseModel):
    label: str | None = Field(None, max_length=120)
    scenario: bool | None = None
    step: int | None = Field(None, ge=0, le=20)
    answers: dict | None = None


class DuplicateIn(BaseModel):
    label: str = Field(max_length=120)


def _validated(answers: dict, year: int) -> dict:
    try:
        return Answers.model_validate({**answers, "year": year}).model_dump(mode="json")
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False)) from None


@router.get("/profiles")
def profiles_list(year: int | None = None) -> list[dict]:
    return store.list_profiles(year)


@router.post("/profiles")
def profiles_create(body: ProfileIn) -> dict:
    pid = store.create_profile(body.year, _validated(body.answers, body.year), body.label, body.scenario, body.step)
    return store.get_profile(pid)


def _profile(profile_id: int) -> dict:
    p = store.get_profile(profile_id)
    if not p:
        raise HTTPException(404, "perfil não encontrado")
    return p


@router.get("/profiles/{profile_id}")
def profiles_get(profile_id: int) -> dict:
    return _profile(profile_id)


@router.patch("/profiles/{profile_id}")
def profiles_patch(profile_id: int, body: ProfilePatch) -> dict:
    fields = body.model_dump(exclude_unset=True)
    if "answers" in fields:
        fields["answers"] = _validated(fields["answers"], _profile(profile_id)["year"])
    if not store.update_profile(profile_id, fields):
        raise HTTPException(404, "perfil não encontrado")
    return _profile(profile_id)


@router.post("/profiles/{profile_id}/duplicate")
def profiles_duplicate(profile_id: int, body: DuplicateIn) -> dict:
    pid = store.duplicate_profile(profile_id, body.label)
    if pid is None:
        raise HTTPException(404, "perfil não encontrado")
    return store.get_profile(pid)


@router.delete("/profiles/{profile_id}")
def profiles_delete(profile_id: int) -> dict:
    if not store.delete_profile(profile_id):
        raise HTTPException(404, "perfil não encontrado")
    return {"ok": True}


class SimulateIn(BaseModel):
    profile_id: int | None = None
    answers: dict | None = None   # sem perfil: simula sem guardar (rascunho)
    year: int | None = Field(None, ge=2025, le=2035)


def run(answers: dict, year: int) -> dict:
    a = Answers.model_validate({**answers, "year": year})
    meta = {**ir_rules.load(year), "mei_ocupacao_permitida": _occupation_check(a)}
    return engine.simulate(a, meta["values"], meta)


@router.post("/simulate")
def simulate(body: SimulateIn) -> dict:
    """Simulação simplificada x completa. Com perfil, guarda e reaproveita se respostas e regras não mudaram."""
    if body.profile_id is None:
        if body.answers is None or body.year is None:
            raise HTTPException(422, "informe profile_id, ou answers e year")
        answers = _validated(body.answers, body.year)
        return {**run(answers, body.year), "simulation_id": None, "cached": False}
    p = _profile(body.profile_id)
    meta = ir_rules.load(p["year"])
    a_hash = store.answers_hash(p["answers"])
    if cached := store.cached_simulation(p["id"], a_hash, meta["version"]):
        return cached
    a = Answers.model_validate({**p["answers"], "year": p["year"]})
    result = engine.simulate(a, meta["values"], {**meta, "mei_ocupacao_permitida": _occupation_check(a)})
    sid = store.save_simulation(p["id"], a_hash, meta["version"], result)
    return {**result, "simulation_id": sid, "cached": False}


@router.get("/simulations")
def simulations_list(profile_id: int) -> list[dict]:
    _profile(profile_id)
    return store.list_simulations(profile_id)
