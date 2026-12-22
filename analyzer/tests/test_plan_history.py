from datetime import UTC, date, datetime

import numpy as np

from analyzer.migrate import MIGRATIONS_DIR
from analyzer.planner import history


def test_market_summary_drops_long_series():
    market = {"selic_now": 0.15, "usdbrl": 5.4, "price_date": date(2026, 12, 21), "history": {"cdi": {}},
              "monthly": [1, 2, 3], "bonds": [{}], "institutions": [{}], "rules": {"ir_fii": 0.0}}
    out = history.market_summary(market)
    assert out["selic_now"] == 0.15 and out["price_date"] == date(2026, 12, 21) and out["rules"] == {"ir_fii": 0.0}
    assert not {"history", "monthly", "bonds", "institutions"} & set(out)


def test_final_base_and_file_name():
    assert history.final_base({"projection": [{"base": 10.0}, {"base": 25.5}]}) == 25.5
    assert history.final_base({"projection": []}) is None and history.final_base({}) is None
    run = {"id": 7, "created_at": datetime(2026, 12, 22, 10, tzinfo=UTC).isoformat()}
    assert history.file_name(run) == "plano-2026-12-22-7.json"


def test_save_encodes_numpy_and_dates(monkeypatch):
    seen = {}

    def fake_fetch_one(sql, params):
        seen["sql"], seen["params"] = sql, params
        return {"id": 3}

    monkeypatch.setattr(history.db, "fetch_one", fake_fetch_one)
    answers = {"profile": "moderado", "horizon_years": 10, "initial": 1000.0, "monthly": 100.0, "ai": False}
    result = {"projection": [{"base": np.float64(1234.5)}], "price_date": date(2026, 12, 21), "n": np.int64(2)}
    assert history.save(answers, result, {"price_date": date(2026, 12, 21)}) == 3
    params = seen["params"]
    assert params[:6] == ("moderado", 10, 1000.0, 100.0, False, 1234.5)
    stored = params[7].obj
    assert stored["price_date"] == "2026-12-21" and stored["n"] == 2 and params[8].obj["price_date"] == "2026-12-21"


def test_update_ignores_unknown_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(history.db, "fetch_one", lambda sql, params: calls.append((sql, params)) or {"id": 1})
    assert history.update(1, {"label": "Meu plano", "result": "x"})
    sql, params = calls[0]
    assert "label = %s" in sql and "result" not in sql and params == ("Meu plano", 1)


def test_migration_links_snapshot_to_run():
    sql = (MIGRATIONS_DIR / "V10__plan_runs.sql").read_text()
    assert "CREATE TABLE plan_runs" in sql and "REFERENCES plan_runs (id) ON DELETE SET NULL" in sql
