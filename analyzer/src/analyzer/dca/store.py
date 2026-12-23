"""Banco da compra recorrente: contas de corretora, planos e execuções (regras em dca/engine.py)."""

from __future__ import annotations

from datetime import datetime

from analyzer import db

PLAN_FIELDS = ("account_id", "symbol", "amount_mode", "base_amount", "frequency", "day_of_week", "day_of_month",
               "time_of_day", "mode", "max_per_order", "max_per_month", "catchup_hours", "active")
_NUM = ("base_amount", "max_per_order", "max_per_month", "multiplier", "amount_brl", "filled_qty", "avg_price", "fee")


def _clean(r: dict | None) -> dict | None:
    if r is None:
        return None
    out = dict(r)
    for k in _NUM:
        if out.get(k) is not None:
            out[k] = float(out[k])
    return out


def _iso(r: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}


# ---------------------------------------------------------------- contas

def accounts() -> list[dict]:
    return db.fetch_all("SELECT * FROM exchange_accounts ORDER BY id")


def account(account_id: int) -> dict | None:
    return db.fetch_one("SELECT * FROM exchange_accounts WHERE id = %s", (account_id,))


def add_account(exchange: str, label: str) -> int:
    return db.fetch_one("INSERT INTO exchange_accounts (exchange, label) VALUES (%s, %s) RETURNING id",
                        (exchange, label))["id"]


def set_permissions(account_id: int, permissions: dict) -> None:
    db.execute("UPDATE exchange_accounts SET permissions = %s, verified_at = now() WHERE id = %s",
               (db.json(permissions), account_id))


def delete_account(account_id: int) -> None:
    db.execute("DELETE FROM exchange_accounts WHERE id = %s", (account_id,))


# ---------------------------------------------------------------- planos

_PLAN_SQL = ("SELECT p.*, a.exchange, a.label AS account_label FROM dca_plans p "
             "JOIN exchange_accounts a ON a.id = p.account_id")


def plans() -> list[dict]:
    return [_clean(r) for r in db.fetch_all(_PLAN_SQL + " ORDER BY p.id")]


def plan(plan_id: int) -> dict | None:
    return _clean(db.fetch_one(_PLAN_SQL + " WHERE p.id = %s", (plan_id,)))


def due_plans(now: datetime) -> list[dict]:
    return [_clean(r) for r in db.fetch_all(_PLAN_SQL + " WHERE p.active AND p.next_run_at <= %s ORDER BY p.next_run_at",
                                            (now,))]


def save_plan(values: dict, next_run_at: datetime, plan_id: int | None = None) -> int:
    cols = [c for c in PLAN_FIELDS if c in values]
    params = [values[c] for c in cols]
    if plan_id is None:
        sql = (f"INSERT INTO dca_plans ({', '.join(cols)}, next_run_at) VALUES ({', '.join(['%s'] * len(cols))}, %s) "
               "RETURNING id")
        return db.fetch_one(sql, [*params, next_run_at])["id"]
    sets = ", ".join(f"{c} = %s" for c in cols)
    db.execute(f"UPDATE dca_plans SET {sets}, next_run_at = %s, updated_at = now() WHERE id = %s",
               [*params, next_run_at, plan_id])
    return plan_id


def set_next_run(plan_id: int, at: datetime) -> None:
    db.execute("UPDATE dca_plans SET next_run_at = %s WHERE id = %s", (at, plan_id))


def delete_plan(plan_id: int) -> None:
    db.execute("DELETE FROM dca_plans WHERE id = %s", (plan_id,))


# ---------------------------------------------------------------- execuções

def claim(plan_id: int, scheduled_for: datetime, mode: str, client_order_id: str) -> int | None:
    """Reserva o horário. None se ele já foi tratado (outro processo, ou o mesmo horário rodado de novo)."""
    row = db.fetch_one(
        "INSERT INTO dca_executions (plan_id, scheduled_for, mode, status, client_order_id) "
        "VALUES (%s, %s, %s, 'enviada', %s) ON CONFLICT DO NOTHING RETURNING id",
        (plan_id, scheduled_for, mode, client_order_id))
    return row["id"] if row else None


def finish(exe_id: int, **fields) -> dict:
    cols = list(fields)
    row = db.fetch_one(f"UPDATE dca_executions SET {', '.join(f'{c} = %s' for c in cols)}, executed_at = now() "
                       "WHERE id = %s RETURNING *", [*fields.values(), exe_id])
    return _iso(_clean(row))


def skip(plan_id: int, scheduled_for: datetime, mode: str, message: str, status: str = "pulada") -> None:
    db.execute("INSERT INTO dca_executions (plan_id, scheduled_for, mode, status, message) "
               "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING", (plan_id, scheduled_for, mode, status, message))


def spent_in_month(plan_id: int, mode: str, since: datetime) -> float:
    row = db.fetch_one("SELECT coalesce(sum(amount_brl), 0) AS s FROM dca_executions WHERE plan_id = %s AND mode = %s "
                       "AND status IN ('executada', 'enviada', 'simulada') AND scheduled_for >= %s",
                       (plan_id, mode, since))
    return float(row["s"])


def executions(plan_id: int | None = None, limit: int = 200) -> list[dict]:
    rows = db.fetch_all("SELECT e.*, p.symbol FROM dca_executions e JOIN dca_plans p ON p.id = e.plan_id "
                        "WHERE (%s::bigint IS NULL OR e.plan_id = %s) ORDER BY e.scheduled_for DESC, e.id DESC LIMIT %s",
                        (plan_id, plan_id, limit))
    return [_iso(_clean(r)) for r in rows]


def problems(days: int = 7) -> list[dict]:
    """Execuções que pedem atenção (para o aviso do Início)."""
    rows = db.fetch_all("SELECT e.*, p.symbol FROM dca_executions e JOIN dca_plans p ON p.id = e.plan_id "
                        "WHERE e.status IN ('sem_saldo', 'bloqueada', 'erro', 'enviada') "
                        "AND e.executed_at > now() - make_interval(days => %s) ORDER BY e.executed_at DESC", (days,))
    return [_iso(_clean(r)) for r in rows]


# ---------------------------------------------------------------- apoio

def paused() -> bool:
    row = db.fetch_one("SELECT value FROM settings WHERE key = 'dca_paused'")
    return bool(row and row["value"])


def set_paused(value: bool) -> None:
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES ('dca_paused', %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (db.json(value),))


def zone_for(signal_symbol: str) -> str | None:
    row = db.fetch_one("SELECT zone FROM signals WHERE symbol = %s ORDER BY created_at DESC LIMIT 1", (signal_symbol,))
    return row["zone"] if row else None


def add_ledger(row: dict) -> int:
    return db.fetch_one(
        "INSERT INTO ledger (date, symbol, kind, quantity, price, fees, asset_class, broker, source, origin) "
        "VALUES (%(date)s, %(symbol)s, %(kind)s, %(quantity)s, %(price)s, %(fees)s, %(asset_class)s, %(broker)s, "
        "%(source)s, %(origin)s) RETURNING id", row)["id"]
