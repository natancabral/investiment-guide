import pytest

from analyzer.backup import APP, SQL_HEADER, BackupError, parse


def test_parse_json():
    kind, data = parse(b'\xef\xbb\xbf{"app": "%s", "format": 1, "schema_version": "9", "tables": {"settings": []}}' % APP.encode())
    assert kind == "json" and data["schema_version"] == "9"


def test_parse_sql_header():
    text = f"{SQL_HEADER}\n-- format: 1\n-- schema_version: 9\n-- tables: sources,articles\n\nINSERT INTO x VALUES (1);\n"
    kind, data = parse(text.encode())
    assert kind == "sql" and data["tables"] == ["sources", "articles"] and data["schema_version"] == "9"


@pytest.mark.parametrize("content", [b'{"app": "outro", "tables": {}}', b"DROP TABLE articles;", b"{nao json", b"\xff\xfe"])
def test_parse_rejects_foreign_files(content):
    with pytest.raises(BackupError):
        parse(content, "x")
