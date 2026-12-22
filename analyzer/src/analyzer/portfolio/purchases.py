"""Compras feitas: lançamento manual ou nota de negociação da B3, preço médio e comparação com o plano do mês.

O preço médio segue a mesma conta do IR (custo total com taxas ÷ quantidade), como em planner/ir_bolsa.
Aqui só entram compras: vendas e o IR delas continuam na tela de IR da bolsa.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from analyzer import db
from analyzer.planner import ir_bolsa, rebalance

TICKER = re.compile(r"^([A-Z]{4}\d{1,2})\b")
EXTERIOR_ETFS = {"IVVB11", "NASD11", "WRLD11", "SPXI11", "ACWI11", "EURP11", "XINA11", "GOLD11", "HASH11"}


def key(name: str) -> str:
    """Ticker no começo do nome ("BOVA11 (ETF do Ibovespa)" -> BOVA11); senão, o nome todo (títulos do Tesouro)."""
    m = TICKER.match(name.strip().upper())
    return m.group(1) if m else name.strip()


def classify(symbol: str, watchlist: dict[str, list[str]], fii_kinds: dict[str, str]) -> str:
    s = symbol.upper()
    if s.startswith("TESOURO"):
        return "ipca" if "IPCA" in s else "pre" if "PREFIXADO" in s else "selic"
    if s in watchlist.get("fiis", []) or s in fii_kinds:
        return "fiis"
    if s in EXTERIOR_ETFS or re.search(r"3[2-9]$", s):  # BDRs terminam em 32-39
        return "exterior"
    if s.endswith(("USDT", "BTC")):
        return "cripto"
    return "acoes"


def positions(rows: list[dict]) -> list[dict]:
    """Por ativo: quantidade, preço médio (com taxas), total investido e última compra."""
    acc: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r["date"], r.get("id", 0))):
        p = acc.setdefault(r["symbol"], {"symbol": r["symbol"], "asset_class": r["asset_class"], "quantity": 0.0,
                                         "cost": 0.0, "first": r["date"], "last": r["date"], "count": 0})
        p["quantity"] += float(r["quantity"])
        p["cost"] += float(r["quantity"]) * float(r["price"]) + float(r.get("fees") or 0)
        p["last"], p["count"] = r["date"], p["count"] + 1
    out = []
    for p in acc.values():
        out.append({**p, "cost": round(p["cost"], 2), "average_price": round(p["cost"] / p["quantity"], 4),
                    "first": str(p["first"]), "last": str(p["last"])})
    return sorted(out, key=lambda p: -p["cost"])


def by_month(rows: list[dict]) -> list[dict]:
    """Total aplicado por mês e por classe."""
    months: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        months[str(r["date"])[:7]][r["asset_class"]] += float(r["quantity"]) * float(r["price"]) + float(r.get("fees") or 0)
    return [{"month": m, "total": round(sum(c.values()), 2), "by_class": {k: round(v, 2) for k, v in c.items()}}
            for m, c in sorted(months.items(), reverse=True)]


def compare(planned: list[dict], bought: list[dict]) -> dict:
    """Plano do mês (itens da lista do aporte) contra o que foi comprado no mesmo período."""
    plan_class: dict[str, float] = defaultdict(float)
    plan_asset: dict[str, dict] = {}
    for item in planned:
        plan_class[item["asset_class"]] += item["amount"]
        k = key(item["name"])
        prev = plan_asset.get(k)
        plan_asset[k] = {"asset_class": item["asset_class"], "name": item["name"],
                         "planned": (prev["planned"] if prev else 0.0) + item["amount"]}
    got_class: dict[str, float] = defaultdict(float)
    got_asset: dict[str, float] = defaultdict(float)
    classes_of: dict[str, str] = {}
    for r in bought:
        value = float(r["quantity"]) * float(r["price"]) + float(r.get("fees") or 0)
        got_class[r["asset_class"]] += value
        got_asset[key(r["symbol"])] += value
        classes_of[key(r["symbol"])] = r["asset_class"]
    classes = sorted(set(plan_class) | set(got_class), key=lambda c: -plan_class.get(c, 0.0))
    total_plan = sum(plan_class.values())
    target = {c: v / total_plan for c, v in plan_class.items()} if total_plan else {}
    return {
        "planned_total": round(total_plan, 2),
        "bought_total": round(sum(got_class.values()), 2),
        "by_class": [{"asset_class": c, "planned": round(plan_class.get(c, 0.0), 2),
                      "bought": round(got_class.get(c, 0.0), 2),
                      "diff": round(got_class.get(c, 0.0) - plan_class.get(c, 0.0), 2)} for c in classes],
        "by_asset": [{"symbol": k, "asset_class": v["asset_class"], "name": v["name"], "planned": round(v["planned"], 2),
                      "bought": round(got_asset.get(k, 0.0), 2), "diff": round(got_asset.get(k, 0.0) - v["planned"], 2)}
                     for k, v in plan_asset.items()]
        + [{"symbol": k, "asset_class": classes_of[k], "name": k, "planned": 0.0, "bought": round(v, 2),
            "diff": round(v, 2)} for k, v in got_asset.items() if k not in plan_asset],
        # proporção do que foi comprado contra a do plano: quem ficou para trás recebe o próximo aporte
        "deviations": rebalance.deviations(dict(got_class), target) if got_class and target else [],
    }


# ---------- banco ----------

def _row(r: dict) -> dict:
    return {**r, "date": r["date"].isoformat(), "quantity": float(r["quantity"]), "price": float(r["price"]),
            "fees": float(r["fees"]), "created_at": r["created_at"].isoformat() if r.get("created_at") else None}


def list_all(since: date | None = None) -> list[dict]:
    rows = db.fetch_all("SELECT * FROM purchases WHERE date >= %s ORDER BY date DESC, id DESC",
                        (since or date(1900, 1, 1),))
    return [_row(r) for r in rows]


def add(rows: list[dict], source: str = "manual", snapshot_id: int | None = None) -> int:
    sql = ("INSERT INTO purchases (date, symbol, asset_class, quantity, price, fees, note, source, snapshot_id) "
           "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)")
    if source == "b3":
        sql += " ON CONFLICT DO NOTHING"
    params = [(r["date"], r["symbol"].strip(), r["asset_class"], r["quantity"], r["price"], r.get("fees") or 0,
               r.get("note"), source, snapshot_id) for r in rows]
    if source != "b3":
        return db.execute_many(sql, params)
    before = db.fetch_one("SELECT count(*) AS n FROM purchases WHERE source = 'b3'")["n"]
    db.execute_many(sql, params)
    return db.fetch_one("SELECT count(*) AS n FROM purchases WHERE source = 'b3'")["n"] - before  # sem as repetidas


def delete(purchase_id: int) -> None:
    db.execute("DELETE FROM purchases WHERE id = %s", (purchase_id,))


def parse_b3(content: bytes, filename: str, watchlist: dict[str, list[str]], fii_kinds: dict[str, str]) -> list[dict]:
    """Só as compras da nota (XLSX de Negociação da B3 ou CSV date,symbol,side,qty,price[,fees])."""
    trades = ir_bolsa.read_trades(content, filename)
    buys = trades[trades["side"] == "C"]
    return [{"date": t.date.date(), "symbol": t.symbol, "asset_class": classify(t.symbol, watchlist, fii_kinds),
             "quantity": float(t.qty), "price": float(t.price), "fees": float(t.fees)} for t in buys.itertuples()]


def save_snapshot(answers: dict, allocation: list[dict], monthly: list[dict], run_id: int | None = None) -> int:
    if run_id is not None and not db.fetch_one("SELECT 1 FROM plan_runs WHERE id = %s", (run_id,)):
        run_id = None  # execução apagada do histórico: o plano do mês fica sem o vínculo
    row = db.fetch_one("INSERT INTO plan_snapshots (answers, allocation, monthly, run_id) VALUES (%s, %s, %s, %s) "
                       "RETURNING id", (db.json(answers), db.json(allocation), db.json(monthly), run_id))
    return row["id"]


def latest_snapshot() -> dict | None:
    r = db.fetch_one("SELECT * FROM plan_snapshots ORDER BY created_at DESC LIMIT 1")
    return {**r, "created_at": r["created_at"].isoformat()} if r else None


def vs_plan() -> dict | None:
    """Plano salvo mais recente contra as compras feitas desde o começo do mês em que foi salvo."""
    snap = latest_snapshot()
    if not snap:
        return None
    start = date.fromisoformat(snap["created_at"][:10]).replace(day=1)
    return {"snapshot": snap, "since": start.isoformat(), **compare(snap["monthly"], list_all(start))}
