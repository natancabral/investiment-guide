"""Monte Carlo da aposentadoria: acumulação + saques até a idade final, em reais de hoje.

A tendência é a taxa real escolhida (o cenário do meio da Projeção); a oscilação vem do histórico brasileiro
desde 2004 (CDI, Ibovespa e S&P 500 em reais, descontado o IPCA), sorteado em blocos de 12 meses para manter
juntos juros, inflação, bolsa e dólar do mesmo período. Isso mede o risco de sequência: dois futuros com a
mesma média podem terminar muito diferentes conforme a ordem dos anos bons e ruins perto da aposentadoria.

Simplificações: carteira rebalanceada todo mês; IR aplicado de uma vez na aposentadoria pela razão
líquido/bruto do cenário determinístico; saque fixo em reais (sem guardrails).
"""

from __future__ import annotations

import numpy as np

CLASSES = ("cdi", "ibov", "sp500_brl")
DEFAULT_ALLOCATION = {"cdi": 0.6, "ibov": 0.25, "sp500_brl": 0.15}


def portfolio_real(hist: dict[str, list[float]], allocation: dict[str, float]) -> np.ndarray:
    """Retorno real mensal da carteira em cada mês do histórico."""
    ipca = np.asarray(hist["ipca"], float)
    total = sum(allocation.get(k, 0.0) for k in CLASSES) or 1.0
    out = np.zeros_like(ipca)
    for k in CLASSES:
        w = allocation.get(k, 0.0) / total
        if w:
            out += w * ((1 + np.asarray(hist[k], float)) / (1 + ipca) - 1)
    return out


def draw(series: np.ndarray, months: int, paths: int, rng: np.random.Generator, block: int = 12) -> np.ndarray:
    """Bootstrap em blocos: matriz paths x months."""
    blocks = -(-months // block)
    starts = rng.integers(0, len(series) - block + 1, size=(paths, blocks))
    rows = (starts[:, :, None] + np.arange(block)).reshape(paths, blocks * block)[:, :months]
    return series[rows]


def run_paths(returns: np.ndarray, initial: float, contributions: np.ndarray, tax_ratio: float,
              withdrawals: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Saldo no fim de cada mês (paths x meses) e o mês em que o dinheiro acabou (-1 se não acabou).

    contributions cobre a acumulação; withdrawals, os meses seguintes. O IR sai na virada.
    """
    paths, total = returns.shape
    acc = len(contributions)
    balance = np.full(paths, float(initial))
    out = np.empty((paths, total))
    broke = np.full(paths, -1)
    for t in range(total):
        balance = balance * (1 + returns[:, t])
        if t < acc:
            balance += contributions[t]
            if t == acc - 1:
                balance *= tax_ratio
        else:
            balance -= withdrawals[t - acc]
            newly = (balance <= 0) & (broke < 0)
            broke[newly] = t
            balance = np.maximum(balance, 0.0)
        out[:, t] = balance
    return out, broke


def simulate(hist: dict[str, list[float]], *, initial: float, contributions: list[float], target_real: float,
             tax_ratio: float, monthly_expense: float, age_now: int, inss_age: int, inss_monthly: float = 0.0,
             end_age: int = 95, allocation: dict[str, float] | None = None, paths: int = 2000,
             seed: int = 7, success: float = 0.9) -> dict | None:
    """None se o histórico for curto demais (fontes fora do ar)."""
    if len(hist.get("ipca", [])) < 36:
        return None
    allocation = allocation or DEFAULT_ALLOCATION
    acc = len(contributions)
    retire_age = age_now + acc // 12
    dec = max(0, (end_age - retire_age) * 12)
    total = acc + dec
    series = portfolio_real(hist, allocation)
    trend = (1 + target_real) ** (1 / 12) - 1
    rng = np.random.default_rng(seed)
    returns = draw(series - series.mean(), total, paths, rng) + trend
    contrib = np.asarray(contributions, float)
    inss_from = max(0, (inss_age - retire_age) * 12)
    month_idx = np.arange(dec)

    def withdrawals(expense: float) -> np.ndarray:
        return np.where(month_idx < inss_from, expense, max(expense - inss_monthly, 0.0))

    balances, broke = run_paths(returns, initial, contrib, tax_ratio, withdrawals(monthly_expense))

    def ok_rate(expense: float) -> float:
        _, b = run_paths(returns, initial, contrib, tax_ratio, withdrawals(expense))
        return float((b < 0).mean())

    # maior gasto mensal que passa na taxa de sucesso pedida (mesmos sorteios: o resultado é monótono)
    lo, hi = 0.0, max(monthly_expense, 1.0) * 4
    for _ in range(25):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok_rate(mid) >= success else (lo, mid)
    at_retire = balances[:, acc - 1] if acc else np.full(paths, initial * tax_ratio)
    ends = np.arange(11, total, 12)
    q = np.percentile(balances[:, ends], [10, 50, 90], axis=0)
    failed = broke[broke >= 0]
    inss_month = acc + inss_from - 1
    return {
        "paths": paths,
        "allocation": {k: allocation.get(k, 0.0) for k in CLASSES},
        "history_months": len(series),
        "history_real": round(float((1 + series).prod() ** (12 / len(series)) - 1), 4),
        "volatility": round(float(series.std() * 12 ** 0.5), 4),
        "target_real": target_real,
        "retirement_age": retire_age,
        "end_age": end_age,
        "ages": [age_now + 1 + i for i in range(len(ends))],
        "p10": [round(float(v), 2) for v in q[0]],
        "p50": [round(float(v), 2) for v in q[1]],
        "p90": [round(float(v), 2) for v in q[2]],
        "at_retirement": {p: round(float(np.percentile(at_retire, p)), 2) for p in (10, 50, 90)},
        "prob_success": round(float((broke < 0).mean()), 3),
        "prob_reach_inss": round(float((balances[:, inss_month] > 0).mean()), 3)
        if dec and 0 <= inss_month < total else None,
        "depletion_age_p10": round(age_now + float(np.percentile(failed, 10)) / 12, 1) if len(failed) else None,
        "success_target": success,
        "safe_monthly_expense": round(lo, 2),
        "safe_withdrawal_rate": round(lo * 12 / float(np.median(at_retire)), 4) if np.median(at_retire) > 0 else None,
    }
