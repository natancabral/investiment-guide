"""Contas de mercado brasileiro usadas no Plano de Ação: dias úteis, risco dos títulos, FIIs e renda.

Fórmulas conferidas com referências abertas:
- Tesouro sem cupom (PYield; brunogesserbrasil/Tesouro-Direto-): PU = VNA / (1 + taxa)^(du/252), com
  VNA = 1.000 no prefixado. Duration de Macaulay = du/252; modificada = Mac / (1 + taxa);
  convexidade = T (T + 1) / (1 + taxa)^2; DV01 = PU · D_mod · 0,0001. O VNA implícito do IPCA+ sai do preço.
- Dias úteis: base 252, calendário nacional (o mesmo da ANBIMA): feriados fixos + Carnaval, Paixão e
  Corpus Christi, móveis pela Páscoa.
- FIIs: DY 12 meses e P/VP do informe da CVM; preço-teto de Bazin = rendimento anual / 6%; o prêmio dos FIIs
  de imóveis é o DY menos o juro real da NTN-B longa (o aluguel é corrigido pela inflação); o dos de papel,
  o DY menos o CDI líquido de IR (o rendimento do FII é isento; os CRIs pagam CDI+ ou IPCA+).
- Renda: taxa segura de retirada com dados brasileiros desde 1968 (Ibovespa e poupança, método de Bengen)
  ficou entre 3,4% e 4,0% ao ano; 3,5% é a referência prudente e 4% a otimista.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import numpy as np

BAZIN_YIELD = 0.06
SAFE_WITHDRAWAL = (0.035, 0.04)
PVP_EXPENSIVE = 1.10
PVP_CHEAP = 0.90
FII_MIN_PREMIUM = 0.01     # FII de imóveis pagando menos de 1 ponto acima da NTN-B: pouco prêmio pelo risco
FIXED_HOLIDAYS = ((1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25))


def easter(year: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(year, month, (h + l - 7 * m + 114) % 31 + 1)


@lru_cache(maxsize=256)
def holidays(year: int) -> tuple[date, ...]:
    e = easter(year)
    moving = (e - timedelta(days=48), e - timedelta(days=47), e - timedelta(days=2), e + timedelta(days=60))
    # Consciência Negra (20/11) é feriado nacional desde 2024
    fixed = tuple(date(year, m, d) for m, d in FIXED_HOLIDAYS if (m, d) != (11, 20) or year >= 2024)
    return tuple(sorted(fixed + moving))


def business_days(start: date, end: date) -> int:
    """Dias úteis em [start, end), como na contagem do Tesouro."""
    if end <= start:
        return 0
    hol = [h for y in range(start.year, end.year + 1) for h in holidays(y)]
    return int(np.busday_count(start, end, holidays=hol))


def bond_risk(bond: dict, today: date | None = None) -> dict | None:
    """Risco de um título sem cupom ao preço de compra de hoje (por R$ 1.000 aplicados)."""
    if not bond.get("buy_rate") or not bond.get("maturity"):
        return None
    today = today or date.today()
    du = business_days(today, date.fromisoformat(bond["maturity"]))
    t, y = du / 252, bond["buy_rate"] / 100
    d_mod = t / (1 + y)
    convexity = t * (t + 1) / (1 + y) ** 2
    out = {
        "bond": bond["bond"], "maturity": bond["maturity"], "rate": y, "business_days": du,
        "duration": round(t, 2), "modified_duration": round(d_mod, 2), "convexity": round(convexity, 2),
        "dv01_per_1000": round(1000 * d_mod * 0.0001, 2),
        # +1 ponto no juro: conta exata e a aproximação por duration + convexidade
        "up_1pp": round(((1 + y) / (1 + y + 0.01)) ** t - 1, 4),
        "up_1pp_approx": round(-d_mod * 0.01 + 0.5 * convexity * 0.01 ** 2, 4),
        "down_1pp": round(((1 + y) / (1 + y - 0.01)) ** t - 1, 4),
    }
    price = bond.get("buy_price")
    if price:
        implied = price * (1 + y) ** t
        if bond["bond"].startswith("Tesouro IPCA+"):
            out["implied_vna"] = round(implied, 2)
        elif bond["bond"].startswith("Tesouro Prefixado"):
            out["price_check"] = round(implied / 1000 - 1, 4)  # ~0 quando o preço bate com a fórmula
    return out


def long_real_rate(bonds: list[dict]) -> float | None:
    """Juro real do Tesouro IPCA+ (sem cupom) de vencimento mais longo à venda."""
    ipca = [b for b in bonds if b["bond"].startswith("Tesouro IPCA+ ") and "Semestrais" not in b["bond"]
            and b.get("buy_rate")]
    best = max(ipca, key=lambda b: b["maturity"], default=None)
    return best["buy_rate"] / 100 if best else None


def fii_valuation(symbols: list[str], screener: list[dict], kinds: dict[str, str], ntnb_real: float | None,
                  cdi: float | None, prices: dict[str, float] | None = None,
                  price_date: str | None = None) -> list[dict]:
    """Preço-teto, P/VP e prêmio de cada FII.

    Usa o fechamento mais recente (o mesmo da lista de compras) quando houver; o rendimento de 12 meses e o
    valor patrimonial da cota vêm do informe da CVM, e DY e P/VP são recalculados nesse preço.
    """
    by = {r["ticker"]: r for r in screener}
    prices = prices or {}
    out = []
    for s in symbols:
        r = by.get(s)
        if not r or not r.get("dy_12m") or not r.get("preco"):
            continue
        income = r["dy_12m"] * r["preco"]              # rendimento pago por cota nos últimos 12 meses
        book = r["preco"] / r["pvp"] if r.get("pvp") else None   # valor patrimonial da cota
        price = prices.get(s) or r["preco"]
        dy, pvp = income / price, (price / book if book else None)
        paper = kinds.get(s) == "papel" or r.get("tipo") == "papel"
        ref, ref_name = (cdi, "CDI líquido de IR") if paper else (ntnb_real, "NTN-B longa (juro real)")
        ceiling = income / BAZIN_YIELD
        notes = []
        if pvp and pvp > PVP_EXPENSIVE:
            notes.append(f"P/VP {pvp:.2f}: paga {(pvp - 1) * 100:.0f}% acima do valor dos ativos.".replace(".", ",", 1))
        elif pvp and pvp < PVP_CHEAP:
            notes.append(f"P/VP {pvp:.2f}: abaixo do valor dos ativos (veja o porquê: vacância, crédito).".replace(".", ",", 1))
        if price > ceiling:
            notes.append("Acima do preço-teto de Bazin (rende menos de 6% ao ano).")
        premium = dy - ref if ref is not None else None
        if premium is not None and not paper and premium < FII_MIN_PREMIUM:
            notes.append("Rende quase o mesmo que a NTN-B, que não tem risco de vacância.")
        if premium is not None and paper and premium < 0:
            notes.append("Rende menos que o CDI já sem IR, com risco de crédito a mais.")
        out.append({
            "symbol": s, "kind": "papel" if paper else "imóveis", "price": round(price, 2), "dy_12m": round(dy, 4),
            "pvp": round(pvp, 2) if pvp else None, "bazin_ceiling": round(ceiling, 2),
            "margin_to_ceiling": round(ceiling / price - 1, 4), "reference": ref_name,
            "reference_rate": round(ref, 4) if ref is not None else None,
            "premium": round(premium, 4) if premium is not None else None,
            "month": r.get("mes"), "price_date": price_date if s in prices else r.get("data"), "notes": notes,
        })
    return out


def retirement_income(mc: dict | None) -> dict | None:
    """Renda mensal (dinheiro de hoje, sem IR) que o patrimônio final sustenta nas taxas seguras brasileiras."""
    if not mc or not mc.get("years"):
        return None
    last = mc["years"][-1]
    return {"year": last["year"], "rates": [
        {"rate": r, **{p: round(last[p] * r / 12, 2) for p in ("p10", "p50", "p90")}} for r in SAFE_WITHDRAWAL]}
