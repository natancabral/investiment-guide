"""Histórico do Plano de Ação: cada plano montado fica guardado inteiro na tabela plan_runs."""

from __future__ import annotations

from typing import Any

import numpy as np
from fastapi.encoders import jsonable_encoder

from analyzer import db

NUMPY = {np.generic: lambda v: v.item(), np.ndarray: lambda a: a.tolist()}
LIST_COLUMNS = "id, created_at, profile, horizon_years, initial, monthly, ai, final_base, label, note"


def market_summary(market: dict) -> dict:
    """O cenário do dia em que o plano foi montado (sem as séries longas, que o app baixa de novo)."""
    return {
        "selic_now": market.get("selic_now"),
        "cdi_now": market.get("cdi_now"),
        "usdbrl": market.get("usdbrl"),
        "price_date": market.get("price_date"),
        "contracted": market.get("contracted", {}),
        "focus_ipca": market.get("focus_ipca", {}),
        "focus_selic": market.get("focus_selic", {}),
        "prices": market.get("prices", {}),
        "rules": market.get("rules", {}),
    }


def final_base(result: dict) -> float | None:
    projection = result.get("projection") or []
    return projection[-1].get("base") if projection else None


def file_name(run: dict) -> str:
    return f"plano-{str(run['created_at'])[:10]}-{run['id']}.json"


def _row(r: dict) -> dict:
    out = {**r, "created_at": r["created_at"].isoformat()}
    for k in ("initial", "monthly", "final_base"):
        if out.get(k) is not None:
            out[k] = float(out[k])
    return out


def encode(value: Any) -> Any:
    """Datas viram texto ISO e números do numpy viram números comuns, como na resposta da API."""
    return jsonable_encoder(value, custom_encoder=NUMPY)


def save(answers: dict, result: dict, market: dict) -> int:
    result = encode(result)
    row = db.fetch_one(
        "INSERT INTO plan_runs (profile, horizon_years, initial, monthly, ai, final_base, answers, result, market) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (answers["profile"], answers["horizon_years"], answers.get("initial", 0), answers.get("monthly", 0),
         bool(answers.get("ai")), final_base(result), db.json(encode(answers)), db.json(result),
         db.json(encode(market_summary(market)))))
    return row["id"]


def list_all(limit: int = 200) -> list[dict]:
    rows = db.fetch_all(f"SELECT {LIST_COLUMNS}, (SELECT count(*) FROM plan_snapshots s WHERE s.run_id = r.id) > 0 "
                        "AS is_month_plan FROM plan_runs r ORDER BY created_at DESC LIMIT %s", (limit,))
    return [_row(r) for r in rows]


def get(run_id: int) -> dict | None:
    r = db.fetch_one("SELECT * FROM plan_runs WHERE id = %s", (run_id,))
    return _row(r) if r else None


def update(run_id: int, fields: dict[str, Any]) -> bool:
    fields = {k: v for k, v in fields.items() if k in ("label", "note")}
    if not fields:
        return get(run_id) is not None
    sets = ", ".join(f"{k} = %s" for k in fields)
    row = db.fetch_one(f"UPDATE plan_runs SET {sets} WHERE id = %s RETURNING id", (*fields.values(), run_id))
    return row is not None


def delete(run_id: int) -> bool:
    return db.fetch_one("DELETE FROM plan_runs WHERE id = %s RETURNING id", (run_id,)) is not None
