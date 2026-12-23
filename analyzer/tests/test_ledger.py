from datetime import date

import pandas as pd
import pytest

from analyzer.portfolio import ledger as lg

NEG = [
    ["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição", "Código de Negociação",
     "Quantidade", "Preço", "Valor"],
    ["02/01/2025", "Compra", "Mercado à Vista", "-", "XP INVESTIMENTOS CCTVM S/A", "PETR4", "100", "30,00", "3.000,00"],
    ["10/02/2025", "Compra", "Mercado Fracionário", "-", "XP INVESTIMENTOS CCTVM S/A", "PETR4F", "50", "36,00", "1.800,00"],
    ["15/03/2025", "Venda", "Mercado à Vista", "-", "XP INVESTIMENTOS CCTVM S/A", "PETR4", "60", "40,00", "2.400,00"],
    ["15/03/2025", "Compra", "Opção de Compra", "-", "XP INVESTIMENTOS CCTVM S/A", "PETRC400", "100", "1,00", "100,00"],
    ["20/03/2025", "Compra", "Mercado à Vista", "-", "XP INVESTIMENTOS CCTVM S/A", "ITSA9", "10", "8,00", "80,00"],
]

MOV = [
    ["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"],
    ["Credito", "06/01/2025", "Transferência - Liquidação", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "100", "30", "3000"],
    ["Credito", "01/04/2025", "Desdobro", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "90", "", ""],
    ["Credito", "20/05/2025", "Dividendo", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "180", "0,5", "90"],
    ["Credito", "20/05/2025", "Juros Sobre Capital Próprio", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "180", "0,1", "15,30"],
    ["Debito", "02/06/2025", "Fração em Ativos", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "0,5", "", ""],
    ["Credito", "20/06/2025", "Leilão de Fração", "PETR4 - PETROLEO BRASILEIRO", "XP INVESTIMENTOS", "0,5", "", "10"],
    ["Credito", "05/01/2025", "Juros", "Tesouro Selic 2029", "XP INVESTIMENTOS", "1", "", "50"],
]


def _class(movs):
    return [{**m, "asset_class": "acoes_brasil", "fees": 0, "id": i} for i, m in enumerate(movs, 1)]


def test_negociacao_reads_trades_fractional_and_receipts():
    out = lg.interpret(NEG)
    assert out["format"] == "negociacao"
    assert [(m["symbol"], m["kind"], m["quantity"]) for m in out["movs"]] == [
        ("PETR4", "compra", 100), ("PETR4", "compra", 50), ("PETR4", "venda", 60), ("ITSA3", "compra", 10)]
    assert out["movs"][0]["date"] == date(2025, 1, 2) and out["movs"][0]["price"] == 30.0
    assert sum(out["ignored"].values()) == 1  # a opção


def test_movimentacao_settlement_goes_back_two_trading_days():
    out = lg.interpret(MOV)
    assert out["format"] == "movimentacao"
    buy = out["movs"][0]
    assert buy["kind"] == "compra" and buy["date"] == date(2025, 1, 2)  # 06/01 (seg) − 2 pregões = 02/01 (qui)
    assert [i["kind"] for i in out["income"]] == ["dividendo", "jcp"] and out["income"][1]["value"] == 15.30
    frac = next(m for m in out["movs"] if m["origin"].startswith("B3 movimentação (fração"))
    assert frac["price"] == pytest.approx(20.0)  # R$ 10 do leilão ÷ 0,5
    assert any("Tesouro" in k for k in out["ignored"])


def test_trading_calendar_skips_carnival():
    # Carnaval 2025: 03 e 04/03. Liquidação na quinta 06/03 -> negócio na sexta 28/02
    assert lg.trading_days_before(date(2025, 3, 6), 2) == date(2025, 2, 28)
    assert lg.settlement_lag(date(2019, 5, 28)) == 3 and lg.settlement_lag(date(2019, 5, 29)) == 2


def test_split_event_becomes_factor_and_scales_position():
    parsed = lg.interpret(MOV)
    splits, problems = lg.resolve_events(parsed["movs"], parsed["events"], [])
    assert not problems and splits[0]["kind"] == "desdobramento" and splits[0]["quantity"] == pytest.approx(1.9)
    pos = lg.positions(_class(parsed["movs"] + splits))["positions"][0]
    assert pos["quantity"] == pytest.approx(189.5)  # 100 × 1,9 − 0,5 de fração
    assert pos["cost"] == pytest.approx(3000 - 0.5 * 3000 / 190, abs=0.01)


def test_average_price_and_realized_result():
    movs = _class(lg.interpret(NEG)["movs"])
    movs[0]["fees"] = 6.0
    pos = {p["symbol"]: p for p in lg.positions(movs)["positions"]}
    petr = pos["PETR4"]
    avg = (3000 + 6 + 1800) / 150
    assert petr["quantity"] == 90 and petr["average_price"] == pytest.approx(avg, abs=1e-3)
    assert petr["realized"] == pytest.approx(60 * 40 - 60 * avg, abs=0.01)


def test_incorporation_moves_cost_to_new_ticker():
    rows = _class([
        {"symbol": "AAAA3", "date": date(2025, 1, 2), "kind": "compra", "quantity": 100, "price": 10.0},
        {"symbol": "AAAA3", "date": date(2025, 6, 2), "kind": "incorporacao_saida", "quantity": 100, "price": 0},
        {"symbol": "BBBB3", "date": date(2025, 6, 2), "kind": "incorporacao_entrada", "quantity": 50, "price": 0},
    ])
    pos = {p["symbol"]: p for p in lg.positions(rows)["positions"]}
    assert pos["AAAA3"]["quantity"] == 0 and pos["BBBB3"]["cost"] == 1000 and pos["BBBB3"]["average_price"] == 20


def test_sell_without_position_warns():
    rows = _class([{"symbol": "VALE3", "date": date(2025, 1, 2), "kind": "venda", "quantity": 10, "price": 60.0}])
    assert lg.positions(rows)["warnings"]


def test_dedup_same_file_twice_and_both_statements():
    neg = [{**m, "id": None} for m in lg.interpret(NEG)["movs"]]
    existing = [{**m, "id": i} for i, m in enumerate(neg, 1)]
    new, replaced = lg.dedup(neg, existing)
    assert new == [] and replaced == []
    mov = lg.interpret(MOV)["movs"]
    new, _ = lg.dedup(mov, existing)
    assert not any(m["kind"] == "compra" and m["symbol"] == "PETR4" and m["date"] == date(2025, 1, 2) for m in new)


def test_dedup_keeps_two_equal_real_trades_and_replaces_manual():
    t = {"symbol": "BBAS3", "date": date(2025, 2, 3), "kind": "compra", "quantity": 10, "price": 27.0, "source": "b3_negociacao"}
    new, _ = lg.dedup([t, dict(t)], [{**t, "id": 1}])
    assert len(new) == 1
    manual = {**t, "source": "manual", "id": 9}
    new, replaced = lg.dedup([t], [manual])
    assert len(new) == 1 and replaced == [9]


def test_asset_class():
    assert lg.asset_class("HGLG11", "fii") == "fiis" and lg.asset_class("IVVB11", "etf") == "exterior"
    assert lg.asset_class("AAPL34", None) == "exterior" and lg.asset_class("B5P211", "etf") == "renda_fixa_longa"
    assert lg.asset_class("BOVA11", "etf") == "acoes_brasil" and lg.asset_class("PETR4", "acao") == "acoes_brasil"


def test_missing_splits_from_yahoo():
    rows = _class([{"symbol": "WEGE3", "date": date(2020, 1, 2), "kind": "compra", "quantity": 100, "price": 40.0}])
    extra = lg.missing_splits(rows, {"WEGE3": [(date(2019, 1, 1), 2.0), (date(2021, 4, 1), 2.0)]})
    assert len(extra) == 1 and extra[0]["kind"] == "desdobramento" and extra[0]["date"] == date(2021, 4, 1)
    assert lg.missing_splits(rows + _class(extra), {"WEGE3": [(date(2021, 4, 1), 2.0)]}) == []


def test_equity_uses_adjusted_quantity_after_split():
    rows = _class([
        {"symbol": "WEGE3", "date": date(2025, 1, 2), "kind": "compra", "quantity": 100, "price": 40.0},
        {"symbol": "WEGE3", "date": date(2025, 1, 6), "kind": "desdobramento", "quantity": 2, "price": 0},
    ])
    # preço ajustado (como o Yahoo): antes do desdobro já aparece dividido por 2
    closes = {"WEGE3": pd.Series([20.0, 20.0, 21.0], index=pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06"]))}
    pts = {p["date"]: p for p in lg.equity_series(rows, closes)["points"]}
    assert pts["2025-01-02"]["value"] == 4000 and pts["2025-01-06"]["value"] == 4200
    assert pts["2025-01-06"]["invested"] == 4000


def test_small_ratio_from_yahoo_is_bonus():
    rows = _class([{"symbol": "ITUB4", "date": date(2025, 2, 3), "kind": "compra", "quantity": 100, "price": 31.5}])
    extra = lg.missing_splits(rows, {"ITUB4": [(date(2025, 3, 18), 1.1)]})
    assert extra[0]["kind"] == "bonificacao" and extra[0]["quantity"] == pytest.approx(10)
    assert lg.positions(rows + _class(extra))["positions"][0]["average_price"] == pytest.approx(3150 / 110, abs=1e-4)
