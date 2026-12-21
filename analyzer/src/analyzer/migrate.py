"""Migrações do banco (db/migrations/V<n>__<descrição>.sql), no lugar do Flyway.

Usa a mesma tabela flyway_schema_history e o mesmo checksum, então bancos criados pelo Flyway
continuam valendo: só os arquivos novos rodam. Cada arquivo roda numa transação própria, junto
com a linha do histórico; um lock consultivo impede dois processos migrando ao mesmo tempo.
"""

from __future__ import annotations

import logging
import re
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

import psycopg

from analyzer.config import ROOT, database_url

log = logging.getLogger(__name__)
MIGRATIONS_DIR = ROOT / "db" / "migrations"
FILE_RE = re.compile(r"^V(\d+(?:[._]\d+)*)__(.+)\.sql$")
LOCK_ID = 0x1A5E_F1A7  # qualquer número fixo; só este módulo usa

HISTORY_DDL = """
CREATE TABLE IF NOT EXISTS flyway_schema_history (
    installed_rank INTEGER NOT NULL CONSTRAINT flyway_schema_history_pk PRIMARY KEY,
    version        VARCHAR(50),
    description    VARCHAR(200) NOT NULL,
    type           VARCHAR(20) NOT NULL,
    script         VARCHAR(1000) NOT NULL,
    checksum       INTEGER,
    installed_by   VARCHAR(100) NOT NULL,
    installed_on   TIMESTAMP NOT NULL DEFAULT now(),
    execution_time INTEGER NOT NULL,
    success        BOOLEAN NOT NULL
);
CREATE INDEX IF NOT EXISTS flyway_schema_history_s_idx ON flyway_schema_history (success);
"""


@dataclass(frozen=True)
class Migration:
    version: str
    description: str
    path: Path

    @property
    def key(self) -> tuple[int, ...]:
        return tuple(int(p) for p in re.split(r"[._]", self.version))

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8").removeprefix("\ufeff")


def checksum(text: str) -> int:
    """CRC32 linha a linha, sem os finais de linha, como o Flyway calcula (inteiro com sinal)."""
    text = text.removeprefix("\ufeff")
    lines = re.split(r"\r\n|\r|\n", text)
    if lines and lines[-1] == "":
        lines.pop()
    crc = 0
    for line in lines:
        crc = zlib.crc32(line.encode("utf-8"), crc)
    return crc - (1 << 32) if crc >= 1 << 31 else crc


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    found = []
    for path in directory.glob("*.sql"):
        m = FILE_RE.match(path.name)
        if not m:
            raise RuntimeError(f"nome de migração inválido: {path.name} (use V<n>__<descrição>.sql)")
        found.append(Migration(m.group(1).replace("_", "."), m.group(2).replace("_", " "), path))
    found.sort(key=lambda mg: mg.key)
    versions = [mg.key for mg in found]
    if len(set(versions)) != len(versions):
        raise RuntimeError("duas migrações com a mesma versão em " + str(directory))
    return found


def pending(migrations: list[Migration], applied: dict[str, int | None]) -> list[Migration]:
    """Confere os já aplicados (arquivo alterado = erro, como no Flyway) e devolve os que faltam."""
    by_version = {mg.version: mg for mg in migrations}
    for version, stored in applied.items():
        mg = by_version.get(version)
        if mg is None:
            raise RuntimeError(f"a versão {version} está no banco mas o arquivo sumiu de {MIGRATIONS_DIR}")
        if stored is not None and stored != checksum(mg.sql):
            raise RuntimeError(f"{mg.path.name} foi alterado depois de aplicado; crie uma migração nova")
    return [mg for mg in migrations if mg.version not in applied]


def migrate(url: str | None = None, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Aplica o que falta. Devolve os arquivos aplicados nesta chamada."""
    migrations = discover(directory)
    done: list[str] = []
    with psycopg.connect(url or database_url(), autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            conn.execute(HISTORY_DDL)
            failed = conn.execute("SELECT script FROM flyway_schema_history WHERE NOT success").fetchall()
            if failed:
                raise RuntimeError(f"migração com falha registrada: {failed[0][0]}; corrija e apague essa linha "
                                   "de flyway_schema_history")
            rows = conn.execute("SELECT version, checksum FROM flyway_schema_history "
                                "WHERE version IS NOT NULL").fetchall()
            user = conn.execute("SELECT current_user").fetchone()[0]
            for mg in pending(migrations, dict(rows)):
                started = time.monotonic()
                with conn.transaction():
                    conn.execute(mg.sql)
                    conn.execute(
                        "INSERT INTO flyway_schema_history (installed_rank, version, description, type, script, "
                        "checksum, installed_by, execution_time, success) "
                        "SELECT coalesce(max(installed_rank), 0) + 1, %s, %s, 'SQL', %s, %s, %s, %s, true "
                        "FROM flyway_schema_history",
                        (mg.version, mg.description, mg.path.name, checksum(mg.sql), user,
                         int((time.monotonic() - started) * 1000)))
                log.info("migração aplicada: %s", mg.path.name)
                done.append(mg.path.name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
    return done
