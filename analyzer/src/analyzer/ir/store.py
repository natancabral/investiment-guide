"""Perfis (respostas do questionário) e simulações guardadas do módulo IR."""

from __future__ import annotations

import hashlib
import json

from analyzer import db

PROFILE_COLUMNS = "id, year, label, scenario, step, created_at, updated_at"


def _iso(r: dict) -> dict:
    return {**r, **{k: r[k].isoformat() for k in ("created_at", "updated_at") if r.get(k) is not None}}


def answers_hash(answers: dict) -> str:
    return hashlib.sha256(json.dumps(answers, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def list_profiles(year: int | None = None) -> list[dict]:
    if year is None:
        rows = db.fetch_all(f"SELECT {PROFILE_COLUMNS} FROM ir_profiles ORDER BY year DESC, updated_at DESC")
    else:
        rows = db.fetch_all(f"SELECT {PROFILE_COLUMNS} FROM ir_profiles WHERE year = %s ORDER BY updated_at DESC",
                            (year,))
    return [_iso(r) for r in rows]


def get_profile(profile_id: int) -> dict | None:
    row = db.fetch_one("SELECT * FROM ir_profiles WHERE id = %s", (profile_id,))
    return _iso(row) if row else None


def create_profile(year: int, answers: dict, label: str = "", scenario: bool = False, step: int = 0) -> int:
    row = db.fetch_one("INSERT INTO ir_profiles (year, label, scenario, answers, step) VALUES (%s, %s, %s, %s, %s) "
                       "RETURNING id", (year, label, scenario, db.json(answers), step))
    return row["id"]


def update_profile(profile_id: int, fields: dict) -> bool:
    allowed = {k: v for k, v in fields.items() if k in ("label", "scenario", "answers", "step", "year")}
    if not allowed:
        return get_profile(profile_id) is not None
    sets = ", ".join(f"{k} = %s" for k in allowed)
    params = [db.json(v) if k == "answers" else v for k, v in allowed.items()]
    row = db.fetch_one(f"UPDATE ir_profiles SET {sets}, updated_at = now() WHERE id = %s RETURNING id",
                       (*params, profile_id))
    return row is not None


def duplicate_profile(profile_id: int, label: str) -> int | None:
    src = get_profile(profile_id)
    if not src:
        return None
    return create_profile(src["year"], src["answers"], label, True, src["step"])


def delete_profile(profile_id: int) -> bool:
    return db.fetch_one("DELETE FROM ir_profiles WHERE id = %s RETURNING id", (profile_id,)) is not None


def cached_simulation(profile_id: int, a_hash: str, version: str) -> dict | None:
    row = db.fetch_one("SELECT id, created_at, result FROM ir_simulations WHERE profile_id = %s AND answers_hash = %s "
                       "AND rules_version = %s", (profile_id, a_hash, version))
    return {**row["result"], "simulation_id": row["id"], "cached": True} if row else None


def save_simulation(profile_id: int, a_hash: str, version: str, result: dict) -> int:
    row = db.fetch_one(
        "INSERT INTO ir_simulations (profile_id, answers_hash, rules_version, best_model, result) "
        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (profile_id, answers_hash, rules_version) "
        "DO UPDATE SET result = EXCLUDED.result RETURNING id",
        (profile_id, a_hash, version, result["melhor"], db.json(result)))
    return row["id"]


def list_simulations(profile_id: int, limit: int = 30) -> list[dict]:
    rows = db.fetch_all(
        "SELECT id, created_at, rules_version, best_model, result->'simplificada'->>'imposto_devido' AS simplificada, "
        "result->'completa'->>'imposto_devido' AS completa FROM ir_simulations WHERE profile_id = %s "
        "ORDER BY created_at DESC LIMIT %s", (profile_id, limit))
    return [{**r, "created_at": r["created_at"].isoformat(),
             "simplificada": float(r["simplificada"] or 0), "completa": float(r["completa"] or 0)} for r in rows]
