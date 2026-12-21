"""Plano de Ação: carteira modelo por perfil, lista de compras e projeção de 1 a 30 anos.

Regras fixas e transparentes, para estudo. Não é recomendação e não garante lucro.
Os percentuais e hipóteses são escolhas deste projeto: ajuste aqui.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from analyzer.planner import tax

LABELS = {"reserva": "Reserva pessoal", "selic": "Pós-fixado (Tesouro Selic)", "ipca": "Inflação (Tesouro IPCA+)",
          "pre": "Prefixado", "acoes": "Ações Brasil", "fiis": "Fundos imobiliários", "exterior": "Exterior",
          "cripto": "Cripto"}
RISK = {"reserva": "baixo", "selic": "baixo", "ipca": "médio", "pre": "médio", "acoes": "alto", "fiis": "médio",
        "exterior": "alto", "cripto": "muito alto"}
WHY = {
    "selic": "Acompanha a Selic, oscila muito pouco e pode ser resgatado a qualquer dia.",
    "ipca": "Trava um ganho acima da inflação se levado até o vencimento; antes disso o preço oscila.",
    "pre": "Trava a taxa de hoje; ganha se os juros caírem, perde poder de compra se a inflação subir.",
    "acoes": "Participação em empresas: maior potencial no longo prazo e quedas fortes no caminho.",
    "fiis": "Renda mensal de imóveis e papéis imobiliários; a cota oscila com os juros.",
    "exterior": "Reduz a dependência do Brasil e do real. O dólar também oscila.",
    "cripto": "Aposta especulativa: pode cair mais de 70%. Só dinheiro que você aceita perder.",
}
# Divisão do dinheiro investido (fora a reserva), sem exterior nem cripto
BASE = {
    "conservador": {"selic": 0.50, "ipca": 0.30, "pre": 0.10, "acoes": 0.05, "fiis": 0.05},
    "moderado": {"selic": 0.25, "ipca": 0.30, "pre": 0.10, "acoes": 0.25, "fiis": 0.10},
    "arrojado": {"selic": 0.10, "ipca": 0.25, "pre": 0.05, "acoes": 0.45, "fiis": 0.15},
}
EXTERIOR = {  # fatia retirada proporcionalmente das demais classes
    "conservador": {"nao": 0.0, "pouco": 0.05, "bastante": 0.10},
    "moderado": {"nao": 0.0, "pouco": 0.10, "bastante": 0.20},
    "arrojado": {"nao": 0.0, "pouco": 0.20, "bastante": 0.30},
}
CRIPTO = {"conservador": 0.01, "moderado": 0.03, "arrojado": 0.08}
RESERVE_PCT = {"conservador": 0.30, "moderado": 0.20, "arrojado": 0.10}
RISKY = ("acoes", "fiis", "exterior", "cripto")
STOCK_COUNT = {"conservador": 0, "moderado": 3, "arrojado": 4}
FII_COUNT = {"conservador": 1, "moderado": 2, "arrojado": 3}
SCENARIOS = ("pessimista", "base", "otimista")
LONG_INFLATION = 0.04
TREASURY_FEE = 0.002       # custódia da B3 sobre IPCA+ e prefixado, ao ano
FII_PRICE_SHARE = 0.30     # parte do ganho do FII que vem da cota (20% de IR); o resto é rendimento isento


@dataclass
class Answers:
    profile: str                      # conservador | moderado | arrojado
    horizon_years: int = 10           # 1 a 30
    initial: float = 0.0
    monthly: float = 0.0
    reserve: bool = False
    reserve_pct: float | None = None  # None = sugestão pelo perfil
    exterior: str = "pouco"           # nao | pouco | bastante
    exterior_via: str = "b3"          # b3 | fora
    cripto: bool = False
    drop_reaction: str = "espero"     # vendo | espero | compro
    gross_income: float = 0.0         # opcional, só para o desconto do PGBL


def reserve_share(a: Answers) -> float:
    if not a.reserve:
        return 0.0
    return RESERVE_PCT[a.profile] if a.reserve_pct is None else a.reserve_pct


def horizon_factor(years: int) -> float:
    """Quanto do risco do perfil se mantém conforme o prazo."""
    return {1: 0.0, 2: 0.4, 3: 0.7, 4: 0.85}.get(years, 1.0)


def allocation(a: Answers) -> dict[str, float]:
    ext = EXTERIOR[a.profile][a.exterior]
    crp = CRIPTO[a.profile] if a.cripto else 0.0
    weights = {k: v * (1 - ext - crp) for k, v in BASE[a.profile].items()}
    weights["exterior"], weights["cripto"] = ext, crp
    factor = horizon_factor(a.horizon_years)
    for k in RISKY:
        weights["selic"] += weights[k] * (1 - factor)
        weights[k] *= factor
    return {k: round(v, 4) for k, v in weights.items() if v > 0.00001}


def pick_bond(bonds: list[dict], kind: str, horizon_end: date) -> dict | None:
    """Título sem juros semestrais, com o vencimento mais longo que ainda cabe no prazo."""
    options = [b for b in bonds if b["bond"].startswith(f"Tesouro {kind} ") and b.get("buy_price")
               and "Semestrais" not in b["bond"] and date.fromisoformat(b["maturity"]) <= horizon_end]
    return max(options, key=lambda b: b["maturity"], default=None)


def pick_assets(candidates: list[dict], n: int) -> list[dict]:
    """Ordena pelo sinal (mais barato primeiro), no máximo um por setor, deixando 'caro' por último."""
    ordered = sorted(candidates, key=lambda c: (c.get("zone") == "caro", -(c.get("score") or 0)))
    out, sectors = [], set()
    for c in ordered:
        sector = c.get("sector") or c["symbol"]
        if len(out) < n and sector not in sectors:
            sectors.add(sector)
            out.append(c)
    return out


def _line(cls: str, name: str, amount: float, price: float | None = None, note: str = "",
          whole: bool = True) -> dict:
    qty = None
    if price:
        qty = int(amount // price) if whole else round(amount / price, 6)
    return {"asset_class": cls, "name": name, "amount": round(amount, 2),
            "price": round(price, 2) if price else None, "quantity": qty, "risk": RISK[cls], "note": note}


def shopping_list(a: Answers, amounts: dict[str, float], market: dict) -> list[dict]:
    """Transforma valores por classe em itens concretos, com preço de referência."""
    end = date(date.today().year + a.horizon_years, 12, 31)
    prices = market.get("prices", {})
    out: list[dict] = []
    for cls, amount in amounts.items():
        if amount <= 0:
            continue
        if cls in ("reserva", "selic"):
            prefix = "Reserva: " if cls == "reserva" else ""
            out.append(_line(cls, prefix + "Tesouro Selic (ou CDB 100% do CDI com liquidez diária)", amount,
                             note="No Tesouro Direto dá para comprar frações do título."))
        elif cls in ("ipca", "pre"):
            kind, label = ("IPCA+", "IPCA + ") if cls == "ipca" else ("Prefixado", "")
            bond = pick_bond(market.get("bonds", []), kind, end)
            if bond:
                rate = f"{bond['buy_rate']:.2f}".replace(".", ",")
                out.append(_line(cls, bond["bond"], amount, note=f"Taxa de {bond['date']}: {label}{rate}% a.a. "
                                                                 f"Vence em {bond['maturity']}."))
            else:
                out.append(_line(cls, "Tesouro Selic (não há título deste tipo que vença no seu prazo)", amount))
        elif cls == "acoes":
            stocks = pick_assets(market.get("acoes", []), STOCK_COUNT[a.profile])
            core = amount if not stocks else amount * 0.4
            out.append(_line(cls, "BOVA11 (ETF do Ibovespa)", core, prices.get("BOVA11"),
                             "Base diversificada: várias empresas de uma vez."))
            for s in stocks:
                out.append(_line(cls, s["symbol"], (amount - core) / len(stocks), prices.get(s["symbol"]),
                                 f"Sinal da plataforma: {s.get('zone', '—')}. {s.get('sector') or ''}".strip()))
        elif cls == "fiis":
            fiis = pick_assets(market.get("fiis", []), FII_COUNT[a.profile])
            if not fiis:
                out.append(_line(cls, "FII diversificado (sem sinais calculados ainda)", amount))
            for f in fiis:
                out.append(_line(cls, f["symbol"], amount / len(fiis), prices.get(f["symbol"]),
                                 f"Sinal da plataforma: {f.get('zone', '—')}."))
        elif cls == "exterior":
            if a.exterior_via == "fora":
                usd = market.get("usdbrl")
                fx = f" (cerca de US$ {amount / usd:,.0f})".replace(",", ".") if usd else ""
                out.append(_line(cls, "VT (ações do mundo todo), em corretora no exterior", amount * 0.7,
                                 note=f"Remessa total da classe{fx}. Há IOF, spread de câmbio e IR de 15% sobre ganhos."))
                out.append(_line(cls, "BND (renda fixa dos EUA), em corretora no exterior", amount * 0.3,
                                 note="Parte menos volátil, em dólar. A plataforma não acompanha o preço."))
            else:
                out.append(_line(cls, "WRLD11", amount / 2, prices.get("WRLD11"),
                                 "Ações de vários países, comprado na B3."))
                out.append(_line(cls, "IVVB11", amount / 2, prices.get("IVVB11"), "S&P 500 (EUA), comprado na B3."))
        elif cls == "cripto":
            for symbol, share in (("BTCUSDT", 0.7), ("ETHUSDT", 0.3)):
                usd, fx = prices.get(symbol), market.get("usdbrl")
                out.append(_line(cls, symbol.removesuffix("USDT"), amount * share,
                                 usd * fx if usd and fx else None, "Fração é permitida.", whole=False))
    return out


def real_rates(history: dict) -> dict[str, tuple[float, float, float]]:
    """Retorno anual de longo prazo ACIMA da inflação (pessimista, base, otimista).

    Renda fixa e ações saem das janelas de 10 anos do histórico. Em ações o histórico é puxado para 5%,
    com tetos, para não repetir um período excepcional. FIIs e cripto não têm histórico longo: são hipóteses.
    """
    cdi = history.get("cdi")
    selic = (cdi["p10"], cdi["p50"], cdi["p90"]) if cdi else (0.02, 0.045, 0.06)

    def equity(key: str) -> tuple[float, float, float]:
        h = history.get(key)
        if not h:
            return (-0.02, 0.05, 0.09)
        # tetos: o pessimista nunca supera a inflação e um período excepcional não vira regra
        base = min((h["p50"] + 0.05) / 2, 0.06)
        return (min(h["p10"], 0.0), base, max(min((h["p90"] + 0.05) / 2, 0.09), base))

    return {"reserva": selic, "selic": selic, "ipca": (0.04, 0.05, 0.06), "pre": selic,
            "acoes": equity("ibov"), "fiis": (0.01, 0.05, 0.07), "exterior": equity("sp500_brl"),
            "cripto": (-0.20, 0.03, 0.10)}


def yearly_rates(market: dict, horizon: int) -> dict[str, list[list[float]]]:
    """classe -> cenário -> retorno NOMINAL de cada ano.

    Juros e inflação seguem o Focus nos anos que ele cobre. A taxa de um título vale até o vencimento;
    depois o dinheiro é reaplicado na taxa de longo prazo.
    """
    this_year = date.today().year
    long = real_rates(market.get("history", {}))
    out: dict[str, list[list[float]]] = {c: [[], [], []] for c in long}
    for y in range(horizon):
        year = this_year + 1 + y
        ipca = market.get("focus_ipca", {}).get(year, LONG_INFLATION)
        selic = market.get("focus_selic", {}).get(year)
        for cls, reals in long.items():
            for i, real in enumerate(reals):
                rate = (1 + real) * (1 + ipca) - 1
                if cls in ("reserva", "selic", "pre") and selic is not None:
                    rate = selic + (-0.015, 0.0, 0.01)[i]
                bond = market.get("contracted", {}).get(cls)
                if bond and year <= bond["until"]:
                    rate = bond["rate"] if cls == "pre" else (1 + bond["rate"]) * (1 + ipca) - 1
                out[cls][i].append(rate - (TREASURY_FEE if cls in ("ipca", "pre") else 0.0))
    return out


def tax_rate(cls: str, months_held: int) -> float:
    """Alíquota efetiva sobre o ganho no resgate."""
    if cls in ("reserva", "selic", "ipca", "pre"):
        return tax.regressive_rate(max(months_held, 1) * 30)
    if cls == "fiis":
        return 0.20 * FII_PRICE_SHARE
    return 0.15


def simulate_class(cls: str, initial: float, monthly: float, rates: list[float]) -> list[tuple[float, float, float]]:
    """(investido, saldo bruto, saldo líquido de IR) ao fim de cada ano. Cada aporte tem seu próprio prazo."""
    index = [1.0]
    for annual in rates:
        step = (1 + annual) ** (1 / 12)
        for _ in range(12):
            index.append(index[-1] * step)
    out = []
    for end in range(12, len(index), 12):
        lots = [(initial, 0)] if initial else []
        lots += [(monthly, m) for m in range(1, end + 1)] if monthly else []
        invested = gross = due = 0.0
        for value, start in lots:
            now = value * index[end] / index[start]
            invested += value
            gross += now
            due += tax_rate(cls, end - start) * max(now - value, 0.0)
        out.append((invested, gross, gross - due))
    return out


def project(a: Answers, weights: dict[str, float], market: dict) -> list[dict]:
    share = reserve_share(a)
    parts = {c: w * (1 - share) for c, w in weights.items()}
    if share:
        parts["reserva"] = share
    table = yearly_rates(market, a.horizon_years)
    runs = {c: [simulate_class(c, a.initial * p, a.monthly * p, table[c][i]) for i in range(3)]
            for c, p in parts.items()}
    this_year = date.today().year
    prices = 1.0
    invested_today = a.initial
    out = []
    for y in range(a.horizon_years):
        inflation = market.get("focus_ipca", {}).get(this_year + 1 + y, LONG_INFLATION)
        mid_year = prices * (1 + inflation) ** 0.5
        prices *= 1 + inflation
        row = {"year": y + 1, "invested": round(sum(r[1][y][0] for r in runs.values()), 2)}
        invested_today += a.monthly * 12 / mid_year  # aportes do ano, pelo preço do meio do ano
        row["invested_today"] = round(invested_today, 2)
        for i, name in enumerate(SCENARIOS):
            row[name] = round(sum(r[i][y][2] for r in runs.values()), 2)
        row["base_today"] = round(row["base"] / prices, 2)
        row["pessimista_today"] = round(row["pessimista"] / prices, 2)
        row["tax"] = round(sum(r[1][y][1] - r[1][y][2] for r in runs.values()), 2)
        row["reserve"] = round(runs["reserva"][1][y][2], 2) if share else 0.0
        out.append(row)
    return out


def warnings(a: Answers, weights: dict[str, float]) -> list[str]:
    out = ["Nenhum plano garante lucro. Revise uma vez por ano e reequilibre os percentuais."]
    if a.drop_reaction == "vendo" and a.profile != "conservador":
        out.append("Você disse que venderia numa queda de 20%: isso combina mais com o perfil conservador.")
    if a.horizon_years <= 4 and a.profile != "conservador":
        out.append("Prazo curto: reduzimos ações, FIIs, exterior e cripto, porque pode não haver tempo de recuperar quedas.")
    if weights.get("cripto"):
        out.append("Cripto pode perder a maior parte do valor. Trate como aposta.")
    return out


def pgbl(a: Answers) -> dict | None:
    if a.gross_income <= 0:
        return None
    yearly = a.gross_income * 12
    limit = tax.pgbl_deduction_limit(yearly)
    return {"limit_year": round(limit, 2), "refund_year": round(tax.pgbl_refund(limit, yearly), 2)}


def diversification(weights: dict[str, float], share: float, positions: list[dict]) -> list[dict]:
    """Alvo do plano contra a carteira importada da B3 (se houver)."""
    target = {c: w * (1 - share) for c, w in weights.items()}
    # a tela Carteira não separa IPCA+ de prefixado, e trata Tesouro Selic como reserva
    target["renda_fixa_longa"] = target.pop("ipca", 0) + target.pop("pre", 0)
    target["reserva"] = target.pop("selic", 0) + share
    if "acoes" in target:
        target["acoes_brasil"] = target.pop("acoes")
    names = {"reserva": "Pós-fixado / reserva", "renda_fixa_longa": "Renda fixa (IPCA+ e prefixado)",
             "acoes_brasil": LABELS["acoes"], "fiis": LABELS["fiis"], "exterior": LABELS["exterior"],
             "cripto": LABELS["cripto"], "previdencia": "Previdência", "outros": "Outros"}
    values: dict[str, float] = {}
    for p in positions:
        values[p["asset_class"]] = values.get(p["asset_class"], 0.0) + p["value"]
    total = sum(values.values())
    out = []
    for cls in sorted(set(target) | set(values), key=lambda c: -target.get(c, 0)):
        goal = target.get(cls, 0.0)
        now = values.get(cls, 0.0) / total if total else None
        action = None
        if now is not None:
            action = "aportar aqui" if goal - now > 0.05 else "parar de aportar" if now - goal > 0.05 else "ok"
        out.append({"label": names.get(cls, cls), "target": round(goal, 4),
                    "current": None if now is None else round(now, 4), "action": action})
    return out


# Produtos da tabela de taxas (tela Início) que cada classe do plano usa
FEE_PRODUCTS = {"reserva": ("tesouro",), "selic": ("tesouro",), "ipca": ("tesouro",), "pre": ("tesouro",),
                "acoes": ("acoes", "etfs"), "fiis": ("fiis",), "cripto": ("cripto",)}
COST_TYPES = ("corretagem", "custodia")


def plan_products(a: Answers, weights: dict[str, float]) -> list[str]:
    classes = set(weights) | ({"reserva"} if reserve_share(a) else set())
    products = {p for c in classes for p in FEE_PRODUCTS.get(c, ())}
    if "exterior" in classes:
        products.add("exterior" if a.exterior_via == "fora" else "etfs")
    return sorted(products)


def where_to_invest(a: Answers, weights: dict[str, float], institutions: list[dict], limit: int = 5) -> dict:
    """Ordena as instituições pelas taxas salvas nos produtos que o plano usa.

    Conta corretagem e custódia desses produtos (e mensalidade da conta). Primeiro quem tem taxa publicada
    para mais produtos do plano, depois quem cobra menos delas; no empate, a de maior ativo total (Banco Central).
    """
    products = plan_products(a, weights)
    rows = []
    for i in institutions:
        fees = [f for f in i.get("fees", []) if (f["product"] in products and f["fee_type"] in COST_TYPES)
                or (f["product"] == "conta" and f["fee_type"] == "mensalidade")]
        covered = {f["product"] for f in fees} & set(products)
        if not covered:
            continue
        paid = [f for f in fees if not f["is_free"]]
        rows.append({
            "slug": i["slug"], "name": i["name"], "kind": i["kind"], "site": i["site"], "fees_url": i.get("fees_url"),
            "paid": len(paid), "covered": len(covered), "missing": [p for p in products if p not in covered],
            "fees": sorted(({k: f[k] for k in ("product", "fee_type", "value_text", "is_free")} for f in fees),
                           key=lambda f: (f["is_free"], f["product"])),
            "total_assets": float(i["total_assets"]) if i.get("total_assets") is not None else None,
            "bc_since": str(i["bc_since"]) if i.get("bc_since") else None,
        })
    rows.sort(key=lambda r: (-r["covered"], r["paid"], -(r["total_assets"] or 0), r["name"]))
    return {"products": products, "ranking": rows[:limit], "with_fees": len(rows), "total": len(institutions)}


def build(a: Answers, market: dict, positions: list[dict]) -> dict:
    weights = allocation(a)
    share = reserve_share(a)

    def split(total: float) -> dict[str, float]:
        return {"reserva": total * share, **{c: total * (1 - share) * w for c, w in weights.items()}}

    rates = yearly_rates(market, a.horizon_years)
    average = {LABELS[c]: [(_compound(rates[c][i])) for i in range(3)] for c in weights}
    return {
        "allocation": [{"asset_class": c, "label": LABELS[c], "weight": w, "risk": RISK[c], "why": WHY[c]}
                       for c, w in sorted(weights.items(), key=lambda kv: -kv[1])],
        "reserve": {"share": share, "from_initial": round(a.initial * share, 2),
                    "monthly": round(a.monthly * share, 2)} if share else None,
        "today": shopping_list(a, split(a.initial), market),
        "monthly": shopping_list(a, split(a.monthly), market),
        "projection": project(a, weights, market),
        "rates": average,
        "history": market.get("history", {}),
        "pgbl": pgbl(a),
        "warnings": warnings(a, weights),
        "diversification": diversification(weights, share, positions),
        "where": where_to_invest(a, weights, market.get("institutions", [])),
    }


def _compound(rates: list[float]) -> float:
    total = 1.0
    for r in rates:
        total *= 1 + r
    return total ** (1 / len(rates)) - 1
