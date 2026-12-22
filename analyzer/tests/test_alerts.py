from analyzer.planner import alerts as al

FII = {"BTLG11": {"symbol": "BTLG11", "price": 94.5, "dy_12m": 0.0962, "pvp": 0.89, "premium": 0.025,
                  "reference": "NTN-B longa (juro real)"}}
BONDS = {"Tesouro IPCA+ 2045": {"bond": "Tesouro IPCA+ 2045", "buy_rate": 7.1, "date": "2026-12-18"}}


def alert(i, symbol, kind, rule, t, last=None):
    return {"id": i, "symbol": symbol, "kind": kind, "rule": rule, "threshold": t, "last_state": last}


def test_rules():
    assert al.evaluate(alert(1, "BTLG11", "fii", "bazin", 0.06), FII, BONDS)["ok"]
    assert not al.evaluate(alert(1, "BTLG11", "fii", "bazin", 0.10), FII, BONDS)["ok"]
    assert al.evaluate(alert(2, "BTLG11", "fii", "pvp_max", 0.9), FII, BONDS)["ok"]
    assert not al.evaluate(alert(3, "BTLG11", "fii", "premium_min", 0.03), FII, BONDS)["ok"]
    r = al.evaluate(alert(4, "Tesouro IPCA+ 2045", "ipca", "real_rate_min", 0.065), FII, BONDS)
    assert r["ok"] and r["value"] == 0.071 and "7,10%" in r["message"]
    assert al.evaluate(alert(5, "XPML11", "fii", "bazin", 0.06), FII, BONDS) is None
    msg = al.evaluate(alert(1, "BTLG11", "fii", "bazin", 0.06), FII, BONDS)["message"]
    assert msg.endswith("R$ 151,51.") and "R$ 94,50" in msg
    assert "18/12/2026" in r["message"]


def test_fires_only_on_transition():
    alerts = [alert(1, "BTLG11", "fii", "bazin", 0.06, last=None), alert(2, "BTLG11", "fii", "pvp_max", 0.9, last=True),
              alert(3, "BTLG11", "fii", "premium_min", 0.03, last=False)]
    results = {a["id"]: al.evaluate(a, FII, BONDS) for a in alerts}
    assert [f["id"] for f in al.transitions(alerts, results)] == [1]


def test_defaults():
    out = al.default_alerts(["BTLG11"], {"bond": "Tesouro IPCA+ 2045"}, 0.06)
    assert {(a["symbol"], a["rule"]) for a in out} == {("BTLG11", "bazin"), ("Tesouro IPCA+ 2045", "real_rate_min")}


def test_email_respects_preference(monkeypatch):
    from analyzer.mail import accounts, providers
    from analyzer.mail import service as mail
    sent = []
    monkeypatch.setattr(accounts, "list_accounts", lambda: [{"address": "eu@example.com"}])
    monkeypatch.setattr(providers, "send_to_self", lambda acc, subject, body: sent.append(subject))
    monkeypatch.setattr(mail, "preferences", lambda: {"send_alerts": False})
    assert al.notify([{"message": "x"}]) == 0 and not sent
    monkeypatch.setattr(mail, "preferences", lambda: {"send_alerts": True})
    assert al.notify([{"message": "x"}]) == 1 and sent
