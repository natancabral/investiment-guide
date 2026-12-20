"""Acesso ao Postgres (psycopg 3) e registro de execuções na tabela runs."""

from __future__ import annotations

import atexit
import contextlib
import logging
from collections.abc import Iterator, Sequence
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from analyzer.config import database_url

log = logging.getLogger(__name__)
_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(database_url(), min_size=1, max_size=8, kwargs={"row_factory": dict_row},
                               open=True)
        atexit.register(_pool.close)
    return _pool


def fetch_all(sql: str, params: Sequence[Any] | dict | None = None) -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql: str, params: Sequence[Any] | dict | None = None) -> dict | None:
    with pool().connection() as conn:
        return conn.execute(sql, params).fetchone()


def execute(sql: str, params: Sequence[Any] | dict | None = None) -> None:
    with pool().connection() as conn:
        conn.execute(sql, params)


def execute_many(sql: str, rows: Sequence[Sequence[Any]]) -> int:
    if not rows:
        return 0
    with pool().connection() as conn, conn.cursor() as cur:
        cur.executemany(sql, rows)
    return len(rows)


def json(value: Any) -> Jsonb:
    return Jsonb(value)


class Run:
    """Contexto que grava início, fim, status e contagem de itens de um job."""

    def __init__(self, job: str):
        self.job = job
        self.items = 0
        self.id: int | None = None

    def add(self, n: int) -> None:
        self.items += n


@contextlib.contextmanager
def track(job: str) -> Iterator[Run]:
    run = Run(job)
    # execuções que ficaram "running" por mais de 2 h (processo morto) viram erro
    execute("UPDATE runs SET finished_at = now(), status = 'error', message = 'interrompido antes de terminar' "
            "WHERE status = 'running' AND started_at < now() - interval '2 hours'")
    row = fetch_one("INSERT INTO runs (service, job) VALUES ('analyzer', %s) RETURNING id", (job,))
    run.id = row["id"] if row else None
    try:
        yield run
    except Exception as exc:
        log.exception("job %s falhou", job)
        execute("UPDATE runs SET finished_at = now(), status = 'error', items = %s, message = %s WHERE id = %s",
                (run.items, str(exc)[:2000], run.id))
        raise
    else:
        execute("UPDATE runs SET finished_at = now(), status = 'ok', items = %s WHERE id = %s",
                (run.items, run.id))
