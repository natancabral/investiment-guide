"""Rendimento líquido de ofertas de renda fixa e do Tesouro, na mesma régua.

Cada título é levado até o vencimento com a Selic e o IPCA de `action_plan.macro_path` (Focus e depois
convergência ao longo prazo). Desconta o IR do prazo (tabela regressiva; LCI/LCA/CRI/CRA pela Lei
15.588/2026) e, no Tesouro, a custódia da B3. É uma comparação educativa: o caminho dos juros é uma previsão.
"""

from __future__ import annotations

from datetime import date

from analyzer.planner import tax

# A API publica o prazo em faixas de dias; a conta usa um prazo representativo de cada faixa.
TERM_DAYS = {"1_360": 360, "361_1080": 720, "1081+": 1800}
TERM_LABEL = {"1_360": "até 1 ano", "361_1080": "1 a 3 anos", "1081+": "mais de 3 anos"}
FGC_PRODUCTS = {"CDB", "RDB", "LC", "LCI", "LCA", "LIG"}
LETTERS = tax.ISENTOS_TRIBUTADOS_2027  # LCI, LCA, CRI, CRA, LIG
# Faixa de taxas comuns. Fora dela costuma ser promoção (ex.: CDB de 400% do CDI para conta nova, com valor
# limitado) ou erro de preenchimento: a oferta fica marcada e sai do ranking padrão.
USUAL = {"CDI": (0.5, 1.4), "SELIC": (0.5, 1.4), "PRE": (0.04, 0.25), "IPCA": (0.0, 0.12)}


def unusual(indexer: str, rate: float) -> bool:
    lo, hi = USUAL.get(indexer, (0.0, float("inf")))
    return not lo <= rate <= hi


def tax_rate(product: str, days: int, today: date | None = None) -> float:
    """IR sobre o rendimento para pessoa física. LCI/LCA compradas hoje só são isentas se emitidas até 2026."""
    today = today or date.today()
    if product in LETTERS:
        return tax.LCI_LCA_RATE_2027 if today >= tax.CUTOFF_2027 else 0.0
    return tax.regressive_rate(days)


def growth(indexer: str, rate: float, days: int, path: list[tuple[float, float]], cdi_spread: float = -0.001,
           custody: float = 0.0) -> tuple[float, float]:
    """(fator bruto, fator da inflação) até o vencimento. path: (inflação, Selic média) de cada ano."""
    years = days / 365.25
    factor = infl = 1.0
    i = 0
    left = years
    while left > 1e-9:
        t = min(1.0, left)
        ipca, selic = path[min(i, len(path) - 1)]
        cdi = selic + cdi_spread
        if indexer == "CDI":
            r = cdi * rate
        elif indexer == "SELIC":  # oferta em % da Selic
            r = selic * rate
        elif indexer == "SELIC+":  # Tesouro Selic: Selic + taxa de compra
            r = selic + rate
        elif indexer == "PRE":
            r = rate
        elif indexer == "IPCA":
            r = (1 + ipca) * (1 + rate) - 1
        else:
            raise ValueError(indexer)
        factor *= ((1 + r) * (1 - custody)) ** t
        infl *= (1 + ipca) ** t
        left -= t
        i += 1
    return factor, infl


def net(indexer: str, rate: float, days: int, product: str, path: list[tuple[float, float]], *,
        cdi_spread: float = -0.001, custody: float = 0.0, today: date | None = None) -> dict:
    """Retorno líquido ao ano e acima da inflação, levando até o vencimento."""
    factor, infl = growth(indexer, rate, days, path, cdi_spread, custody)
    gross = growth(indexer, rate, days, path, cdi_spread)[0] if custody else factor
    ir = tax_rate(product, days, today)
    final = 1 + (factor - 1) * (1 - ir)
    years = days / 365.25
    annual = final ** (1 / years) - 1
    return {"tax_rate": ir, "net_annual": annual, "real_annual": (final / infl) ** (1 / years) - 1,
            "gross_factor": gross, "fee_factor": gross - factor, "net_factor": final, "inflation_factor": infl}


def profit(amount: float, row: dict) -> dict:
    """Ganho em reais no prazo do título: bruto, custódia, IR e líquido (e o líquido em dinheiro de hoje)."""
    gross = amount * (row["gross_factor"] - 1)
    fees = amount * row["fee_factor"]
    tax_value = (gross - fees) * row["tax_rate"]
    net_value = amount * (row["net_factor"] - 1)
    return {"amount": amount, "gross_profit": gross, "fees": fees, "tax": tax_value, "net_profit": net_value,
            "net_profit_today": amount * (row["net_factor"] / row["inflation_factor"] - 1), "years": row["days_used"] / 365.25}


# Grupos do modal do Plano de Ação. Isentos à parte, para comparar com os tributados do mesmo tipo.
GROUPS = {
    "pos": ("Pós-fixado (CDI)", lambda r: r["indexer"] in ("CDI", "SELIC") and r["product"] not in LETTERS),
    "isento": ("Isento de IR (LCI e LCA)", lambda r: r["product"] in LETTERS),
    "pre": ("Prefixado", lambda r: r["indexer"] == "PRE" and r["product"] not in LETTERS),
    "ipca": ("Inflação (IPCA+)", lambda r: r["indexer"] == "IPCA" and r["product"] not in LETTERS),
}
ORDER = {"reserva": ("pos", "isento", "pre", "ipca"), "selic": ("pos", "isento", "pre", "ipca"),
         "pre": ("pre", "isento", "pos", "ipca"), "ipca": ("ipca", "isento", "pre", "pos")}
TESOURO_FOR = {"reserva": "SELIC+", "selic": "SELIC+", "pre": "PRE", "ipca": "IPCA"}


def options(offers: list[dict], tesouro: list[dict], amount: float, cls: str, horizon_days: int,
            per_group: int = 6, daily: bool = False, include_unusual: bool = False) -> dict:
    """Ofertas que cabem no valor e no prazo, por tipo, ordenadas pelo ganho acima da inflação, com o lucro em R$.

    Some da lista quem pede mínimo acima do valor, vence depois do prazo, tem taxa fora do comum ou repete a mesma
    condição em outra plataforma (fica a primeira). `daily` deixa só as de liquidez diária (reserva)."""
    ok = [r for r in offers if (include_unusual or not r.get("unusual")) and (r.get("minimum_amount") or 0) <= amount
          and r["days_used"] <= max(horizon_days, 360) and (not daily or r["daily"])]
    ok.sort(key=lambda r: r["real_annual"], reverse=True)
    groups = []
    for key in ORDER.get(cls, ("pos", "isento", "pre", "ipca")):
        label, match = GROUPS[key]
        seen, items = set(), []
        for r in ok:
            if not match(r):
                continue
            k = (r["product"], r["issuer"], r["indexer"], round(r["rate_typical"], 4), r["term_bucket"], r["redemption"])
            if k in seen:
                continue
            seen.add(k)
            items.append({**r, **profit(amount, r)})
            if len(items) >= per_group:
                break
        unique = len({(r["product"], r["issuer"], r["indexer"], round(r["rate_typical"], 4), r["term_bucket"], r["redemption"])
                      for r in ok if match(r)})
        groups.append({"key": key, "label": label, "offers": items, "available": unique})
    kind = TESOURO_FOR.get(cls)
    bonds = [b for b in tesouro if b["indexer"] == kind and b["days_used"] <= max(horizon_days, 360)] or \
            [b for b in tesouro if b["indexer"] == kind][:1]
    return {"groups": groups, "tesouro": [{**b, **profit(amount, b)} for b in bonds],
            "above_fgc": amount > 250_000}


def offer_rows(offers: list[dict], path: list[tuple[float, float]], cdi_spread: float = -0.001,
               today: date | None = None) -> list[dict]:
    out = []
    for o in offers:
        days = TERM_DAYS.get(o.get("term_bucket") or "")
        if not days:
            continue
        m = net(o["indexer"], o["rate_typical"], days, o["product"], path, cdi_spread=cdi_spread, today=today)
        out.append({**o, "days_used": days, "term_label": TERM_LABEL[o["term_bucket"]],
                    "fgc": o["product"] in FGC_PRODUCTS, "daily": (o.get("redemption") or "").startswith("DIARIA"),
                    "unusual": unusual(o["indexer"], o["rate_typical"]) or unusual(o["indexer"], o["rate_max"]), **m})
    return out


def tesouro_rows(bonds: list[dict], path: list[tuple[float, float]], custody: float,
                 today: date | None = None) -> list[dict]:
    """Títulos do Tesouro sem cupom (Selic, IPCA+, Prefixado), pela taxa de compra de hoje."""
    today = today or date.today()
    out = []
    for b in bonds:
        name = b["bond"]
        if b.get("buy_rate") is None or "Semestrais" in name or "Renda+" in name or "Educa+" in name:
            continue
        if name.startswith("Tesouro Selic"):
            indexer, rate = "SELIC+", b["buy_rate"] / 100
        elif name.startswith("Tesouro IPCA+"):
            indexer, rate = "IPCA", b["buy_rate"] / 100
        elif name.startswith("Tesouro Prefixado"):
            indexer, rate = "PRE", b["buy_rate"] / 100
        else:
            continue
        days = (date.fromisoformat(b["maturity"][:10]) - today).days
        if days < 30:
            continue
        m = net(indexer, rate, days, "TESOURO", path, custody=custody, today=today)
        out.append({"bond": name, "maturity": b["maturity"][:10], "indexer": indexer, "rate": rate,
                    "days_used": days, "fgc": False, "daily": True, **m})
    return sorted(out, key=lambda r: (r["indexer"], r["maturity"]))
