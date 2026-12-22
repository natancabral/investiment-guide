"""Alertas de preço-teto: avisam quando um FII ou um título da lista passa a atender o critério escolhido.

Regras (threshold em fração):
- fii / bazin: DY 12 meses >= threshold (padrão 6%), ou seja, preço <= preço-teto de Bazin;
- fii / pvp_max: P/VP <= threshold;
- fii / premium_min: DY − referência >= threshold (NTN-B longa para imóveis; CDI sem IR para papel);
- ipca / real_rate_min: juro real de compra do título >= threshold;
- pre / rate_min: taxa de compra do prefixado >= threshold.
O aviso sai só quando o critério passa de "não atendido" (ou nunca conferido) para "atendido".
"""

from __future__ import annotations

import logging
from datetime import date

from analyzer import db
from analyzer.planner import valuation

log = logging.getLogger(__name__)
RULES = {"fii": ("bazin", "pvp_max", "premium_min"), "ipca": ("real_rate_min",), "pre": ("rate_min",)}
DEFAULT_THRESHOLD = {"bazin": valuation.BAZIN_YIELD, "pvp_max": 1.0, "premium_min": valuation.FII_MIN_PREMIUM}


def _pct(v: float) -> str:
    return f"{v * 100:.2f}%".replace(".", ",")


def _num(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def _day(iso: str | None) -> str:
    return "/".join(reversed(iso[:10].split("-"))) if iso else "hoje"


def evaluate(alert: dict, fii: dict[str, dict], bonds: dict[str, dict]) -> dict | None:
    """{ok, value, message}; None se faltar dado do ativo hoje. `fii` vem de valuation.fii_valuation."""
    rule, t, s = alert["rule"], float(alert["threshold"]), alert["symbol"]
    if alert["kind"] == "fii":
        f = fii.get(s)
        if not f:
            return None
        if rule == "bazin":
            ok, value = f["dy_12m"] >= t, f["dy_12m"]
            ceiling = f["dy_12m"] * f["price"] / t
            msg = (f"{s} a R$ {_num(f['price'])} rende {_pct(value)} em 12 meses; o preço-teto para {_pct(t)} é "
                   f"R$ {_num(ceiling)}.")
        elif rule == "pvp_max":
            if f.get("pvp") is None:
                return None
            ok, value = f["pvp"] <= t, f["pvp"]
            msg = f"{s} está com P/VP {_num(value)} (critério: até {_num(t)})."
        else:
            if f.get("premium") is None:
                return None
            ok, value = f["premium"] >= t, f["premium"]
            msg = f"{s} paga {_pct(value)} acima de {f['reference']} (critério: {_pct(t)})."
    else:
        b = bonds.get(s)
        if not b or not b.get("buy_rate"):
            return None
        value = b["buy_rate"] / 100
        ok = value >= t
        what = "juro real" if alert["kind"] == "ipca" else "taxa"
        msg = f"{s} está pagando {what} de {_pct(value)} na compra (critério: {_pct(t)}), em {_day(b.get('date'))}."
    return {"ok": bool(ok), "value": float(value), "message": msg}


def transitions(alerts: list[dict], results: dict[int, dict | None]) -> list[dict]:
    """Alertas que acabaram de passar a atender o critério."""
    return [{**a, **results[a["id"]]} for a in alerts
            if (r := results.get(a["id"])) and r["ok"] and a.get("last_state") is not True]


def default_alerts(fii_symbols: list[str], ipca_bond: dict | None, neutral_real: float | None) -> list[dict]:
    out = [{"symbol": s, "kind": "fii", "rule": "bazin", "threshold": valuation.BAZIN_YIELD} for s in fii_symbols]
    if ipca_bond and neutral_real:
        out.append({"symbol": ipca_bond["bond"], "kind": "ipca", "rule": "real_rate_min", "threshold": neutral_real})
    return out


# ---------- banco ----------

def _row(r: dict) -> dict:
    return {**r, "threshold": float(r["threshold"]) if r["threshold"] is not None else None,
            "last_value": float(r["last_value"]) if r["last_value"] is not None else None,
            **{k: r[k].isoformat() if r.get(k) else None for k in ("last_checked_at", "last_fired_at", "created_at")}}


def list_alerts() -> list[dict]:
    return [_row(r) for r in db.fetch_all("SELECT * FROM price_alerts ORDER BY kind, symbol, rule")]


def upsert(alert: dict) -> None:
    if alert["rule"] not in RULES.get(alert["kind"], ()):
        raise ValueError(f"regra {alert['rule']} não vale para {alert['kind']}")
    db.execute(
        "INSERT INTO price_alerts (symbol, kind, rule, threshold, active) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (symbol, rule) DO UPDATE SET threshold = EXCLUDED.threshold, active = EXCLUDED.active, "
        "kind = EXCLUDED.kind, last_state = NULL",
        (alert["symbol"], alert["kind"], alert["rule"], alert["threshold"], alert.get("active", True)))


def add_defaults(alerts: list[dict]) -> int:
    """Cria os alertas padrão que ainda não existem (não mexe nos que você já ajustou)."""
    before = db.fetch_one("SELECT count(*) AS n FROM price_alerts")["n"]
    db.execute_many(
        "INSERT INTO price_alerts (symbol, kind, rule, threshold) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (symbol, rule) DO NOTHING",
        [(a["symbol"], a["kind"], a["rule"], a["threshold"]) for a in alerts])
    return db.fetch_one("SELECT count(*) AS n FROM price_alerts")["n"] - before


def delete(alert_id: int) -> None:
    db.execute("DELETE FROM price_alerts WHERE id = %s", (alert_id,))


def events(only_unseen: bool = False, limit: int = 50) -> list[dict]:
    rows = db.fetch_all(
        "SELECT e.id, e.alert_id, e.fired_at, e.message, e.seen, a.symbol, a.rule FROM alert_events e "
        "JOIN price_alerts a ON a.id = e.alert_id " + ("WHERE NOT e.seen " if only_unseen else "")
        + "ORDER BY e.fired_at DESC LIMIT %s", (limit,))
    return [{**r, "fired_at": r["fired_at"].isoformat()} for r in rows]


def mark_seen(event_id: int | None = None) -> None:
    if event_id is None:
        db.execute("UPDATE alert_events SET seen = true WHERE NOT seen")
    else:
        db.execute("UPDATE alert_events SET seen = true WHERE id = %s", (event_id,))


def market_data() -> tuple[dict[str, dict], dict[str, dict]]:
    """Valuation dos FIIs com alerta e títulos do Tesouro de hoje."""
    from analyzer.market import fii_screener, macro, tesouro
    from analyzer.planner import rules
    from analyzer.planner.action_plan import FII_KIND

    bonds = tesouro.latest()
    symbols = sorted({a["symbol"] for a in list_alerts() if a["kind"] == "fii" and a["active"]})
    fii: dict[str, dict] = {}
    if symbols:
        try:
            cdi = (macro.latest().get("cdi_anual") or {}).get("value")
            ir = rules.current().get("ir_rf_long", rules.DEFAULTS["ir_rf_long"])
            rows = valuation.fii_valuation(symbols, fii_screener.latest(), FII_KIND, valuation.long_real_rate(bonds),
                                           cdi / 100 * (1 - float(ir)) if cdi else None)
            fii = {f["symbol"]: f for f in rows}
        except Exception as exc:
            log.warning("valuation dos FIIs indisponível: %s", exc)
    return fii, {b["bond"]: b for b in bonds}


def check(send_email: bool = True) -> list[dict]:
    """Confere todos os alertas ativos, grava o estado e os avisos novos; manda e-mail se houver."""
    alerts = [a for a in list_alerts() if a["active"]]
    if not alerts:
        return []
    fii, bonds = market_data()
    results = {a["id"]: evaluate(a, fii, bonds) for a in alerts}
    fired = transitions(alerts, results)
    for a in alerts:
        r = results[a["id"]]
        if r:
            db.execute("UPDATE price_alerts SET last_state = %s, last_value = %s, last_checked_at = now() WHERE id = %s",
                       (r["ok"], r["value"], a["id"]))
    for f in fired:
        db.execute("INSERT INTO alert_events (alert_id, message) VALUES (%s, %s)", (f["id"], f["message"]))
        db.execute("UPDATE price_alerts SET last_fired_at = now() WHERE id = %s", (f["id"],))
    if fired and send_email:
        notify(fired)
    return fired


def notify(fired: list[dict]) -> int:
    from analyzer.mail import accounts, providers
    from analyzer.mail import service as mail

    if not mail.preferences().get("send_alerts", True):
        return 0
    body = "\n".join(f"- {f['message']}" for f in fired)
    body += ("\n\nCritérios que você definiu no Plano de Ação. Isto é um aviso de cálculo, não uma recomendação "
             "de compra.")
    sent = 0
    for account in accounts.list_accounts():
        try:
            providers.send_to_self(account, f"Alertas de preço {date.today():%d/%m/%Y}", body)
            sent += 1
        except Exception as exc:
            log.warning("não enviei os alertas para %s: %s", account["address"], exc)
    return sent
