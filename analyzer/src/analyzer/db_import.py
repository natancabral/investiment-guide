"""Copia todos os dados de um banco para outro com o mesmo schema (o app trocou o Postgres do Docker pelo embutido).

As duas pontas recebem as migrações antes, então as tabelas são as mesmas. O destino é esvaziado e recebe tudo
por COPY, numa transação só: se algo falhar, ele fica como estava. O banco de origem não é alterado além das
migrações pendentes.
"""

from __future__ import annotations

import logging

import psycopg
from psycopg import sql

from analyzer.migrate import migrate

log = logging.getLogger(__name__)
SKIP = {"flyway_schema_history"}  # cada lado já tem o seu histórico de migrações


def _tables(conn: psycopg.Connection) -> list[str]:
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename").fetchall()
    return [r[0] for r in rows if r[0] not in SKIP]


def _columns(conn: psycopg.Connection, table: str) -> list[str]:
    """Colunas graváveis (sem as geradas), na ordem da tabela."""
    rows = conn.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped "
        "AND attgenerated = '' ORDER BY attnum", (f"public.{table}",)).fetchall()
    return [r[0] for r in rows]


def copy_all(source_url: str, target_url: str) -> dict[str, int]:
    """Devolve as linhas copiadas por tabela."""
    migrate(source_url)
    migrate(target_url)
    copied: dict[str, int] = {}
    with psycopg.connect(source_url) as src, psycopg.connect(target_url) as dst:
        tables = _tables(dst)
        missing = set(tables) - set(_tables(src))
        if missing:
            raise RuntimeError(f"tabelas sem par na origem: {', '.join(sorted(missing))}")
        with dst.transaction():
            # chaves estrangeiras e gatilhos desligados durante a carga: a ordem das tabelas não importa
            dst.execute("SET LOCAL session_replication_role = replica")
            dst.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.SQL(", ").join(map(sql.Identifier, tables))))
            for table in tables:
                cols = sql.SQL(", ").join(map(sql.Identifier, _columns(dst, table)))
                out = sql.SQL("COPY {} ({}) TO STDOUT (FORMAT BINARY)").format(sql.Identifier(table), cols)
                inp = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT BINARY)").format(sql.Identifier(table), cols)
                with src.cursor().copy(out) as reader, dst.cursor().copy(inp) as writer:
                    for chunk in reader:
                        writer.write(chunk)
                copied[table] = dst.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]
            # sequências (serial e identity) continuam de onde a origem parou
            for table, column in dst.execute(
                    "SELECT c.relname, a.attname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind = 'r' AND a.attnum > 0 "
                    "AND pg_get_serial_sequence(quote_ident(c.relname), a.attname) IS NOT NULL").fetchall():
                dst.execute(sql.SQL(
                    "SELECT setval(pg_get_serial_sequence({t}, {c}), coalesce(max({col}), 1), max({col}) IS NOT NULL) "
                    "FROM {tbl}").format(t=sql.Literal(table), c=sql.Literal(column), col=sql.Identifier(column),
                                         tbl=sql.Identifier(table)))
    log.info("dados copiados: %s linhas em %s tabelas", sum(copied.values()), len(copied))
    return copied
