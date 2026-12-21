from pathlib import Path

import pytest

from analyzer.migrate import MIGRATIONS_DIR, Migration, checksum, discover, pending

# valores gravados pelo Flyway 10 no banco local antes da troca
FLYWAY = {"1": -2043818239, "2": -811264138, "3": 696057471, "4": 1885297622, "5": 680128524}


def test_checksum_matches_flyway():
    by_version = {mg.version: mg for mg in discover()}
    for version, expected in FLYWAY.items():
        assert checksum(by_version[version].sql) == expected


def test_checksum_ignores_line_endings_and_bom():
    assert checksum("a\nb\n") == checksum("\ufeffa\r\nb") == checksum("a\rb\r\n")


def test_discover_orders_numerically(tmp_path: Path):
    for name in ("V10__ten.sql", "V2__two_words.sql", "V1_1__patch.sql"):
        (tmp_path / name).write_text("select 1;")
    found = discover(tmp_path)
    assert [mg.version for mg in found] == ["1.1", "2", "10"]
    assert found[1].description == "two words"


def test_discover_rejects_bad_names(tmp_path: Path):
    (tmp_path / "init.sql").write_text("")
    with pytest.raises(RuntimeError, match="inválido"):
        discover(tmp_path)


def test_pending_skips_applied_and_validates(tmp_path: Path):
    (tmp_path / "V1__a.sql").write_text("select 1;")
    (tmp_path / "V2__b.sql").write_text("select 2;")
    found = discover(tmp_path)
    assert [mg.version for mg in pending(found, {"1": checksum("select 1;")})] == ["2"]
    with pytest.raises(RuntimeError, match="alterado"):
        pending(found, {"1": 123})
    with pytest.raises(RuntimeError, match="sumiu"):
        pending(found, {"9": None})


def test_repo_migrations_are_valid():
    assert isinstance(discover(MIGRATIONS_DIR)[0], Migration)
