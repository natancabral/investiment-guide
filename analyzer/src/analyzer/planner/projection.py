"""Simulador de acumulação e retirada, em valores reais (de hoje).

Convenção (a mesma das tabelas do Google que foram conferidas): aporte no fim
de cada mês, taxa real anual convertida para mensal por juros compostos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from analyzer.planner import retirement_mc


def monthly_rate(annual: float) -> float:
    return (1 + annual) ** (1 / 12) - 1


def simulate(initial: float, contributions: list[float], real_annual: float,
             extras: dict[int, float] | None = None) -> list[float]:
    """Saldo ao fim de cada mês. extras[i] = aporte extra no mês i (0-based)."""
    m = monthly_rate(real_annual)
    balance, out = initial, []
    for i, c in enumerate(contributions):
        balance = balance * (1 + m) + c + (extras or {}).get(i, 0.0)
        out.append(balance)
    return out


@dataclass
class Step:
    start: str  # "AAAA-MM"
    monthly: float


def schedule(steps: list[Step], start: str, months: int) -> list[float]:
    """Expande uma rampa de aportes (ex.: 4k em 2027, 5k em 2028, 6k depois) em lista mensal."""
    y0, m0 = (int(x) for x in start.split("-"))
    ordered = sorted(steps, key=lambda s: s.start)
    out = []
    for i in range(months):
        y, m = y0 + (m0 - 1 + i) // 12, (m0 - 1 + i) % 12 + 1
        key = f"{y:04d}-{m:02d}"
        value = 0.0
        for s in ordered:
            if s.start <= key:
                value = s.monthly
        out.append(value)
    return out


def yearly_extras(amount: float, first_month_index: int, count: int) -> dict[int, float]:
    """Aporte anual (ex.: restituição do IR em junho) a partir de um mês, por N anos."""
    return {first_month_index + 12 * k: amount for k in range(count)}


@dataclass
class NetResult:
    gross_real: float
    net_real: float
    pgbl_real: float
    other_real: float


def net_of_tax(initial: float, contributions: list[float], pgbl_monthly: float, real_annual: float,
               inflation: float, pgbl_tax: float = 0.10, gains_tax: float = 0.15) -> NetResult:
    """Patrimônio final líquido de IR, em valores de hoje.

    PGBL: IR sobre o saldo total (tabela regressiva, 10% após 10 anos).
    Resto: IR sobre o ganho NOMINAL (inclui a inflação), como Tesouro, CDB e ETFs.
    Aproximação: todo o IR é pago no fim do horizonte.
    """
    nominal = (1 + real_annual) * (1 + inflation) - 1
    m, mi = monthly_rate(nominal), monthly_rate(inflation)
    idx = 1.0
    pgbl = other = 0.0
    other = initial
    paid_other = initial
    for c in contributions:
        idx *= 1 + mi
        p = min(pgbl_monthly, c)
        pgbl = pgbl * (1 + m) + p * idx
        other = other * (1 + m) + (c - p) * idx
        paid_other += (c - p) * idx
    gross = (pgbl + other) / idx
    net = (pgbl * (1 - pgbl_tax) + other - gains_tax * max(other - paid_other, 0)) / idx
    return NetResult(gross, net, pgbl / idx, other / idx)


def monthly_income(balance: float, annual_withdrawal_rate: float) -> float:
    return balance * annual_withdrawal_rate / 12


def decumulate(balance: float, monthly_withdrawal: float, real_annual: float, months: int) -> list[float]:
    """Saldo mês a mês sacando um valor fixo (real). Para no zero."""
    m = monthly_rate(real_annual)
    out = []
    for _ in range(months):
        balance = max(balance * (1 + m) - monthly_withdrawal, 0.0)
        out.append(balance)
    return out


@dataclass
class Plan:
    """Caso completo usado pelo dashboard (tela Projeção 2046)."""

    initial: float
    steps: list[Step]
    start: str = "2027-01"
    months: int = 240
    pgbl_monthly: float = 0.0
    inflation: float = 0.035
    restitution: float = 0.0           # restituição anual reinvestida (ex.: 7.920)
    restitution_first_index: int = 17  # junho do 2º ano
    age_now: int = 40
    inss_age: int = 65
    monthly_expense: float = 12000.0
    rates: list[float] = field(default_factory=lambda: [0.05, 0.06, 0.07])
    inss_monthly: float = 0.0            # benefício esperado (reais de hoje), abate o saque a partir do INSS
    end_age: int = 95                    # até quando o dinheiro precisa durar no Monte Carlo
    allocation: dict[str, float] | None = None
    history: dict[str, list[float]] | None = None  # long_history.monthly_columns(); sem ele, sem Monte Carlo

    def run(self) -> dict:
        contrib = schedule(self.steps, self.start, self.months)
        extras = yearly_extras(self.restitution, self.restitution_first_index,
                               max(0, (self.months - self.restitution_first_index + 11) // 12)) \
            if self.restitution else None
        retire_age = self.age_now + self.months // 12
        gap_months = max(0, (self.inss_age - retire_age) * 12)
        scenarios = []
        for r in self.rates:
            path = simulate(self.initial, contrib, r, extras)
            net = net_of_tax(self.initial, contrib, self.pgbl_monthly, r, self.inflation)
            # restituição reinvestida: aplica a mesma razão líquido/bruto como aproximação
            ratio = net.net_real / net.gross_real if net.gross_real else 1
            final_gross = path[-1]
            final_net = final_gross * ratio
            gap = decumulate(final_net, self.monthly_expense, r, gap_months) if gap_months else []
            scenarios.append({
                "real_rate": r,
                "path": [round(v, 2) for v in path[11::12]],  # saldo em dezembro de cada ano
                "final_gross": round(final_gross, 2),
                "final_net": round(final_net, 2),
                "income": {f"{w:.3f}": {"gross": round(monthly_income(final_gross, w), 2),
                                        "net": round(monthly_income(final_net, w), 2)}
                           for w in (0.035, 0.04, 0.045, 0.048)},
                "gap_months": gap_months,
                "balance_at_inss": round(gap[-1], 2) if gap else round(final_net, 2),
                "withdrawal_rate_needed": round(self.monthly_expense * 12 / final_net, 4) if final_net else None,
            })
        start_year = int(self.start[:4])
        mc = None
        if self.history:
            mid = sorted(self.rates)[len(self.rates) // 2]
            net = net_of_tax(self.initial, contrib, self.pgbl_monthly, mid, self.inflation)
            flows = [c + (extras or {}).get(i, 0.0) for i, c in enumerate(contrib)]
            mc = retirement_mc.simulate(
                self.history, initial=self.initial, contributions=flows, target_real=mid,
                tax_ratio=net.net_real / net.gross_real if net.gross_real else 1.0,
                monthly_expense=self.monthly_expense, age_now=self.age_now, inss_age=self.inss_age,
                inss_monthly=self.inss_monthly, end_age=self.end_age, allocation=self.allocation)
        return {
            "years": [start_year + i for i in range(self.months // 12)],
            "retirement_age": retire_age,
            "contributions_total": round(self.initial + sum(contrib), 2),
            "scenarios": scenarios,
            "monte_carlo": mc,
            "as_of": date.today().isoformat(),
        }
