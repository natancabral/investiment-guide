"""Banco das ordens: orders, order_events, broker_connections e a configuração "execution" (tabela settings)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from analyzer import db
from analyzer.config import app_config, setting

SETTINGS_KEY = "execution"


def _row(r: dict | None) -> dict | None:
    if r is None:
        return None
    out = dict(r)
    for k in ("quantity", "filled_qty"):
        if out.get(k) is not None:
            out[k] = Decimal(out[k])
    return out


def to_json(r: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, datetime) else str(v) if isinstance(v, Decimal) else v)
            for k, v in r.items()}


# ---------------------------------------------------------------- configuração

def defaults() -> dict:
    return dict(app_config().get("execution") or {})


def settings() -> dict:
    """Limites e rotas reais: o salvo na tela por cima do app.yaml."""
    saved = setting(SETTINGS_KEY) or {}
    out = defaults()
    out.update({k: v for k, v in saved.items() if v is not None})
    out.setdefault("limits", {"BRL": {"order": 200_000, "day": 500_000}, "USD": {"order": 40_000, "day": 100_000}})
    out.setdefault("allowed_symbols", [])
    out.setdefault("real_routes", [])
    out.setdefault("deposit", {})
    return out


def save_settings(values: dict) -> None:
    db.execute("INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
               (SETTINGS_KEY, db.json(values)))


def paused() -> bool:
    """A pausa geral da compra recorrente vale também para as ordens reais."""
    from analyzer.dca import store as dca_store

    return dca_store.paused()


# ---------------------------------------------------------------- conexões

def connections() -> list[dict]:
    return db.fetch_all("SELECT * FROM broker_connections ORDER BY id")


def connection(conn_id: int) -> dict | None:
    return db.fetch_one("SELECT * FROM broker_connections WHERE id = %s", (conn_id,))


def add_connection(kind: str, label: str, values: dict) -> int:
    return db.fetch_one("INSERT INTO broker_connections (kind, label, settings) VALUES (%s, %s, %s) RETURNING id",
                        (kind, label, db.json(values)))["id"]


def set_check(conn_id: int, check: dict) -> None:
    db.execute("UPDATE broker_connections SET last_check = %s, verified_at = now() WHERE id = %s",
               (db.json(check), conn_id))


def delete_connection(conn_id: int) -> None:
    db.execute("DELETE FROM broker_connections WHERE id = %s", (conn_id,))


# ---------------------------------------------------------------- ordens

def order(order_id: int) -> dict | None:
    return _row(db.fetch_one("SELECT * FROM orders WHERE id = %s", (order_id,)))


def orders(status: list[str] | None = None, limit: int = 300) -> list[dict]:
    if status:
        rows = db.fetch_all("SELECT * FROM orders WHERE status = ANY(%s) ORDER BY id DESC LIMIT %s", (status, limit))
    else:
        rows = db.fetch_all("SELECT * FROM orders ORDER BY id DESC LIMIT %s", (limit,))
    return [_row(r) for r in rows]


FIELDS = ("route", "account_id", "mode", "symbol", "asset_class", "side", "currency", "amount_minor", "quantity",
          "limit_price_minor", "planned_minor", "note", "snapshot_id")


def create(values: dict) -> dict:
    cols = [f for f in FIELDS if f in values]
    row = db.fetch_one(
        f"INSERT INTO orders ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING id",
        [values[c] for c in cols])
    oid = row["id"]
    db.execute("UPDATE orders SET client_order_id = %s WHERE id = %s", (f"ig-o-{oid}", oid))
    event(oid, "criada", {k: str(values[k]) for k in cols})
    return order(oid)


def update_draft(order_id: int, values: dict) -> dict | None:
    """Só rascunho muda. Devolve None se a ordem já saiu do rascunho."""
    cols = [f for f in ("account_id", "mode", "amount_minor", "quantity", "limit_price_minor", "note") if f in values]
    if not cols:
        return order(order_id)
    sets = ", ".join(f"{c} = %s" for c in cols)
    row = db.fetch_one(f"UPDATE orders SET {sets}, updated_at = now() WHERE id = %s AND status = 'rascunho' "
                       "RETURNING id", [values[c] for c in cols] + [order_id])
    if not row:
        return None
    event(order_id, "editada", {c: str(values[c]) for c in cols})
    return order(order_id)


def claim(order_id: int) -> bool:
    """rascunho → enviando numa linha só: dois cliques em Confirmar não mandam duas ordens."""
    row = db.fetch_one("UPDATE orders SET status = 'enviando', confirmed_at = now(), updated_at = now() "
                       "WHERE id = %s AND status = 'rascunho' RETURNING id", (order_id,))
    return bool(row)


def finish(order_id: int, **fields) -> dict:
    cols = list(fields)
    sets = ", ".join(f"{c} = %s" for c in cols)
    db.execute(f"UPDATE orders SET {sets}, updated_at = now() WHERE id = %s", [fields[c] for c in cols] + [order_id])
    return order(order_id)


def mark_recorded(order_id: int, ledger_id: int | None) -> bool:
    """Lança a execução uma vez só (a sincronização e a confirmação podem chegar juntas)."""
    row = db.fetch_one("UPDATE orders SET recorded = true, ledger_id = %s WHERE id = %s AND NOT recorded "
                       "RETURNING id", (ledger_id, order_id))
    return bool(row)


def spent_today(currency: str, exclude_id: int | None = None) -> int:
    """Ordens reais confirmadas hoje (horário de Brasília) que não foram canceladas nem recusadas."""
    row = db.fetch_one(
        "SELECT COALESCE(sum(amount_minor), 0) AS s FROM orders WHERE mode = 'real' AND currency = %s "
        "AND status IN ('enviando', 'enviada', 'parcial', 'executada') AND id <> %s "
        "AND (confirmed_at AT TIME ZONE 'America/Sao_Paulo')::date = (now() AT TIME ZONE 'America/Sao_Paulo')::date",
        (currency, exclude_id or 0))
    return int(row["s"])


def open_for_snapshot(snapshot_id: int) -> set[str]:
    rows = db.fetch_all("SELECT symbol FROM orders WHERE snapshot_id = %s AND status NOT IN ('cancelada', 'rejeitada')",
                        (snapshot_id,))
    return {r["symbol"] for r in rows}


def event(order_id: int, kind: str, detail: dict | None = None) -> None:
    db.execute("INSERT INTO order_events (order_id, kind, detail) VALUES (%s, %s, %s)",
               (order_id, kind, db.json(detail or {})))


def events(order_id: int) -> list[dict]:
    return [to_json(r) for r in db.fetch_all("SELECT * FROM order_events WHERE order_id = %s ORDER BY at, id",
                                             (order_id,))]


def last_close_minor(symbol: str) -> int | None:
    """Último fechamento guardado em quotes (B3), em centavos."""
    from analyzer.execution.money import to_minor

    row = db.fetch_one("SELECT close FROM quotes WHERE symbol = %s AND interval = '1d' ORDER BY ts DESC LIMIT 1",
                       (symbol,))
    return to_minor(row["close"]) if row else None
