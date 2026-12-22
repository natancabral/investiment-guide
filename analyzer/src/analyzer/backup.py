"""Backup dos dados do app: exporta e importa todas as tabelas, em JSON ou em SQL.

Cobre o que só existe no banco (transcrições, análises, resumos, regras do plano, taxas das
instituições, compras, alertas, configurações…). As chaves de API e senhas de e-mail NÃO estão
no banco (ficam em analyzer/data/secrets.json e no cofre do sistema), então nunca saem num backup.

A importação nunca escreve direto nas tabelas: carrega o arquivo em tabelas temporárias com os
mesmos nomes (pg_temp vem antes de public na busca, então o INSERT sem schema do .sql cai nelas),
e só depois copia para as tabelas reais, na ordem das chaves estrangeiras, numa única transação.
Se algo falha, nada muda.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import psycopg
from psycopg import sql

from analyzer import db
from analyzer.config import ROOT

log = logging.getLogger(__name__)

APP = "investiment-guide"
FORMAT = 1
SKIP = {"flyway_schema_history"}
# dados de mercado: grandes e que o app baixa de novo sozinho
MARKET = ("quotes", "treasury_rates", "macro_series", "fixed_income_offers")
SQL_HEADER = f"-- {APP} backup"
SAFETY_DIR = ROOT / "analyzer" / "data" / "backups"
BATCH = 500  # linhas por INSERT no .sql

Mode = Literal["replace", "merge"]


class BackupError(ValueError):
    """Arquivo inválido ou incompatível; a mensagem vai para a tela."""


# ---------------------------------------------------------------- esquema


def tables(conn: psycopg.Connection) -> list[str]:
    """Tabelas do app em ordem de dependência (pais antes dos filhos)."""
    names = [r["t"] for r in conn.execute(
        "SELECT tablename AS t FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename").fetchall()
        if r["t"] not in SKIP]
    deps: dict[str, set[str]] = {n: set() for n in names}
    for r in conn.execute(
            "SELECT c.conrelid::regclass::text AS child, c.confrelid::regclass::text AS parent FROM pg_constraint c "
            "JOIN pg_namespace n ON n.oid = c.connamespace WHERE c.contype = 'f' AND n.nspname = 'public'"):
        child, parent = r["child"], r["parent"]
        if child in deps and parent in deps and child != parent:
            deps[child].add(parent)
    ordered: list[str] = []
    while deps:
        ready = sorted(n for n, d in deps.items() if not d - set(ordered))
        if not ready:  # ciclo: não há hoje, mas não trava
            ready = sorted(deps)
        for n in ready:
            ordered.append(n)
            deps.pop(n)
    return ordered


def columns(conn: psycopg.Connection, table: str) -> list[str]:
    return [r["attname"] for r in conn.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0 "
        "AND NOT attisdropped AND attgenerated = '' ORDER BY attnum", (f"public.{table}",)).fetchall()]


def schema_version(conn: psycopg.Connection) -> str | None:
    rows = conn.execute("SELECT version FROM flyway_schema_history WHERE version IS NOT NULL AND success").fetchall()
    return max((r["version"] for r in rows), key=_vkey, default=None)


def _vkey(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.split(r"[._]", v))


def _selected(conn: psycopg.Connection, market: bool) -> list[str]:
    return [t for t in tables(conn) if market or t not in MARKET]


# ---------------------------------------------------------------- exportar


def summary() -> dict:
    """Quantas linhas há em cada tabela (para a tela mostrar o que entra no backup)."""
    with db.pool().connection() as conn:
        out = []
        for t in tables(conn):
            n = conn.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(t))).fetchone()["n"]
            out.append({"table": t, "rows": n, "market": t in MARKET})
        return {"schema_version": schema_version(conn), "tables": out}


def export_json(market: bool = True) -> Iterator[str]:
    """Gera o JSON em pedaços: {app, format, schema_version, exported_at, tables: {nome: [linhas]}}."""
    with db.pool().connection() as conn:
        names = _selected(conn, market)
        head = {"app": APP, "format": FORMAT, "schema_version": schema_version(conn),
                "exported_at": datetime.now(UTC).isoformat(timespec="seconds"), "market_data": market}
        yield json.dumps(head, ensure_ascii=False)[:-1] + ', "tables": {'
        for i, t in enumerate(names):
            yield ("," if i else "") + f"\n{json.dumps(t)}: ["
            query = sql.SQL("SELECT row_to_json(t)::text AS j FROM {} t").format(sql.Identifier(t))
            first = True
            for row in conn.cursor().stream(query):
                yield ("" if first else ",") + "\n  " + row["j"]
                first = False
            yield "]"
        yield "\n}}\n"


def export_sql(market: bool = True) -> Iterator[str]:
    """Script SQL com INSERTs. Também roda no psql, num banco já migrado: psql -1 -f backup.sql."""
    with db.pool().connection() as conn:
        names = _selected(conn, market)
        yield (f"{SQL_HEADER}\n-- format: {FORMAT}\n-- schema_version: {schema_version(conn)}\n"
               f"-- exported_at: {datetime.now(UTC).isoformat(timespec='seconds')}\n"
               f"-- tables: {','.join(names)}\n"
               "-- Restaurar num banco já migrado pelo app: psql -1 -f este-arquivo.sql\n"
               "-- (ou em Configurações > Backup, que também mescla com os dados atuais).\n\n"
               "SET client_encoding = 'UTF8';\nSET standard_conforming_strings = on;\n\n")
        for t in names:
            cols = columns(conn, t)
            target = sql.SQL("INSERT INTO {} ({}) VALUES\n").format(
                sql.Identifier(t), sql.SQL(", ").join(map(sql.Identifier, cols))).as_string(conn)
            # o próprio Postgres escreve os literais (quote_nullable), então tipos e escapes saem certos
            row_sql = sql.SQL("SELECT '(' || concat_ws(', ', {}) || ')' AS v FROM {} t").format(
                sql.SQL(", ").join(sql.SQL("quote_nullable(t.{})").format(sql.Identifier(c)) for c in cols),
                sql.Identifier(t))
            yield f"-- {t}\n"
            batch: list[str] = []
            for row in conn.cursor().stream(row_sql):
                batch.append(row["v"])
                if len(batch) >= BATCH:
                    yield target + ",\n".join(batch) + "\nON CONFLICT DO NOTHING;\n"
                    batch = []
            if batch:
                yield target + ",\n".join(batch) + "\nON CONFLICT DO NOTHING;\n"
            yield "\n"
        for t, col in _serials(conn, names):
            yield (sql.SQL("SELECT pg_catalog.setval(pg_get_serial_sequence({}, {}), "
                           "coalesce((SELECT max({}) FROM {}), 1), (SELECT max({}) FROM {}) IS NOT NULL);\n")
                   .format(sql.Literal(t), sql.Literal(col), sql.Identifier(col), sql.Identifier(t),
                           sql.Identifier(col), sql.Identifier(t)).as_string(conn))


def _serials(conn: psycopg.Connection, names: list[str]) -> list[tuple[str, str]]:
    rows = conn.execute(
        "SELECT c.relname, a.attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
        "WHERE n.nspname = 'public' AND pg_get_expr(d.adbin, d.adrelid) LIKE 'nextval(%'").fetchall()
    return [(r["relname"], r["attname"]) for r in rows if r["relname"] in names]


def save_safety_copy() -> Path:
    """Cópia completa antes de uma importação que apaga dados."""
    SAFETY_DIR.mkdir(parents=True, exist_ok=True)
    path = SAFETY_DIR / f"antes-de-importar-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    with path.open("w", encoding="utf-8") as f:
        for chunk in export_json(market=True):
            f.write(chunk)
    return path


# ---------------------------------------------------------------- importar


def parse(content: bytes, filename: str = "") -> tuple[str, dict]:
    """Descobre o formato e lê o cabeçalho. Devolve ("json"|"sql", info)."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BackupError("o arquivo não é texto UTF-8") from exc
    stripped = text.lstrip()
    if stripped.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise BackupError(f"JSON inválido: {exc}") from exc
        if not isinstance(data, dict) or data.get("app") != APP or not isinstance(data.get("tables"), dict):
            raise BackupError("este JSON não é um backup deste app")
        return "json", data
    if stripped.startswith(SQL_HEADER):
        meta = dict(re.findall(r"^-- (\w+): (.*)$", text[:2000], flags=re.M))
        return "sql", {"schema_version": meta.get("schema_version"), "format": int(meta.get("format", 1)),
                       "exported_at": meta.get("exported_at"),
                       "tables": [t for t in meta.get("tables", "").split(",") if t], "script": text}
    raise BackupError(f"formato não reconhecido{f' ({filename})' if filename else ''}: "
                      "use um .json ou .sql exportado por este app")


def import_backup(content: bytes, filename: str = "", mode: Mode = "merge") -> dict:
    kind, data = parse(content, filename)
    if int(data.get("format") or 1) > FORMAT:
        raise BackupError("backup feito por uma versão mais nova do app; atualize o app antes de importar")
    safety = str(save_safety_copy()) if mode == "replace" else None
    with db.pool().connection() as conn, conn.transaction():
        current = schema_version(conn)
        if data.get("schema_version") and current and _vkey(str(data["schema_version"])) > _vkey(current):
            raise BackupError(f"backup do esquema V{data['schema_version']}, mais novo que o deste app "
                              f"(V{current}); atualize o app antes de importar")
        known = tables(conn)
        incoming = list(data["tables"]) if kind == "json" else data["tables"]
        if unknown := [t for t in incoming if t not in known and t not in SKIP]:
            log.warning("backup traz tabelas que não existem mais: %s", unknown)
        present = [t for t in known if t in incoming]
        if not present:
            raise BackupError("o backup não tem nenhuma tabela deste app")
        for t in known:  # staging com o mesmo nome; colunas ausentes num backup antigo pegam o default
            conn.execute(sql.SQL("CREATE TEMP TABLE {} (LIKE public.{} INCLUDING DEFAULTS) ON COMMIT DROP")
                         .format(sql.Identifier(t), sql.Identifier(t)))
        if kind == "json":
            _load_json(conn, data["tables"], present)
        else:
            _load_sql(conn, data["script"])
        result = _apply(conn, present, mode)
        for t, col in _serials(conn, known):
            conn.execute(sql.SQL("SELECT setval(pg_get_serial_sequence({}, {}), coalesce(max({}), 1), "
                                 "max({}) IS NOT NULL) FROM public.{}").format(
                sql.Literal(f"public.{t}"), sql.Literal(col), sql.Identifier(col), sql.Identifier(col),
                sql.Identifier(t)))
    return {"format": kind, "mode": mode, "schema_version": data.get("schema_version"),
            "exported_at": data.get("exported_at"), "safety_copy": safety, "tables": result,
            "inserted": sum(r["inserted"] for r in result), "skipped": sum(r["skipped"] for r in result)}


def _load_json(conn: psycopg.Connection, data: dict, present: list[str]) -> None:
    for t in present:
        rows = data[t]
        if not isinstance(rows, list):
            raise BackupError(f"tabela {t}: esperava uma lista de linhas")
        if not rows:
            continue
        cols = [c for c in columns(conn, t) if any(c in r for r in rows[:50])]
        conn.execute(sql.SQL("INSERT INTO pg_temp.{} ({}) SELECT {} FROM json_populate_recordset(NULL::pg_temp.{}, %s)")
                     .format(sql.Identifier(t), sql.SQL(", ").join(map(sql.Identifier, cols)),
                             sql.SQL(", ").join(map(sql.Identifier, cols)), sql.Identifier(t)),
                     (json.dumps(rows, ensure_ascii=False),))


def _load_sql(conn: psycopg.Connection, script: str) -> None:
    # sem parâmetros o psycopg manda o texto inteiro de uma vez; os INSERTs sem schema caem em pg_temp.
    # setval do fim do arquivo é refeito depois com o máximo real, então não atrapalha.
    try:
        with conn.transaction():
            conn.execute(script)  # type: ignore[arg-type]
    except psycopg.Error as exc:
        raise BackupError(f"erro no SQL do backup: {str(exc).splitlines()[0]}") from exc


def _fk_filters(conn: psycopg.Connection, table: str) -> list[sql.Composable]:
    """Na mescla, linhas cujo pai não existe são puladas em vez de derrubar a importação."""
    out = []
    for r in conn.execute(
            "SELECT array(SELECT attname FROM unnest(c.conkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a "
            "  ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.i) AS child_cols, c.confrelid::regclass::text AS parent, "
            "array(SELECT attname FROM unnest(c.confkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a "
            "  ON a.attrelid = c.confrelid AND a.attnum = k.n ORDER BY k.i) AS parent_cols "
            "FROM pg_constraint c WHERE c.contype = 'f' AND c.conrelid = %s::regclass",
            (f"public.{table}",)).fetchall():
        child_cols, parent, parent_cols = r["child_cols"], r["parent"], r["parent_cols"]
        nulls = sql.SQL(" OR ").join(sql.SQL("s.{} IS NULL").format(sql.Identifier(c)) for c in child_cols)
        match = sql.SQL(" AND ").join(sql.SQL("p.{} = s.{}").format(sql.Identifier(pc), sql.Identifier(cc))
                                       for cc, pc in zip(child_cols, parent_cols, strict=True))
        out.append(sql.SQL("({} OR EXISTS (SELECT 1 FROM public.{} p WHERE {}))").format(
            nulls, sql.Identifier(parent.removeprefix("public.")), match))
    return out


def _apply(conn: psycopg.Connection, present: list[str], mode: Mode) -> list[dict]:
    if mode == "replace":
        conn.execute(sql.SQL("TRUNCATE {} CASCADE").format(
            sql.SQL(", ").join(sql.SQL("public.{}").format(sql.Identifier(t)) for t in present)))
    out = []
    for t in present:
        cols = sql.SQL(", ").join(map(sql.Identifier, columns(conn, t)))
        total = conn.execute(sql.SQL("SELECT count(*) AS n FROM pg_temp.{}").format(sql.Identifier(t))).fetchone()["n"]
        filters = _fk_filters(conn, t) if mode == "merge" else []
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(filters) if filters else sql.SQL("")
        cur = conn.execute(sql.SQL("INSERT INTO public.{} ({}) SELECT {} FROM pg_temp.{} s{} ON CONFLICT DO NOTHING")
                           .format(sql.Identifier(t), cols, cols, sql.Identifier(t), where))
        out.append({"table": t, "rows": total, "inserted": cur.rowcount, "skipped": total - cur.rowcount})
    return out
