from datetime import UTC, datetime, time, timedelta

import pytest

from analyzer.dca import engine, schedule, store

TZ = schedule.TZ


def plan(**kw):
    p = {"id": 7, "account_id": 1, "exchange": "binance", "symbol": "BTC/BRL", "amount_mode": "fixo",
         "base_amount": 200.0, "frequency": "mensal", "day_of_week": None, "day_of_month": 5,
         "time_of_day": time(10, 0), "mode": "simulacao", "max_per_order": None, "max_per_month": None,
         "catchup_hours": 48, "active": True, "next_run_at": None}
    p.update(kw)
    return p


# ---------------------------------------------------------------- agenda

def test_next_run_monthly_rolls_to_next_month():
    after = datetime(2026, 12, 5, 10, 0, tzinfo=TZ)  # no horário exato: o próximo é o do mês seguinte
    assert schedule.next_run(plan(), after) == datetime(2027, 1, 5, 10, 0, tzinfo=TZ)
    assert schedule.next_run(plan(day_of_month=28), datetime(2027, 2, 1, tzinfo=TZ)).day == 28


def test_next_run_weekly_and_daily_in_brasilia_time():
    # 2026-12-23 é quarta (2); segunda = 0
    after = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)  # 12:00 em Brasília
    assert schedule.next_run(plan(frequency="semanal", day_of_week=0), after) == datetime(2026, 12, 28, 10, tzinfo=TZ)
    daily = schedule.next_run(plan(frequency="diaria", time_of_day=time(13, 0)), after)
    assert daily == datetime(2026, 12, 23, 13, tzinfo=TZ)


def test_pending_runs_latest_within_catchup_and_skips_older():
    p = plan(frequency="diaria", next_run_at=datetime(2026, 12, 20, 10, tzinfo=TZ))
    now = datetime(2026, 12, 23, 11, tzinfo=TZ)
    run_at, skip_at, missed = schedule.pending(p, now)
    assert run_at == datetime(2026, 12, 23, 10, tzinfo=TZ)
    assert skip_at == datetime(2026, 12, 20, 10, tzinfo=TZ) and missed == 3


def test_pending_too_late_is_skipped():
    p = plan(next_run_at=datetime(2026, 11, 5, 10, tzinfo=TZ), catchup_hours=24)
    run_at, skip_at, _ = schedule.pending(p, datetime(2026, 11, 8, 10, tzinfo=TZ))
    assert run_at is None and skip_at == datetime(2026, 11, 5, 10, tzinfo=TZ)


def test_pending_not_due():
    p = plan(next_run_at=datetime(2026, 12, 30, 10, tzinfo=TZ))
    assert schedule.pending(p, datetime(2026, 12, 23, tzinfo=TZ)) == (None, None, 0)


# ---------------------------------------------------------------- valor e limites

def test_amount_by_zone_with_cap():
    assert engine.amount_for(plan(amount_mode="zona"), "barato") == (300.0, 1.5)
    assert engine.amount_for(plan(amount_mode="zona"), "caro") == (100.0, 0.5)
    assert engine.amount_for(plan(amount_mode="zona"), None) == (200.0, 1.0)
    assert engine.amount_for(plan(amount_mode="zona", max_per_order=250), "barato") == (250.0, 1.5)
    assert engine.amount_for(plan(), "barato") == (200.0, 1.0)  # fixo ignora a zona


@pytest.mark.parametrize("kw,status", [
    ({"paused": True}, "bloqueada"),
    ({"spent_month": 900.0}, "bloqueada"),
    ({"min_cost": 250.0}, "bloqueada"),
    ({"balance": 150.0}, "sem_saldo"),
    ({}, None),
])
def test_decide(kw, status):
    args = {"zone": None, "spent_month": 0.0, "paused": False, "min_cost": 10.0, "balance": 1000.0, **kw}
    d = engine.decide(plan(max_per_month=1000), **args)
    assert d.status == status


# ---------------------------------------------------------------- execução (banco e corretora falsos)

class FakeClient:
    def __init__(self, fee=None, fail_first=False):
        self.orders = []
        self.fee = fee
        self.fail_first = fail_first

    def price(self, symbol):
        return 500_000.0

    def balance(self, currency):
        return 10_000.0

    def min_cost(self, symbol):
        return 10.0

    def market_buy(self, symbol, cost, coid):
        order = {"id": "X1", "clientOrderId": coid, "filled": cost / 500_000.0, "average": 500_000.0, "fee": self.fee}
        self.orders.append(order)
        if self.fail_first:
            raise TimeoutError("rede caiu depois de enviar")
        return order

    def find_order(self, symbol, coid):
        return next((o for o in self.orders if o["clientOrderId"] == coid), None)


@pytest.fixture
def db(monkeypatch):
    mem = {"exe": {}, "ledger": [], "paused": False}

    def claim(plan_id, at, mode, coid):
        if (plan_id, at) in mem["exe"]:
            return None
        mem["exe"][(plan_id, at)] = {"id": len(mem["exe"]) + 1, "mode": mode}
        return mem["exe"][(plan_id, at)]["id"]

    def finish(exe_id, **fields):
        row = next(r for r in mem["exe"].values() if r["id"] == exe_id)
        row.update(fields)
        return row

    monkeypatch.setattr(store, "claim", claim)
    monkeypatch.setattr(store, "finish", finish)
    monkeypatch.setattr(store, "zone_for", lambda s: "barato")
    monkeypatch.setattr(store, "spent_in_month", lambda *a: 0.0)
    monkeypatch.setattr(store, "paused", lambda: mem["paused"])
    monkeypatch.setattr(store, "add_ledger", lambda row: mem["ledger"].append(row) or len(mem["ledger"]))
    return mem


AT = datetime(2026, 12, 5, 13, 0, tzinfo=UTC)


def test_simulation_sends_no_order(db):
    c = FakeClient()
    exe = engine.run_plan(plan(), AT, c)
    assert exe["status"] == "simulada" and c.orders == [] and db["ledger"] == []


def test_same_schedule_runs_once(db):
    c = FakeClient()
    assert engine.run_plan(plan(mode="real"), AT, c)["status"] == "executada"
    assert engine.run_plan(plan(mode="real"), AT, c) is None
    assert len(c.orders) == 1 and len(db["ledger"]) == 1


def test_real_order_goes_to_ledger_with_fee_in_crypto(db):
    c = FakeClient(fee={"cost": 0.0001, "currency": "BTC"})
    exe = engine.run_plan(plan(mode="real", amount_mode="zona"), AT, c)
    assert exe["status"] == "executada" and exe["amount_brl"] == 300.0
    row = db["ledger"][0]
    assert row["symbol"] == "BTC" and row["asset_class"] == "cripto" and row["kind"] == "compra"
    assert row["quantity"] == pytest.approx(0.0006 - 0.0001)
    assert row["quantity"] * row["price"] + row["fees"] == pytest.approx(300.0)  # custo total preservado


def test_network_error_after_send_is_recovered_by_client_id(db):
    c = FakeClient(fail_first=True)
    exe = engine.run_plan(plan(mode="real"), AT, c)
    assert exe["status"] == "executada" and len(c.orders) == 1


def test_paused_blocks(db):
    db["paused"] = True
    c = FakeClient()
    assert engine.run_plan(plan(mode="real"), AT, c)["status"] == "bloqueada" and c.orders == []


def test_client_order_id_is_stable():
    a = engine.client_order_id(7, datetime(2026, 12, 5, 10, tzinfo=TZ))
    assert a == "ig-7-202612051300" == engine.client_order_id(7, datetime(2026, 12, 5, 13, tzinfo=UTC))


def test_tick_skips_missed_and_advances(monkeypatch, db):
    p = plan(frequency="diaria", next_run_at=datetime(2026, 12, 20, 10, tzinfo=TZ))
    skipped, nexts = [], []
    monkeypatch.setattr(store, "due_plans", lambda now: [p])
    monkeypatch.setattr(store, "skip", lambda *a, **k: skipped.append(a))
    monkeypatch.setattr(store, "set_next_run", lambda pid, at: nexts.append(at))
    now = datetime(2026, 12, 23, 11, tzinfo=TZ)
    assert engine.tick(now, client_for=lambda acc: FakeClient()) == 1
    assert len(skipped) == 1 and nexts == [datetime(2026, 12, 24, 10, tzinfo=TZ)]
    assert now - timedelta(hours=1) in {k[1] for k in db["exe"]}


def test_mercado_bitcoin_order_shape():
    from analyzer.dca.exchanges import MercadoBitcoin

    o = MercadoBitcoin._order({"id": "01H", "externalId": "ig-1", "status": "filled", "filledQty": "0.001",
                               "avgPrice": 500000, "fee": "0.000007"}, "BTC")
    assert o["filled"] == 0.001 and o["average"] == 500000 and o["fee"] == {"cost": 0.000007, "currency": "BTC"}
