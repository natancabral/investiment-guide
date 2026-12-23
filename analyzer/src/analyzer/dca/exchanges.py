"""Clientes das corretoras para a compra recorrente: Binance (via ccxt) e Mercado Bitcoin (API v4, direto).

O ccxt fala com o Mercado Bitcoin pela TAPI v3 antiga; a API v4 (OAuth2 client_credentials, ordem a mercado por
`cost` em R$ e `externalId`) é chamada aqui com httpx. As duas classes têm a mesma interface (engine.Client).
Chave e segredo vêm do cofre do sistema (vault, nome "exchange:<id>"), nunca do banco.
"""

from __future__ import annotations

import json
import time

import ccxt
import httpx

from analyzer import vault
from analyzer.dca import store

MB_API = "https://api.mercadobitcoin.net/api/v4"


def save_keys(account_id: int, api_key: str, api_secret: str) -> None:
    vault.store(f"exchange:{account_id}", json.dumps({"key": api_key.strip(), "secret": api_secret.strip()}))


def forget_keys(account_id: int) -> None:
    vault.forget(f"exchange:{account_id}")


def _keys(account_id: int) -> dict:
    raw = vault.load(f"exchange:{account_id}")
    if not raw:
        raise RuntimeError("chave da corretora não está no cofre de senhas: cadastre de novo em Ajustes → Corretoras")
    return json.loads(raw)


class Binance:
    exchange = "binance"

    def __init__(self, api_key: str, api_secret: str):
        self.ex = ccxt.binance({"apiKey": api_key, "secret": api_secret, "enableRateLimit": True,
                                "options": {"defaultType": "spot"}})

    def price(self, symbol: str) -> float:
        return float(self.ex.fetch_ticker(symbol)["last"])

    def balance(self, currency: str) -> float:
        return float(self.ex.fetch_balance()["free"].get(currency) or 0)

    def min_cost(self, symbol: str) -> float:
        self.ex.load_markets()
        return float(self.ex.market(symbol)["limits"]["cost"]["min"] or 0)

    @staticmethod
    def _fee(order: dict) -> dict:
        """O ccxt às vezes só preenche `fees` (uma por execução): soma numa taxa só quando a moeda é a mesma."""
        fees = [f for f in order.get("fees") or [] if f and f.get("cost")]
        if not order.get("fee") and fees and len({f["currency"] for f in fees}) == 1:
            order["fee"] = {"cost": sum(float(f["cost"]) for f in fees), "currency": fees[0]["currency"]}
        return order

    def market_buy(self, symbol: str, cost: float, client_order_id: str) -> dict:
        return self._fee(self.ex.create_market_buy_order_with_cost(
            symbol, cost, {"newClientOrderId": client_order_id, "newOrderRespType": "FULL"}))

    def find_order(self, symbol: str, client_order_id: str) -> dict | None:
        try:
            return self._fee(self.ex.fetch_order(None, symbol, {"origClientOrderId": client_order_id}))
        except ccxt.OrderNotFound:
            return None

    def permissions(self) -> dict:
        r = self.ex.sapi_get_account_apirestrictions()
        return {"checked": True, "trade": bool(r.get("enableSpotAndMarginTrading")),
                "withdraw": bool(r.get("enableWithdrawals")), "read": bool(r.get("enableReading")),
                "ip_restrict": bool(r.get("ipRestrict"))}


class MercadoBitcoin:
    exchange = "mercado"

    def __init__(self, api_key: str, api_secret: str, http: httpx.Client | None = None):
        self.key, self.secret = api_key, api_secret
        self.http = http or httpx.Client(base_url=MB_API, timeout=20)
        self._token: str | None = None
        self._token_until = 0.0
        self._account: str | None = None

    @staticmethod
    def _pair(symbol: str) -> str:
        return symbol.replace("/", "-")  # BTC/BRL -> BTC-BRL

    def _auth(self) -> dict:
        if not self._token or time.monotonic() > self._token_until:
            r = self.http.post("/oauth2/token", data={"grant_type": "client_credentials", "scope": "global",
                                                      "client_id": self.key, "client_secret": self.secret})
            if r.status_code == 401:
                raise RuntimeError("o Mercado Bitcoin recusou a chave (confira o ID e o segredo)")
            r.raise_for_status()
            body = r.json()
            self._token = body["access_token"]
            self._token_until = time.monotonic() + int(body.get("expires_in", 3600)) - 60
        return {"Authorization": f"Bearer {self._token}"}

    def _get(self, path: str, **params) -> object:
        r = self.http.get(path, params=params or None, headers=self._auth())
        r.raise_for_status()
        return r.json()

    def account_id(self) -> str:
        if not self._account:
            accounts = self._get("/accounts")
            live = [a for a in accounts if a.get("type", "live") == "live"] or accounts
            if not live:
                raise RuntimeError("nenhuma conta encontrada no Mercado Bitcoin")
            self._account = live[0]["id"]
        return self._account

    def price(self, symbol: str) -> float:
        r = self.http.get("/tickers", params={"symbols": self._pair(symbol)})
        r.raise_for_status()
        return float(r.json()[0]["last"])

    def balance(self, currency: str) -> float:
        rows = self._get(f"/accounts/{self.account_id()}/balances")
        return next((float(b["available"]) for b in rows if b["symbol"] == currency), 0.0)

    def min_cost(self, symbol: str) -> float:
        r = self.http.get("/symbols", params={"symbols": self._pair(symbol)})
        r.raise_for_status()
        vol = (r.json().get("min-volume") or [None])[0]
        return float(vol) * self.price(symbol) if vol else 0.0

    @staticmethod
    def _order(o: dict, base: str) -> dict:
        """Ordem do MB no formato do ccxt. Na compra, a taxa ("fee") vem na moeda recebida (o cripto)."""
        filled = float(o.get("filledQty") or 0)
        return {"id": o.get("id"), "clientOrderId": o.get("externalId"), "status": o.get("status"),
                "filled": filled or None, "average": float(o.get("avgPrice") or 0) or None,
                "fee": {"cost": float(o.get("fee") or 0), "currency": base} if o.get("fee") else None, "info": o}

    def market_buy(self, symbol: str, cost: float, client_order_id: str) -> dict:
        path = f"/accounts/{self.account_id()}/{self._pair(symbol)}/orders"
        r = self.http.post(path, headers=self._auth(), json={"side": "buy", "type": "market", "cost": round(cost, 2),
                                                             "externalId": client_order_id})
        if r.status_code >= 400:
            raise RuntimeError(f"Mercado Bitcoin recusou a ordem: {r.text[:300]}")
        order_id = r.json()["orderId"]
        for _ in range(5):  # a ordem a mercado costuma executar na hora; confere algumas vezes
            o = self._get(f"{path}/{order_id}")
            if o.get("status") in ("filled", "cancelled"):
                break
            time.sleep(1)
        return self._order(o, symbol.split("/")[0])

    def find_order(self, symbol: str, client_order_id: str) -> dict | None:
        since = int(time.time()) - 3 * 86400
        rows = self._get(f"/accounts/{self.account_id()}/{self._pair(symbol)}/orders", side="buy",
                         created_at_from=str(since))
        hit = next((o for o in rows if o.get("externalId") == client_order_id), None)
        return self._order(hit, symbol.split("/")[0]) if hit else None

    def permissions(self) -> dict:
        self.account_id()  # autentica e acha a conta; a API não informa se a chave permite saque
        return {"checked": False, "trade": None, "withdraw": None, "read": True}


def build(exchange: str, api_key: str, api_secret: str):
    if exchange == "binance":
        return Binance(api_key, api_secret)
    if exchange == "mercado":
        return MercadoBitcoin(api_key, api_secret)
    raise ValueError(f"corretora não suportada: {exchange}")


def client(account_id: int):
    acc = store.account(account_id)
    if not acc:
        raise RuntimeError("conta da corretora não encontrada")
    keys = _keys(account_id)
    return build(acc["exchange"], keys["key"], keys["secret"])


def verify(account_id: int) -> dict:
    """Confere a chave: autentica, lê saldo em BRL e permissões. Chave com saque liberado é recusada."""
    c = client(account_id)
    perms = c.permissions()
    if perms.get("withdraw"):
        raise PermissionError("esta chave permite SAQUE. Crie outra só com leitura e trade e cadastre de novo.")
    perms["brl"] = c.balance("BRL")
    store.set_permissions(account_id, perms)
    return perms
