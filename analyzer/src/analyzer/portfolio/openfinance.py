"""Carteira pelo Open Finance, via Pluggy. Só leitura: nada aqui move dinheiro nem envia ordem.

Cada "item" da Pluggy é um banco ou corretora que a pessoa autorizou (no widget ou no painel da Pluggy). A
sincronização lê os investimentos de todos os itens e grava uma foto nova em portfolio_positions, a mesma tabela da
importação da Posição da B3: papéis com código continuam vindo do livro quando ele existe (ledger_service.summary).
Chaves: PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET (Ajustes → Dados e coleta ou .env).
"""

from __future__ import annotations

import logging
import time

import httpx

from analyzer import db
from analyzer.config import secret
from analyzer.portfolio import importer

log = logging.getLogger(__name__)
API = "https://api.pluggy.ai"

# tipo/subtipo da Pluggy -> "aba" do extrato da B3, para reaproveitar importer.classify
_SHEET = {"FIXED_INCOME": "renda fixa", "ETF": "etf", "COE": "coe", "OTHER": "outros"}
_EQUITY = {"REAL_ESTATE_FUND": "fundo imobiliario", "BDR": "bdr"}


class OpenFinanceError(RuntimeError):
    pass


def configured() -> bool:
    return bool(secret("PLUGGY_CLIENT_ID") and secret("PLUGGY_CLIENT_SECRET"))


class Pluggy:
    def __init__(self, client_id: str | None = None, client_secret: str | None = None, http: httpx.Client | None = None):
        self.client_id = client_id or secret("PLUGGY_CLIENT_ID")
        self.client_secret = client_secret or secret("PLUGGY_CLIENT_SECRET")
        if not (self.client_id and self.client_secret):
            raise OpenFinanceError("salve o Client ID e o Client Secret da Pluggy em Ajustes → Dados e coleta")
        self.http = http or httpx.Client(base_url=API, timeout=30)
        self._key: str | None = None
        self._until = 0.0

    def _headers(self) -> dict:
        if not self._key or time.monotonic() > self._until:
            r = self.http.post("/auth", json={"clientId": self.client_id, "clientSecret": self.client_secret})
            if r.status_code in (400, 401, 403):
                raise OpenFinanceError("a Pluggy recusou o Client ID/Secret")
            r.raise_for_status()
            self._key = r.json()["apiKey"]
            self._until = time.monotonic() + 110 * 60  # a chave vale 2 h
        return {"X-API-KEY": self._key}

    def _get(self, path: str, **params) -> dict:
        r = self.http.get(path, params=params or None, headers=self._headers())
        if r.status_code == 404:
            raise OpenFinanceError(f"não encontrado na Pluggy: {path}")
        r.raise_for_status()
        return r.json()

    def connect_token(self, item_id: str | None = None) -> str:
        body = {"itemId": item_id} if item_id else {}
        r = self.http.post("/connect_token", json=body, headers=self._headers())
        r.raise_for_status()
        return r.json()["accessToken"]

    def item(self, item_id: str) -> dict:
        return self._get(f"/items/{item_id}")

    def investments(self, item_id: str) -> list[dict]:
        out, page = [], 1
        while True:
            body = self._get("/investments", itemId=item_id, page=page, pageSize=500)
            out.extend(body.get("results") or [])
            if page >= int(body.get("totalPages") or 1):
                return out
            page += 1


def classify(inv: dict) -> str:
    """Classe da carteira (portfolio_target) de um investimento da Pluggy."""
    kind, sub = inv.get("type") or "OTHER", inv.get("subtype") or ""
    name, code = inv.get("name") or "", inv.get("code")
    if kind == "SECURITY" or "PREVID" in sub or sub in ("PGBL", "VGBL"):
        return "previdencia"
    if kind == "EQUITY":
        return importer.classify(_EQUITY.get(sub, "acoes"), name + (" fii" if sub == "REAL_ESTATE_FUND" else ""), code)
    if kind == "MUTUAL_FUND":
        return "fiis" if "IMOBILI" in sub else "outros"
    if kind == "FIXED_INCOME" and sub in ("TREASURY", "TESOURO") and "tesouro" not in name.lower():
        name = f"Tesouro {name}"
    return importer.classify(_SHEET.get(kind, "outros"), name, code)


def to_rows(investments: list[dict], institution: str) -> list[dict]:
    rows = []
    for inv in investments:
        if (inv.get("status") or "ACTIVE") != "ACTIVE":
            continue
        value = inv.get("balance") if inv.get("balance") is not None else inv.get("amount")
        if not value:
            continue
        rows.append({"product": inv.get("name") or inv.get("code") or "investimento", "symbol": inv.get("code"),
                     "asset_class": classify(inv), "institution": (inv.get("institution") or {}).get("name") or institution,
                     "quantity": inv.get("quantity"), "value": float(value)})
    return rows


# ---------------------------------------------------------------- banco

def items() -> list[dict]:
    return [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
            for r in db.fetch_all("SELECT * FROM openfinance_items ORDER BY created_at")]


def add_item(item_id: str, label: str | None = None, client: Pluggy | None = None) -> dict:
    info = (client or Pluggy()).item(item_id)
    connector = (info.get("connector") or {}).get("name")
    db.execute("INSERT INTO openfinance_items (item_id, label, connector, status) VALUES (%s, %s, %s, %s) "
               "ON CONFLICT (item_id) DO UPDATE SET label = EXCLUDED.label, connector = EXCLUDED.connector, "
               "status = EXCLUDED.status", (item_id, label or connector or "Instituição", connector, info.get("status")))
    return {"item_id": item_id, "connector": connector, "status": info.get("status")}


def remove_item(item_id: str) -> None:
    db.execute("DELETE FROM openfinance_items WHERE item_id = %s", (item_id,))


def sync(client: Pluggy | None = None) -> int:
    """Lê todos os itens e grava uma foto nova da carteira. Item com erro não derruba os outros."""
    saved = items()
    if not saved:
        return 0
    client = client or Pluggy()
    rows: list[dict] = []
    for it in saved:
        try:
            got = to_rows(client.investments(it["item_id"]), it["label"])
        except Exception as exc:
            log.warning("Open Finance: item %s falhou: %s", it["item_id"], exc)
            db.execute("UPDATE openfinance_items SET last_error = %s WHERE item_id = %s", (str(exc)[:500], it["item_id"]))
            continue
        rows.extend(got)
        db.execute("UPDATE openfinance_items SET last_sync_at = now(), last_error = NULL WHERE item_id = %s",
                   (it["item_id"],))
    if rows:
        importer.save(rows)
    return len(rows)
