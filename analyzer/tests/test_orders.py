from datetime import date
from decimal import Decimal

import httpx
import pytest

from analyzer.execution import crypto, guard, money, pix, service, store
from analyzer.execution.base import BrokerError, Fill
from analyzer.execution.mt5 import Mt5Broker
from analyzer.execution.paper import PaperBroker
from analyzer.portfolio import openfinance

# ---------------------------------------------------------------- dinheiro e Pix


def test_money_is_integer_and_rounds_once():
    assert money.to_minor("12.345") == 1235
    assert money.to_minor(0.1 + 0.2) == 30  # float passa por str: sem 0.30000000000000004
    assert money.times(3333, Decimal("3")) == 9999
    assert money.fmt(123456) == "R$ 1.234,56" and money.fmt(5, "USD") == "US$ 0,05"
    with pytest.raises(ValueError):
        money.to_minor(1, "XYZ")


def test_pix_crc_matches_central_bank_example():
    # exemplo do manual do BR Code (Banco Central): payload estático sem valor
    body = ("00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR"
            "5913Fulano de Tal6008BRASILIA62070503***6304")
    assert pix.crc16(body) == "1D3D"


def test_pix_code_carries_amount_and_valid_crc():
    code = pix.brcode("chave@corretora.com", 150_000, "Corretora São Paulo S.A.", "São Paulo")
    assert "54071500.00" in code and "5924CORRETORA SAO PAULO S.A" in code and "6009SAO PAULO" in code
    assert code[-4:] == pix.crc16(code[:-4])
    with pytest.raises(ValueError):
        pix.brcode("", 100, "X", "Y")


# ---------------------------------------------------------------- regras


def order(**kw):
    base = {"id": 1, "route": "mt5", "account_id": 3, "mode": "simulacao", "symbol": "ITUB4", "side": "compra",
            "currency": "BRL", "quantity": Decimal(100), "limit_price_minor": 3500, "amount_minor": None,
            "asset_class": "acoes", "client_order_id": "ig-o-1", "status": "rascunho", "snapshot_id": None}
    return {**base, **kw}


CTX = guard.Context(limits={"BRL": {"order": 500_000, "day": 600_000}}, real_routes=["mt5"])


def test_amount_comes_from_quantity_and_limit():
    assert guard.amount_of(order(amount_minor=1)) == 350_000


@pytest.mark.parametrize("kw, ctx, msg", [
    ({"route": "manual"}, CTX, "renda fixa"),
    ({"quantity": Decimal("10.5")}, CTX, "inteira"),
    ({"limit_price_minor": None}, CTX, "preço-limite"),
    ({"account_id": None, "mode": "real"}, CTX, "conta"),
    ({"route": "cripto", "side": "venda", "quantity": None, "limit_price_minor": None, "amount_minor": 100}, CTX,
     "venda de cripto"),
    ({"quantity": Decimal(200)}, CTX, "teto por ordem"),
    ({"mode": "real", "route": "ibkr", "currency": "USD"}, guard.Context(limits={}, real_routes=["mt5"]), "desligado"),
    ({"mode": "real"}, guard.Context(limits=CTX.limits, real_routes=["mt5"], paused=True), "pausa"),
    ({"mode": "real"}, guard.Context(limits=CTX.limits, real_routes=["mt5"], spent_today_minor=300_000), "teto do dia"),
    ({}, guard.Context(limits=CTX.limits, real_routes=[], allowed_symbols=["BOVA11"]), "permitidos"),
])
def test_guard_blocks(kw, ctx, msg):
    assert msg in guard.check(order(**kw), ctx)


def test_guard_lets_simulation_pass_even_with_real_off_and_no_account():
    assert guard.check(order(account_id=None), guard.Context(limits=CTX.limits, real_routes=[])) is None


def test_echo_must_match_what_the_screen_showed():
    o = order()
    assert guard.echo_matches(o, {"symbol": "ITUB4", "side": "compra", "mode": "simulacao", "amount_minor": 350_000})
    assert not guard.echo_matches(o, {"symbol": "ITUB4", "side": "compra", "mode": "real", "amount_minor": 350_000})


# ---------------------------------------------------------------- simulação


def test_paper_fills_inside_limit_and_waits_outside():
    b = PaperBroker("mt5", lambda s: 3400)
    f = b.place(order())
    assert f.status == "executada" and f.avg_price_minor == 3400 and f.filled_qty == 100
    assert PaperBroker("mt5", lambda s: 3600).place(order()).status == "enviada"


def test_paper_crypto_buys_fraction_by_value():
    f = PaperBroker("cripto", lambda s: 50_000_000).place(order(route="cripto", quantity=None, limit_price_minor=None,
                                                                  amount_minor=25_000))
    assert f.filled_qty == Decimal("0.00050000")


# ---------------------------------------------------------------- serviço com banco em memória


class FakeBroker:
    route = "mt5"

    def __init__(self, cash=None, fill=None, fail=None):
        self.cash, self.sent = cash, []
        self.fill = fill or Fill("executada", "T1", Decimal(100), 3400, 120)
        self.fail = fail

    def cash_minor(self, currency):
        return self.cash

    def place(self, o):
        self.sent.append(o["id"])
        if self.fail:
            raise self.fail
        return self.fill

    def refresh(self, o):
        return self.fill

    def cancel(self, o):
        return Fill("cancelada")


@pytest.fixture
def mem(monkeypatch):
    m = {"orders": {}, "events": [], "ledger": [], "purchases": [], "spent": 0,
         "settings": {"limits": CTX.limits, "real_routes": ["mt5"], "allowed_symbols": [], "deposit": {}}}

    def finish(oid, **f):
        m["orders"][oid].update(f)
        return dict(m["orders"][oid])

    def claim(oid):
        if m["orders"][oid]["status"] != "rascunho":
            return False
        m["orders"][oid]["status"] = "enviando"
        return True

    def mark(oid, ledger_id):
        if m["orders"][oid].get("recorded"):
            return False
        m["orders"][oid]["recorded"] = True
        return True

    monkeypatch.setattr(store, "order", lambda oid: dict(m["orders"][oid]) if oid in m["orders"] else None)
    monkeypatch.setattr(store, "settings", lambda: m["settings"])
    monkeypatch.setattr(store, "paused", lambda: False)
    monkeypatch.setattr(store, "spent_today", lambda cur, exclude_id=None: m["spent"])
    monkeypatch.setattr(store, "claim", claim)
    monkeypatch.setattr(store, "finish", finish)
    monkeypatch.setattr(store, "mark_recorded", mark)
    monkeypatch.setattr(store, "event", lambda oid, kind, detail=None: m["events"].append((oid, kind)))
    from analyzer.dca import store as dca_store
    from analyzer.portfolio import purchases

    monkeypatch.setattr(dca_store, "add_ledger", lambda row: m["ledger"].append(row) or len(m["ledger"]))
    monkeypatch.setattr(purchases, "add", lambda rows, source="manual", snapshot_id=None: m["purchases"].extend(rows))
    return m


def put(mem, **kw):
    o = order(**kw)
    mem["orders"][o["id"]] = o
    return o


def echo(o):
    return {"symbol": o["symbol"], "side": o["side"], "mode": o["mode"], "amount_minor": guard.amount_of(o)}


def test_real_order_is_sent_once_and_recorded(mem, monkeypatch):
    b = FakeBroker(cash=1_000_000)
    monkeypatch.setattr(service.registry, "for_order", lambda o: b)
    o = put(mem, mode="real")
    out = service.confirm(1, echo(o))
    assert out["status"] == "executada" and b.sent == [1]
    assert mem["ledger"][0]["symbol"] == "ITUB4" and mem["ledger"][0]["fees"] == 1.2
    assert mem["purchases"][0]["quantity"] == 100.0 and mem["purchases"][0]["price"] == 34.0
    with pytest.raises(service.Blocked):  # segundo clique
        service.confirm(1, echo(o))
    assert b.sent == [1]


def test_simulation_never_touches_portfolio(mem, monkeypatch):
    monkeypatch.setattr(service.registry, "for_order", lambda o: FakeBroker())
    o = put(mem)
    assert service.confirm(1, echo(o))["status"] == "executada"
    assert mem["ledger"] == [] and mem["purchases"] == []


def test_missing_cash_asks_for_deposit_with_pix(mem, monkeypatch):
    b = FakeBroker(cash=50_000)
    monkeypatch.setattr(service.registry, "for_order", lambda o: b)
    mem["settings"]["deposit"] = {"mt5:3": {"pix_key": "12345678000199", "name": "Corretora", "city": "Sao Paulo"}}
    o = put(mem, mode="real")
    with pytest.raises(service.NeedsDeposit) as e:
        service.confirm(1, echo(o))
    assert e.value.missing_minor == 300_000 and "54073000.00" in e.value.deposit["pix_code"]
    assert b.sent == [] and mem["orders"][1]["status"] == "rascunho"


def test_blocked_order_stays_draft(mem, monkeypatch):
    monkeypatch.setattr(service.registry, "for_order", lambda o: FakeBroker())
    o = put(mem, mode="real", quantity=Decimal(200))
    with pytest.raises(service.Blocked, match="teto por ordem"):
        service.confirm(1, echo(o))
    assert mem["orders"][1]["status"] == "rascunho" and (1, "bloqueada") in mem["events"]


def test_broker_error_marks_error_without_recording(mem, monkeypatch):
    monkeypatch.setattr(service.registry, "for_order", lambda o: FakeBroker(cash=10**9, fail=BrokerError("fora do ar")))
    o = put(mem, mode="real")
    out = service.confirm(1, echo(o))
    assert out["status"] == "erro" and "fora do ar" in out["message"] and mem["ledger"] == []


def test_manual_fixed_income_is_recorded_as_bought_outside(mem):
    put(mem, route="manual", symbol="Tesouro IPCA+ 2035", asset_class="ipca", quantity=None, limit_price_minor=None,
        amount_minor=100_000, account_id=None)
    out = service.record_manual(1, Decimal("0.5"), 200_000, 0, date(2026, 12, 30))
    assert out["status"] == "executada" and out["amount_minor"] == 100_000
    assert mem["purchases"][0]["symbol"] == "Tesouro IPCA+ 2035" and mem["ledger"] == []


@pytest.mark.parametrize("item, expect", [
    ({"asset_class": "cripto", "name": "BTC", "amount": 300.0}, ("cripto", "BTC/BRL", 30_000, None)),
    ({"asset_class": "acoes", "name": "BOVA11 (ETF do Ibovespa)", "amount": 1000.0, "price": 120.5, "quantity": 8},
     ("mt5", "BOVA11", 96_400, Decimal(8))),
    ({"asset_class": "ipca", "name": "Tesouro IPCA+ 2035", "amount": 500.0}, ("manual", "Tesouro IPCA+ 2035", 50_000, None)),
    ({"asset_class": "exterior", "name": "VT (ações do mundo todo), em corretora no exterior", "amount": 700.0},
     ("ibkr", "VT", None, None)),
])
def test_plan_items_become_drafts(monkeypatch, mem, item, expect):
    monkeypatch.setattr(service, "default_account", lambda route: None)
    values, why = service.draft_from_item(item, 9)
    assert why is None
    assert (values["route"], values["symbol"], values.get("amount_minor"), values.get("quantity")) == expect
    assert values["planned_minor"] == money.to_minor(item["amount"]) and values["snapshot_id"] == 9


def test_plan_item_too_small_for_one_share_is_skipped(monkeypatch, mem):
    monkeypatch.setattr(service, "default_account", lambda route: None)
    values, why = service.draft_from_item({"asset_class": "fiis", "name": "HGLG11", "amount": 50.0, "price": 160.0,
                                           "quantity": 0}, None)
    assert values is None and "não compra uma unidade" in why


# ---------------------------------------------------------------- adaptadores


def test_crypto_fee_in_coin_moves_to_brl_fees():
    f = crypto.fill_from({"id": 7, "status": "closed", "filled": 0.001, "average": 500_000.0,
                          "fee": {"cost": 0.000001, "currency": "BTC"}}, "BTC/BRL")
    assert f.status == "executada" and f.filled_qty == Decimal("0.000999") and f.fee_minor == 50
    assert money.times(f.avg_price_minor, f.filled_qty) + f.fee_minor == 50_000  # custo total preservado


def test_crypto_recovers_order_after_network_error():
    class C:
        orders = []

        def market_buy(self, symbol, cost, coid):
            self.orders.append({"id": 1, "clientOrderId": coid, "status": "closed", "filled": 0.0002,
                                "average": 500_000.0})
            raise TimeoutError("caiu")

        def find_order(self, symbol, coid):
            return next((o for o in self.orders if o["clientOrderId"] == coid), None)

    f = crypto.CryptoBroker(C()).place(order(route="cripto", symbol="BTC/BRL", amount_minor=10_000, quantity=None))
    assert f.status == "executada" and f.filled_qty == Decimal("0.0002")


def bridge(handler):
    return Mt5Broker("http://ponte", "t" * 20, http=httpx.Client(base_url="http://ponte",
                                                                  transport=httpx.MockTransport(handler)))


def test_mt5_sends_limit_order_with_app_id():
    seen = {}

    def handler(req):
        seen["auth"], seen["body"] = req.headers["authorization"], req.read()
        return httpx.Response(200, json={"ticket": "55", "status": "filled", "filled": "100", "avg_price": "34.98",
                                         "fee": "1.50"})

    f = bridge(handler).place(order())
    assert seen["auth"] == "Bearer " + "t" * 20 and b'"price":"35.00"' in seen["body"] and b"ig-o-1" in seen["body"]
    assert (f.status, f.broker_ref, f.avg_price_minor, f.fee_minor) == ("executada", "55", 3498, 150)


def test_mt5_finds_order_when_the_reply_is_lost():
    def handler(req):
        if req.method == "POST":
            return httpx.Response(502, text="terminal ocupado")
        return httpx.Response(200, json={"ticket": "56", "status": "placed"})

    assert bridge(handler).place(order()).status == "enviada"


def test_mt5_bad_token_has_clear_message():
    with pytest.raises(BrokerError, match="token"):
        bridge(lambda req: httpx.Response(401)).cash_minor("BRL")


# ---------------------------------------------------------------- Open Finance


@pytest.mark.parametrize("inv, cls", [
    ({"type": "FIXED_INCOME", "subtype": "CDB", "name": "CDB Banco X"}, "reserva"),
    ({"type": "FIXED_INCOME", "subtype": "TREASURY", "name": "IPCA+ 2035"}, "renda_fixa_longa"),
    ({"type": "EQUITY", "subtype": "STOCK", "name": "ITAU UNIBANCO", "code": "ITUB4"}, "acoes_brasil"),
    ({"type": "EQUITY", "subtype": "REAL_ESTATE_FUND", "name": "CSHG LOGISTICA", "code": "HGLG11"}, "fiis"),
    ({"type": "SECURITY", "subtype": "PGBL", "name": "Prev Renda Fixa"}, "previdencia"),
    ({"type": "COE", "name": "COE Bolsa EUA"}, "outros"),
])
def test_openfinance_classes(inv, cls):
    assert openfinance.classify(inv) == cls


def test_openfinance_pages_and_skips_inactive():
    calls = []

    def handler(req):
        if req.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "k"})
        calls.append(req.url.params["page"])
        assert req.headers["x-api-key"] == "k"
        page = int(req.url.params["page"])
        rows = [{"name": f"CDB {page}", "type": "FIXED_INCOME", "balance": 1000.0 * page, "status": "ACTIVE"},
                {"name": "antigo", "type": "FIXED_INCOME", "balance": 5, "status": "TOTAL_WITHDRAWAL"}]
        return httpx.Response(200, json={"results": rows, "page": page, "totalPages": 2})

    client = openfinance.Pluggy("id", "secret", http=httpx.Client(base_url="https://api.pluggy.ai",
                                                                   transport=httpx.MockTransport(handler)))
    rows = openfinance.to_rows(client.investments("item"), "Banco X")
    assert calls == ["1", "2"] and [r["value"] for r in rows] == [1000.0, 2000.0]
    assert rows[0]["institution"] == "Banco X" and rows[0]["asset_class"] == "reserva"
