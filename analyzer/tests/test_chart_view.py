import numpy as np
import pandas as pd
import pytest

from analyzer.signals import chart_view


def _series(values):
    idx = pd.bdate_range("2024-01-01", periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


def test_features_reads_uptrend():
    close = _series(np.linspace(50, 100, 400))
    f = chart_view.features(close)
    assert f["tendencia"] == "alta"
    assert f["preco"] == 100
    assert f["preco_vs_media_200_dias"] > 0
    assert f["queda_desde_maxima_12m"] == 0
    assert f["retorno_12m"] > 0


def test_features_reads_downtrend_and_death_cross():
    up, down = np.linspace(50, 100, 300), np.linspace(100, 60, 150)
    f = chart_view.features(_series(np.concatenate([up, down])))
    assert f["tendencia"] == "baixa"
    assert f["queda_desde_maxima_12m"] < -0.3
    assert f["cruzamento_recente"] is None or "morte" in f["cruzamento_recente"]["tipo"]


def test_features_needs_history():
    with pytest.raises(ValueError):
        chart_view.features(_series(np.arange(30)))


def test_parse_normalizes_and_limits():
    text = 'Claro! {"leitura": "Favorável", "titulo": "ok", "a_favor": ["a", "b", "c", "d"], "contra": [], ' \
           '"concordam": true, "resumo": "texto"} fim'
    out = chart_view.parse(text)
    assert out["verdict"] == "favoravel"
    assert out["pros"] == ["a", "b", "c"]
    assert out["agree"] is True


def test_parse_unknown_verdict_is_neutral_and_bad_json_fails():
    assert chart_view.parse('{"leitura": "compre já"}')["verdict"] == "neutro"
    with pytest.raises(ValueError):
        chart_view.parse("sem json aqui")


def test_ask_uses_plan_queue_and_caches(monkeypatch):
    calls = []

    class Fake:
        name, model = "ollama", "gemma3:4b"

        def write(self, system, prompt):
            calls.append(prompt)
            return '{"leitura": "neutro", "titulo": "t", "resumo": "r"}'

    monkeypatch.setattr("analyzer.llm.providers.provider_for", lambda task: calls.append(task) or Fake())
    close = _series(np.linspace(50, 100, 400))
    signal = {"symbol": "X", "zone": "caro", "score": -40, "created_at": "2026-12-20"}
    out = chart_view.ask("X", signal, close)
    assert calls[0] == "plan" and "<modelo>" in calls[1] and "<grafico>" in calls[1]
    assert out["verdict"] == "neutro" and out["zone"] == "caro"
    assert chart_view.cached("X", signal, close) == out
    assert chart_view.cached("X", {**signal, "created_at": "outro"}, close) is None


def test_readable_formats_brazilian_numbers():
    out = chart_view.readable({"preco": 46361.79, "retorno_1m": -0.2136, "rsi_14": 36.3, "tendencia": "baixa"})
    assert out == {"preco": "46.361,79", "retorno_1m": "-21,4%", "rsi_14": "36,3", "tendencia": "baixa"}
