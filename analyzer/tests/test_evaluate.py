import pandas as pd

from analyzer.planner import evaluate as ev

DAYS = pd.bdate_range("2021-01-01", periods=1300)
UP = pd.Series([10 + i * 0.01 for i in range(1300)], index=DAYS)
FLAT = pd.Series(100.0, index=DAYS)


def test_parse_accepts_commas_case_and_fractional_code():
    assert ev.parse("petr4, VALE3;itub4f, petr4.SA ,") == ["PETR4", "VALE3", "ITUB4"]


def test_good_numbers_are_worth_studying():
    out = ev.assess("AAAA3", UP, {"pl": 8, "pvp": 1.2, "roe": 0.18, "dy_12m": 0.06}, FLAT)
    assert out["verdict"] == "vale estudar" and out["total"] == 7


def test_very_high_dividend_is_flagged():
    def notes(dy):
        return ev.assess("AAAA3", UP, {"dy_12m": dy, "setor": "x"}, FLAT)["notes"]

    assert any("pode não se repetir" in n for n in notes(0.39))
    assert not any("pode não se repetir" in n for n in notes(0.06))


def test_loss_never_gets_best_verdict():
    out = ev.assess("AAAA3", UP, {"pl": -3, "pvp": 1.2, "roe": 0.18, "dy_12m": 0.06}, FLAT)
    assert out["verdict"] == "com ressalvas" and out["notes"]


def test_short_history_is_not_judged():
    assert ev.assess("AAAA3", UP.tail(100), {"pl": 8}, FLAT)["verdict"] == "dados insuficientes"


def test_invalid_code_does_not_fetch(monkeypatch):
    monkeypatch.setattr(ev, "_history", lambda s: (pd.Series(dtype=float), None))
    assert ev.evaluate(["XX"])[0]["verdict"] == "não encontrado"
