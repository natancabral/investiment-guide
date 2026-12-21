"""Plano de Ação: carteira modelo por perfil, lista de compras e projeção de 1 a 30 anos.

Regras fixas e transparentes, para estudo. Não é recomendação e não garante lucro.
Os percentuais e hipóteses são escolhas deste projeto: ajuste aqui.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np

from analyzer.planner import rules, tax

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
SELIC_SPREAD = (-0.015, 0.0, 0.01)  # Selic do cenário: pessimista 1,5 p.p. abaixo, otimista 1 p.p. acima
GLIDE_YEARS = 5            # depois do último ano do Focus, juro real e inflação convergem ao longo prazo nesse prazo
FII_PRICE_SHARE = 0.30     # parte do ganho do FII que vem da cota (20% de IR); o resto é rendimento isento
LOCK_MONTHS = 12           # aportes deste período ainda compram o título à taxa de hoje; os seguintes, à de longo prazo
STOCK_PICK_SHARE = 0.6     # parte de "Ações Brasil" em ações avulsas (o resto em BOVA11), como na lista de compras
SELL_MONTHS = 12           # para aproveitar a isenção mensal, o resgate é espalhado em 12 meses
TILT_RANGE = 0.02          # a inclinação é total com 2 p.p. acima (ou abaixo) do juro real normal
MAX_TILT = 0.30            # no máximo 30% de ações e FIIs vão para o IPCA+ (ou 30% do IPCA+ vai para ações)
# Impostos, isenções, IOF, custódia, taxas dos ETFs, inflação de longo prazo e juro real normal ficam na tabela
# plan_rules (planner/rules.py), conferida toda semana.
MC_PATHS = 1000
# Simulação: de onde vem a oscilação de cada classe (série histórica, multiplicador)
DEVIATION = {"reserva": ("cdi", 1.0), "selic": ("cdi", 1.0), "pre": ("cdi", 1.0), "ipca": ("cdi", 1.0),
             "acoes": ("ibov", 1.0), "fiis": ("ibov", 0.6), "exterior": ("sp500_brl", 1.0), "cripto": ("ibov", 3.0)}
# Marcação a mercado de IPCA+ e prefixado na simulação: o juro do título oscila em volta da taxa contratada
YIELD_VOL = 0.012          # desvio do juro do título em 12 meses (1,2 ponto)
YIELD_EQUITY_CORR = 0.5    # o juro tende a subir quando a bolsa cai (crises no Brasil)
YIELD_REVERSION = 0.03     # a cada mês o juro volta 3% do caminho até a taxa contratada
# Testes de estresse: perda imediata de cada classe; IPCA+ e prefixado perdem pela alta de juros e pelo prazo
RATE_SHOCK = 0.015
STRESS = (
    ("Crise na bolsa", "Bolsa cai 50%, FIIs 30%, exterior 15% e cripto 70%",
     {"acoes": -0.50, "fiis": -0.30, "exterior": -0.15, "cripto": -0.70}, 0.0),
    ("Alta de juros", "Juro dos títulos sobe 1,5 ponto e FIIs caem 10%", {"fiis": -0.10}, RATE_SHOCK),
    ("Crise no Brasil", "Os dois juntos; o dólar sobe e segura o exterior",
     {"acoes": -0.50, "fiis": -0.30, "exterior": 0.0, "cripto": -0.70}, RATE_SHOCK),
)
# Tipo de cada FII acompanhado: a lista de compras escolhe no máximo um por tipo
FII_KIND = {"MXRF11": "papel", "KNCR11": "papel", "KNIP11": "papel", "CPTS11": "papel", "IRDM11": "papel",
            "RECR11": "papel", "HGCR11": "papel", "KNSC11": "papel", "HGLG11": "logística", "BTLG11": "logística",
            "XPLG11": "logística", "VILG11": "logística", "LVBI11": "logística", "KNRI11": "híbrido",
            "VISC11": "shopping", "XPML11": "shopping", "HSML11": "shopping", "HGRU11": "renda urbana",
            "PVBI11": "lajes", "HGRE11": "lajes"}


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
    max_drop: float | None = None     # maior queda que aguenta ver sem vender (0.15 = 15%); None = não sabe
    gross_income: float = 0.0         # opcional, só para o desconto do PGBL


def reserve_share(a: Answers) -> float:
    if not a.reserve:
        return 0.0
    return RESERVE_PCT[a.profile] if a.reserve_pct is None else a.reserve_pct


def horizon_factor(years: int) -> float:
    """Quanto do risco do perfil se mantém conforme o prazo."""
    return {1: 0.0, 2: 0.4, 3: 0.7, 4: 0.85}.get(years, 1.0)


def tilt(market: dict | None) -> dict | None:
    """Quanto o juro real do IPCA+ de hoje desloca a carteira entre ações/FIIs e IPCA+.

    Juro real alto (acima do normal, regra juro_real_neutro) paga sem risco de bolsa o que as ações rendem no típico do histórico:
    parte de ações e FIIs vai para o IPCA+. Juro real baixo faz o contrário. Só vale com um IPCA+ que vença no prazo.
    """
    bond = (market or {}).get("contracted", {}).get("ipca")
    if not bond:
        return None
    neutral = rules.value("juro_real_neutro")
    strength = max(-1.0, min(1.0, (bond["rate"] - neutral) / TILT_RANGE))
    return {"ipca_real": bond["rate"], "neutral": neutral, "strength": round(strength, 3),
            "moved": round(abs(strength) * MAX_TILT, 4),
            "equity_real": real_rates((market or {}).get("history", {}))["acoes"][1]}


def allocation(a: Answers, market: dict | None = None) -> dict[str, float]:
    ext = EXTERIOR[a.profile][a.exterior]
    crp = CRIPTO[a.profile] if a.cripto else 0.0
    weights = {k: v * (1 - ext - crp) for k, v in BASE[a.profile].items()}
    weights["exterior"], weights["cripto"] = ext, crp
    t = tilt(market)
    if t and t["strength"] > 0:
        for k in ("acoes", "fiis"):
            moved = weights[k] * t["moved"]
            weights[k] -= moved
            weights["ipca"] += moved
    elif t and t["strength"] < 0:
        moved = weights["ipca"] * t["moved"]
        weights["ipca"] -= moved
        weights["acoes"] += moved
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


def years_left(bond: dict, months_from_now: float = 0.0) -> float:
    """Anos até o vencimento do título contratado."""
    maturity = date.fromisoformat(bond["maturity"]) if bond.get("maturity") else date(bond["until"], 12, 31)
    return max((maturity - date.today()).days / 365.25 - months_from_now / 12, 0.0)


def bond_shock(bond: dict, shock: float) -> float:
    """Variação de preço de um título sem cupom quando o juro sobe `shock`."""
    return ((1 + bond["rate"]) / (1 + bond["rate"] + shock)) ** years_left(bond) - 1


def _total(weights: dict[str, float], share: float) -> dict[str, float]:
    """Pesos sobre o patrimônio todo, contando a reserva (que não cai)."""
    return {**{c: w * (1 - share) for c, w in weights.items()}, **({"reserva": share} if share else {})}


def stress(weights: dict[str, float], share: float, market: dict) -> list[dict]:
    """Queda imediata da carteira inteira em cada cenário de estresse (fração negativa)."""
    total = _total(weights, share)
    out = []
    for name, detail, losses, shock in STRESS:
        per = dict(losses)
        if shock:
            for cls, bond in market.get("contracted", {}).items():
                per[cls] = bond_shock(bond, shock)
        out.append({"name": name, "detail": detail,
                    "drop": round(sum(w * per.get(c, 0.0) for c, w in total.items()), 4),
                    "by_class": {c: round(per[c], 4) for c in per if total.get(c)}})
    return out


def _worst(weights: dict[str, float], share: float, market: dict) -> float:
    return -min(s["drop"] for s in stress(weights, share, market))


def with_bond(market: dict, cls: str, bond: dict) -> dict:
    """Cópia do mercado usando outro título para a classe (taxa contratada e lista de compras)."""
    contracted = {**market.get("contracted", {}),
                  cls: {"rate": bond["buy_rate"] / 100, "until": int(bond["maturity"][:4]), "maturity": bond["maturity"]}}
    return {**market, "contracted": contracted, "chosen": {**market.get("chosen", {}), cls: bond}}


def _ipca_options(market: dict, horizon_end: date) -> list[dict]:
    return sorted((b for b in market.get("bonds", []) if b["bond"].startswith("Tesouro IPCA+ ") and b.get("buy_price")
                   and "Semestrais" not in b["bond"] and date.fromisoformat(b["maturity"]) <= horizon_end),
                  key=lambda b: b["maturity"], reverse=True)


def fit_to_drop(a: Answers, weights: dict[str, float], market: dict) -> tuple[dict[str, float], dict, dict | None]:
    """Ajusta a carteira à queda máxima que a pessoa aguenta, olhando o pior cenário de estresse.

    1º troca o IPCA+ longo por um vencimento mais curto (oscila menos e quase não perde taxa); 2º, se ainda não
    couber, reduz na mesma proporção tudo o que oscila e põe a diferença no Tesouro Selic.
    """
    if not a.max_drop:
        return weights, market, None
    share, limit = reserve_share(a), a.max_drop
    before = _worst(weights, share, market)
    info = {"limit": limit, "before": round(before, 4), "after": round(before, 4), "changes": []}
    if before <= limit:
        return weights, market, info
    end = date(date.today().year + a.horizon_years, 12, 31)
    current = market.get("contracted", {}).get("ipca")
    if current and weights.get("ipca"):
        best = None
        for bond in _ipca_options(market, end):
            if bond["maturity"] >= current.get("maturity", f"{current['until']}-12-31"):
                continue
            m2 = with_bond(market, "ipca", bond)
            w2 = allocation(a, m2)
            worst = _worst(w2, share, m2)
            if best is None or worst < best[0]:
                best = (worst, bond, m2, w2)
            if worst <= limit:
                best = (worst, bond, m2, w2)
                break
        if best and best[0] < before:
            _, bond, market, weights = best
            info["changes"].append(f"Trocamos o IPCA+ de {current['until']} pelo {bond['bond']}: vence antes, então "
                                   "o preço oscila menos quando os juros sobem, e a taxa é parecida.")
    worst = _worst(weights, share, market)
    if worst > limit:
        f = limit / worst
        weights = dict(weights)
        moved = 0.0
        for k in list(weights):
            if k != "selic":
                moved += weights[k] * (1 - f)
                weights[k] *= f
        weights["selic"] = weights.get("selic", 0.0) + moved
        info["changes"].append(f"Reduzimos {1 - f:.0%} de tudo o que oscila (ações, FIIs, IPCA+, prefixado, exterior "
                               "e cripto) e pusemos no Tesouro Selic.".replace(".0%", "%"))
    info["after"] = round(_worst(weights, share, market), 4)
    return {k: round(v, 4) for k, v in weights.items() if v > 0.00001}, market, info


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


def pick_fiis(candidates: list[dict], n: int) -> list[dict]:
    """FIIs de tipos diferentes (papel, logística, shopping...): o setor dos dados é o mesmo para todos."""
    return pick_assets([{**c, "sector": FII_KIND.get(c["symbol"], c["symbol"])} for c in candidates], n)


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
            bond = market.get("chosen", {}).get(cls) or pick_bond(market.get("bonds", []), kind, end)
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
            fiis = pick_fiis(market.get("fiis", []), FII_COUNT[a.profile])
            if not fiis:
                out.append(_line(cls, "FII diversificado (sem sinais calculados ainda)", amount))
            for f in fiis:
                out.append(_line(cls, f["symbol"], amount / len(fiis), prices.get(f["symbol"]),
                                 f"Sinal da plataforma: {f.get('zone', '—')}. Tipo: {f['sector']}."))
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


def macro_path(market: dict, horizon: int) -> list[tuple[float, float]]:
    """(inflação, Selic média) de cada ano projetado.

    Nos anos do Focus usa as medianas dele; a Selic do Focus é a de fim de ano, então a do ano é a média entre o
    fim do ano anterior e o deste. Depois do Focus, juro real e inflação convergem ao longo prazo em GLIDE_YEARS.
    """
    this_year = date.today().year
    f_ipca, f_selic = market.get("focus_ipca", {}), market.get("focus_selic", {})
    long_real = real_rates(market.get("history", {}))["selic"][1]
    last_i, last_s = max(f_ipca, default=None), max(f_selic, default=None)
    ref_real = (1 + f_selic[last_s]) / (1 + f_ipca.get(last_s, rules.value("inflacao_longo_prazo"))) - 1 if last_s else long_real
    prev_end = market.get("selic_now")
    out = []
    for year in range(this_year + 1, this_year + 1 + horizon):
        if year in f_ipca:
            ipca = f_ipca[year]
        else:
            w = min((year - last_i) / GLIDE_YEARS, 1.0) if last_i else 1.0
            ipca = f_ipca.get(last_i, rules.value("inflacao_longo_prazo")) * (1 - w) + rules.value("inflacao_longo_prazo") * w
        if year in f_selic:
            end = f_selic[year]
        else:
            w = min((year - last_s) / GLIDE_YEARS, 1.0) if last_s else 1.0
            end = (1 + ref_real * (1 - w) + long_real * w) * (1 + ipca) - 1
        out.append((ipca, end if prev_end is None else (prev_end + end) / 2))
        prev_end = end
    return out


def yearly_rates(market: dict, horizon: int, locked: bool = True,
                 fees: dict[str, float] | None = None) -> dict[str, list[list[float]]]:
    """classe -> cenário -> retorno NOMINAL de cada ano, já sem taxas de administração e custódia.

    locked=True: o dinheiro de hoje compra o título disponível, cuja taxa vale até o vencimento (depois, longo
    prazo). locked=False: compras futuras, que pagam a taxa de longo prazo e não a de hoje.
    """
    custody = rules.value("custodia_tesouro")
    fees = {"ipca": custody, "pre": custody} if fees is None else fees
    this_year = date.today().year
    long = real_rates(market.get("history", {}))
    contracted = market.get("contracted", {}) if locked else {}
    out: dict[str, list[list[float]]] = {c: [[], [], []] for c in long}
    for y, (ipca, selic) in enumerate(macro_path(market, horizon)):
        year = this_year + 1 + y
        for cls, reals in long.items():
            for i, real in enumerate(reals):
                rate = (1 + real) * (1 + ipca) - 1
                if cls in ("reserva", "selic", "pre"):
                    rate = selic + SELIC_SPREAD[i]
                bond = contracted.get(cls)
                if bond and year <= bond["until"]:
                    rate = bond["rate"] if cls == "pre" else (1 + bond["rate"]) * (1 + ipca) - 1
                out[cls][i].append(rate - fees.get(cls, 0.0))
    return out


def tax_rate(cls: str, months_held: int) -> float:
    """Alíquota efetiva sobre o ganho no resgate (isenções mensais ficam em _after_tax)."""
    if cls in ("reserva", "selic", "ipca", "pre"):
        days = max(months_held, 1) * 30
        key = "ir_rf_180" if days <= 180 else "ir_rf_360" if days <= 360 else "ir_rf_720" if days <= 720 else "ir_rf_long"
        return rules.value(key)
    if cls == "fiis":
        return rules.value("ir_fii_cota") * FII_PRICE_SHARE
    return rules.value({"exterior": "ir_exterior", "cripto": "ir_cripto"}.get(cls, "ir_acoes"))


def stock_share(profile: str) -> float:
    return STOCK_PICK_SHARE if STOCK_COUNT[profile] else 0.0


def class_fees(a: Answers) -> dict[str, float]:
    """Custo anual que sai do retorno: custódia do Tesouro e taxa de administração dos ETFs."""
    r = rules.value
    if a.exterior_via == "fora":
        ext = 0.7 * r("taxa_vt") + 0.3 * r("taxa_bnd")
    else:
        ext = (r("taxa_ivvb11") + r("taxa_wrld11")) / 2
    custody = r("custodia_tesouro")
    return {"reserva": custody, "selic": custody, "ipca": custody, "pre": custody,
            "acoes": (1 - stock_share(a.profile)) * r("taxa_bova11"), "exterior": ext}


def _index(growth: np.ndarray) -> np.ndarray:
    """Fatores mensais (caminhos, meses) -> índice acumulado (caminhos, meses + 1), começando em 1."""
    return np.concatenate([np.ones((growth.shape[0], 1)), np.cumprod(growth, axis=1)], axis=1)


def _monthly(rates: list[float]) -> np.ndarray:
    return np.repeat((1 + np.asarray(rates, float)) ** (1 / 12), 12)[None, :]


def _lots(cls: str, initial: float, monthly: float, locked: np.ndarray, later: np.ndarray,
          entry: float = 0.0, mtm: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(investido, saldo bruto, IR devido) por caminho, ao fim de cada ano: arrays (caminhos, anos).

    Cada aporte tem seu prazo de IR e sua taxa: os dos primeiros LOCK_MONTHS meses crescem por `locked`
    (título de hoje); os seguintes, por `later`. `entry` é o custo de entrada (câmbio) sobre cada aporte.
    `mtm` (caminhos, meses + 1) é o fator de marcação a mercado do título de hoje antes do vencimento.
    """
    paths, months = locked.shape[0], locked.shape[1] - 1
    values = np.full(months + 1, float(monthly))
    values[0] = initial
    rates = np.array([tax_rate(cls, m) for m in range(months + 1)])
    invested, gross, due = [], [], []
    for end in range(12, months + 1, 12):
        starts = np.arange(end + 1)
        early = starts < LOCK_MONTHS
        held = locked[:, [end]] * (1.0 if mtm is None else mtm[:, [end]])
        growth = np.where(early, held / locked[:, :end + 1], later[:, [end]] / later[:, :end + 1])
        v = values[:end + 1]
        now = v * (1 - entry) * growth
        invested.append(np.full(paths, v.sum()))
        gross.append(now.sum(axis=1))
        due.append((rates[end - starts] * np.maximum(now - v, 0.0)).sum(axis=1))
    return np.array(invested).T, np.array(gross).T, np.array(due).T


def _path_value(initial: float, monthly: float, locked: np.ndarray, later: np.ndarray, entry: float = 0.0,
                mtm: np.ndarray | None = None) -> np.ndarray:
    """Saldo bruto de cada mês (caminhos, meses + 1), para medir a queda no caminho."""
    months = locked.shape[1] - 1
    values = np.full(months + 1, float(monthly))
    values[0] = initial
    early = np.arange(months + 1) < LOCK_MONTHS
    held = np.cumsum(np.where(early, values / locked, 0.0), axis=1) * locked * (1.0 if mtm is None else mtm)
    bought_later = np.cumsum(np.where(early, 0.0, values / later), axis=1) * later
    return (held + bought_later) * (1 - entry)


def max_drawdown(value: np.ndarray, contrib: np.ndarray) -> np.ndarray:
    """Maior queda do extrato em cada caminho, sem contar os aportes (como a cota de um fundo)."""
    prev = value[:, :-1]
    ret = np.where(prev > 0, (value[:, 1:] - contrib[1:]) / np.where(prev > 0, prev, 1.0), 1.0)
    nav = np.cumprod(ret, axis=1)
    return -(nav / np.maximum.accumulate(np.maximum(nav, 1.0), axis=1) - 1).min(axis=1).clip(max=0.0)


def _yield_moves(rng: np.random.Generator, equity_dev: np.ndarray, months: int) -> np.ndarray:
    """Desvio do juro do título em relação à taxa contratada, mês a mês (caminhos, meses + 1)."""
    paths = equity_dev.shape[0]
    z_eq = -equity_dev / max(float(equity_dev.std()), 1e-9)
    z = rng.standard_normal((paths, months))
    shocks = YIELD_VOL / 12 ** 0.5 * (YIELD_EQUITY_CORR * z_eq + (1 - YIELD_EQUITY_CORR ** 2) ** 0.5 * z)
    out = np.zeros((paths, months + 1))
    for t in range(1, months + 1):
        out[:, t] = out[:, t - 1] * (1 - YIELD_REVERSION) + shocks[:, t - 1]
    return out


def _after_tax(cls: str, gross: np.ndarray, due: np.ndarray, profile: str) -> np.ndarray:
    """Saldo líquido. Ações avulsas e cripto têm isenção para vendas mensais pequenas: com o resgate espalhado
    em SELL_MONTHS meses, o ganho da parte que cabe no limite não paga IR."""
    share = {"acoes": stock_share(profile), "cripto": 1.0}.get(cls, 0.0)
    if not share:
        return gross - due
    limit = rules.value("isencao_acoes_mes" if cls == "acoes" else "isencao_cripto_mes")
    exempt = np.minimum(1.0, limit * SELL_MONTHS / np.maximum(gross * share, 1e-9))
    return gross - due * (1 - share * exempt)


def simulate_class(cls: str, initial: float, monthly: float, rates: list[float]) -> list[tuple[float, float, float]]:
    """(investido, saldo bruto, saldo líquido de IR) ao fim de cada ano, sem isenções. Cada aporte tem seu prazo."""
    idx = _index(_monthly(rates))
    inv, gross, due = _lots(cls, initial, monthly, idx, idx)
    return [(float(i), float(g), float(g - d)) for i, g, d in zip(inv[0], gross[0], due[0], strict=True)]


def _parts(a: Answers, weights: dict[str, float]) -> dict[str, float]:
    share = reserve_share(a)
    parts = {c: w * (1 - share) for c, w in weights.items()}
    if share:
        parts["reserva"] = share
    return parts


def _entry(a: Answers) -> dict[str, float]:
    """IOF da remessa e spread de câmbio sobre cada aporte enviado para fora."""
    cost = rules.value("iof_remessa") + rules.value("spread_cambio")
    return {"exterior": cost} if a.exterior_via == "fora" else {}


def project(a: Answers, weights: dict[str, float], market: dict) -> list[dict]:
    parts = _parts(a, weights)
    fees, entry = class_fees(a), _entry(a)
    now_rates = yearly_rates(market, a.horizon_years, True, fees)
    later_rates = yearly_rates(market, a.horizon_years, False, fees)
    runs: dict[str, list[tuple[np.ndarray, np.ndarray, np.ndarray]]] = {}
    for c, p in parts.items():
        runs[c] = []
        for i in range(3):
            inv, gross, due = _lots(c, a.initial * p, a.monthly * p, _index(_monthly(now_rates[c][i])),
                                    _index(_monthly(later_rates[c][i])), entry.get(c, 0.0))
            runs[c].append((inv[0], gross[0], _after_tax(c, gross, due, a.profile)[0]))
    prices = 1.0
    invested_today = a.initial
    out = []
    for y, (inflation, _) in enumerate(macro_path(market, a.horizon_years)):
        mid_year = prices * (1 + inflation) ** 0.5
        prices *= 1 + inflation
        row = {"year": y + 1, "invested": round(float(sum(r[1][0][y] for r in runs.values())), 2)}
        invested_today += a.monthly * 12 / mid_year  # aportes do ano, pelo preço do meio do ano
        row["invested_today"] = round(invested_today, 2)
        for i, name in enumerate(SCENARIOS):
            row[name] = round(float(sum(r[i][2][y] for r in runs.values())), 2)
        row["base_today"] = round(row["base"] / prices, 2)
        row["pessimista_today"] = round(row["pessimista"] / prices, 2)
        row["tax"] = round(float(sum(r[1][1][y] - r[1][2][y] for r in runs.values())), 2)
        row["reserve"] = round(float(runs["reserva"][1][2][y]), 2) if "reserva" in runs else 0.0
        out.append(row)
    return out


def monte_carlo(a: Answers, weights: dict[str, float], market: dict, paths: int = MC_PATHS,
                seed: int = 7) -> dict | None:
    """Mil futuros possíveis, em dinheiro de hoje e já sem IR.

    A tendência de cada classe é a do cenário base (Focus, títulos de hoje, longo prazo); a oscilação vem do
    histórico desde 2004, sorteando blocos de 12 meses (mantém juntos juros, inflação, bolsa e dólar do mesmo
    período). Títulos comprados hoje rendem a taxa contratada até o vencimento, mas antes disso o extrato mostra
    o preço de mercado: o juro do título oscila (e sobe junto com quedas da bolsa). Mede também a maior queda
    do extrato no caminho.
    """
    hist = market.get("monthly") or {}
    if len(hist.get("ipca", [])) < 36:
        return None
    horizon, months = a.horizon_years, 12 * a.horizon_years
    cols = {k: np.asarray(v, float) for k, v in hist.items()}
    dev = {}
    for k in ("cdi", "ibov", "sp500_brl"):
        real = (1 + cols[k]) / (1 + cols["ipca"]) - 1
        dev[k] = real - real.mean()
    dev_ipca = cols["ipca"] - cols["ipca"].mean()
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(dev_ipca) - 11, size=(paths, horizon))
    rows = (starts[:, :, None] + np.arange(12)).reshape(paths, months)
    path = macro_path(market, horizon)
    yearly_ipca = np.repeat([i for i, _ in path], 12)
    ipca_m = (1 + yearly_ipca) ** (1 / 12) - 1 + dev_ipca[rows]
    deflator = _index(1 + ipca_m)
    fees, entry = class_fees(a), _entry(a)
    tables = {True: yearly_rates(market, horizon, True, fees), False: yearly_rates(market, horizon, False, fees)}
    year_of_month = date.today().year + 1 + np.arange(months) // 12
    yields = _yield_moves(rng, dev["ibov"][rows], months)
    elapsed = np.arange(months + 1)
    total = np.zeros((paths, horizon))
    contrib = np.full(months + 1, float(a.monthly))
    contrib[0] = a.initial
    value = np.zeros((paths, months + 1))
    for c, p in _parts(a, weights).items():
        src, scale = DEVIATION[c]
        noise = dev[src][rows] * scale
        grown = {}
        for locked, table in tables.items():
            nominal = np.repeat(table[c][1], 12)
            real = ((1 + nominal) / (1 + yearly_ipca)) ** (1 / 12) - 1
            g = (1 + real + noise) * (1 + ipca_m)
            bond = market.get("contracted", {}).get(c) if locked else None
            if bond:
                inside = year_of_month <= bond["until"]
                if c == "pre":
                    g[:, inside] = ((1 + nominal[inside]) ** (1 / 12))[None, :]
                else:
                    g[:, inside] = (1 + real[inside]) * (1 + ipca_m[:, inside])
            grown[locked] = _index(np.maximum(g, 1e-6))
        bond = market.get("contracted", {}).get(c)
        mtm = None
        if bond:
            left = np.maximum(years_left(bond) - elapsed / 12, 0.0)
            mtm = ((1 + bond["rate"]) / np.maximum(1 + bond["rate"] + yields, 0.5)) ** left
        _, gross, due = _lots(c, a.initial * p, a.monthly * p, grown[True], grown[False], entry.get(c, 0.0), mtm)
        total += _after_tax(c, gross, due, a.profile)
        value += _path_value(a.initial * p, a.monthly * p, grown[True], grown[False], entry.get(c, 0.0), mtm)
    drops = max_drawdown(value, contrib)
    ends = np.arange(12, months + 1, 12)
    real_net = total / deflator[:, ends]
    real_in = np.cumsum(contrib / deflator, axis=1)[:, ends]
    q = np.percentile(real_net, [10, 50, 90], axis=0)
    return {
        "paths": paths,
        "years": [{"year": y + 1, "p10": round(float(q[0, y]), 2), "p50": round(float(q[1, y]), 2),
                   "p90": round(float(q[2, y]), 2)} for y in range(horizon)],
        "prob_real_gain": round(float((real_net[:, -1] > real_in[:, -1]).mean()), 3),
        "prob_nominal_loss": round(float((total[:, -1] < contrib.sum()).mean()), 3),
        "max_drop": {"p50": round(float(np.percentile(drops, 50)), 4), "p90": round(float(np.percentile(drops, 90)), 4)},
        "prob_drop_over_limit": round(float((drops > a.max_drop).mean()), 3) if a.max_drop else None,
    }


def warnings(a: Answers, weights: dict[str, float], market: dict | None = None, items: list[dict] | None = None,
             mc: dict | None = None) -> list[str]:
    market, items = market or {}, items or []
    out = ["Nenhum plano garante lucro. Revise uma vez por ano e reequilibre os percentuais."]
    if a.drop_reaction == "vendo" and a.profile != "conservador" and not a.max_drop:
        out.append("Você disse que venderia numa queda de 20%: isso combina mais com o perfil conservador.")
    if a.horizon_years <= 4 and a.profile != "conservador":
        out.append("Prazo curto: reduzimos ações, FIIs, exterior e cripto, porque pode não haver tempo de recuperar quedas.")
    if not a.reserve:
        out.append("Você não separou uma reserva. Sem ela, uma emergência pode obrigar a vender justamente numa queda; "
                   "o comum é guardar de 6 a 12 meses de gastos no Tesouro Selic ou num CDB com liquidez diária.")
    if a.exterior == "nao" and a.horizon_years >= 5:
        out.append("Sem nada no exterior, todo o dinheiro depende do Brasil e do real. Uma parte em outros países "
                   "costuma subir quando o real cai, o que amortece as crises daqui.")
    fiis = sorted({i["name"] for i in items if i["asset_class"] == "fiis" and i["name"] in FII_KIND})
    if weights.get("fiis") and len(fiis) == 1:
        out.append(f"Só um FII ({fiis[0]}): se ele tiver um problema, toda a parte de FIIs sofre. Faltam FIIs de "
                   "outros tipos na sua lista acompanhada.")
    if fiis and all(FII_KIND[f] == "papel" for f in fiis):
        out.append("Todos os FIIs escolhidos são de papel (dívidas imobiliárias, como CRIs): o rendimento depende de "
                   "juros e de crédito. Misturar com FIIs de imóveis (logística, shopping) diversifica.")
    end = date(date.today().year + a.horizon_years, 12, 31)
    for cls, bond in market.get("contracted", {}).items():
        if not weights.get(cls):
            continue
        maturity = date.fromisoformat(bond["maturity"]) if bond.get("maturity") else date(bond["until"], 12, 31)
        months = (end - maturity).days // 30
        if months >= 6:
            gap = f"{months} meses" if months < 24 else f"{months // 12} anos"
            name = "Tesouro IPCA+" if cls == "ipca" else "Tesouro Prefixado"
            out.append(f"O {name} do plano vence em {maturity:%m/%Y}, cerca de {gap} antes do fim do seu prazo: no "
                       "vencimento, reaplique o dinheiro (de preferência num título que vença perto da data em que vai usar).")
    if mc and a.max_drop and (mc.get("prob_drop_over_limit") or 0) >= 0.2:
        out.append(f"Mesmo ajustada, em {mc['prob_drop_over_limit']:.0%} das simulações o extrato cai mais que "
                   f"{a.max_drop:.0%} em algum momento. Os testes de estresse olham uma queda de uma vez; a simulação "
                   "soma as quedas de vários meses seguidos.")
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


# Produtos da tabela de taxas (tela Planejar > Bancos e corretoras) que cada classe do plano usa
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


def market_note(a: Answers, market: dict) -> dict | None:
    """Por que a carteira saiu diferente da divisão padrão do perfil."""
    t = tilt(market)
    if not t or not t["moved"]:
        return None
    rate, eq = f"{t['ipca_real'] * 100:.2f}".replace(".", ","), f"{t['equity_real'] * 100:.1f}".replace(".", ",")
    moved = f"{t['moved'] * 100:.0f}%"
    if t["strength"] > 0:
        text = (f"O IPCA+ que vence no seu prazo paga {rate}% acima da inflação, mais que o normal "
                f"({t['neutral'] * 100:.1f}%) e mais que o típico das ações no plano ({eq}%). Por isso {moved} do que "
                "iria para ações e FIIs foi para o IPCA+.").replace(".5%)", ",5%)")
    else:
        text = (f"O IPCA+ paga só {rate}% acima da inflação, menos que o normal ({t["neutral"] * 100:.1f}%). "
                f"Por isso {moved} do que iria para o IPCA+ foi para ações.").replace(".5%)", ",5%)")
    return {**t, "text": text}


def build(a: Answers, market: dict, positions: list[dict]) -> dict:
    token = rules.use(market.get("rules") or {})
    try:
        return _build(a, market, positions)
    finally:
        rules.reset(token)


def _build(a: Answers, market: dict, positions: list[dict]) -> dict:
    weights, market, fit = fit_to_drop(a, allocation(a, market), market)
    share = reserve_share(a)

    def split(total: float) -> dict[str, float]:
        return {"reserva": total * share, **{c: total * (1 - share) * w for c, w in weights.items()}}

    rates = yearly_rates(market, a.horizon_years, True, class_fees(a))
    average = {LABELS[c]: [(_compound(rates[c][i])) for i in range(3)] for c in weights}
    today, monthly = shopping_list(a, split(a.initial), market), shopping_list(a, split(a.monthly), market)
    mc = monte_carlo(a, weights, market)
    return {
        "allocation": [{"asset_class": c, "label": LABELS[c], "weight": w, "risk": RISK[c], "why": WHY[c]}
                       for c, w in sorted(weights.items(), key=lambda kv: -kv[1])],
        "reserve": {"share": share, "from_initial": round(a.initial * share, 2),
                    "monthly": round(a.monthly * share, 2)} if share else None,
        "today": today,
        "monthly": monthly,
        "projection": project(a, weights, market),
        "monte_carlo": mc,
        "stress": stress(weights, share, market),
        "fit": fit,
        "market_note": market_note(a, market),
        "macro_path": [{"year": date.today().year + 1 + y, "ipca": round(i, 4), "selic": round(s, 4)}
                       for y, (i, s) in enumerate(macro_path(market, a.horizon_years))],
        "rates": average,
        "history": market.get("history", {}),
        "pgbl": pgbl(a),
        "warnings": warnings(a, weights, market, today + monthly, mc),
        "diversification": diversification(weights, share, positions),
        "where": where_to_invest(a, weights, market.get("institutions", [])),
    }


def _compound(rates: list[float]) -> float:
    total = 1.0
    for r in rates:
        total *= 1 + r
    return total ** (1 / len(rates)) - 1
