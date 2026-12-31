"""O app instalado serve o dashboard pela própria API: a página não pode ficar no cache entre versões."""

from fastapi.testclient import TestClient

from analyzer.api import app as api


def _client(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>v2</html>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(2)")
    monkeypatch.setenv("DASHBOARD_DIR", str(tmp_path))
    return TestClient(api.create_app(with_scheduler=False))


def test_page_is_always_revalidated(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    for path in ("/", "/config", "/index.html"):
        r = client.get(path)
        assert r.status_code == 200 and "v2" in r.text
        assert r.headers["cache-control"] == "no-cache"


def test_hashed_assets_are_cached_for_good(tmp_path, monkeypatch):
    r = _client(tmp_path, monkeypatch).get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]


def test_missing_asset_falls_back_to_page_without_cache(tmp_path, monkeypatch):
    r = _client(tmp_path, monkeypatch).get("/assets/old-version.js")
    assert r.headers["cache-control"] == "no-cache"
