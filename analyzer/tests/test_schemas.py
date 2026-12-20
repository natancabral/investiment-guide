from analyzer.llm.schemas import NewsAnalysis, tickers_in_text


def _base(**kw):
    d = dict(rationale="x", sentiment_label="negativo", sentiment=-0.5, tickers=[], summary="s", thesis="",
             horizon="curto", relevance=3)
    d.update(kw)
    return d


def test_out_of_range_sentiment_is_clamped():
    assert NewsAnalysis(**_base(sentiment=-2)).sentiment == -1.0
    assert NewsAnalysis(**_base(sentiment=8)).sentiment == 1.0
    assert NewsAnalysis(**_base(relevance=9)).relevance == 5


def test_invalid_tickers_dropped_and_sa_suffix_removed():
    r = NewsAnalysis(**_base(tickers=["petr4.sa", "FOO", "btc", "ITUB4"]))
    assert r.tickers == ["BTC", "ITUB4", "PETR4"]


def test_tickers_in_text():
    assert tickers_in_text("HGLG11 e PETR4 subiram; o bitcoin caiu") == {"HGLG11", "PETR4", "BTC"}
