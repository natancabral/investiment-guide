"""Regras de IR para pessoa física (Brasil), vigentes e previstas para 2027.

Lei 15.588/2026 (15/12/2026, conferida no Planalto em 21/12/2026):
- art. 36: 5% na fonte sobre LCI, LCA, CRI, CRA e LIG emitidos a partir de 2027;
- art. 37: o art. 3º da Lei 11.033/2004 passa a isentar só letra hipotecária (inc. II) e CDA, WA e
  CDCA (inc. IV), por isso esses seguem isentos;
- art. 38: títulos emitidos e integralizados até 31/12/2026 seguem isentos, também no secundário;
- art. 36, parágrafo único: FII e Fiagro pagam 5% definitivos sobre o que ganham com os títulos novos.
A lei não trata de renovação automática: uma "renovação" que seja emissão nova cai na regra nova.
Se a regra mudar, ajuste LCI_LCA_RATE_2027 e ISENTOS_TRIBUTADOS_2027.
"""

from __future__ import annotations

from datetime import date

PL_6155_STATUS = "virou a Lei 15.588/2026: 5% de IR nas emissões a partir de 2027"
CUTOFF_2027 = date(2027, 1, 1)
LCI_LCA_RATE_2027 = 0.05
ISENTOS_TRIBUTADOS_2027 = {"LCI", "LCA", "CRI", "CRA", "LIG"}
SEMPRE_ISENTOS = {"DEBENTURE_INCENTIVADA", "LCD", "CPR", "CDCA", "CDA", "WA", "LH", "POUPANCA"}
REGRESSIVA = {"CDB", "TESOURO", "LC", "DEBENTURE", "RDB"}

# IOF regressivo nos primeiros 29 dias (percentual do rendimento)
_IOF = [96, 93, 90, 86, 83, 80, 76, 73, 70, 66, 63, 60, 56, 53, 50, 46, 43, 40, 36, 33, 30, 26, 23, 20,
        16, 13, 10, 6, 3, 0]


def iof_rate(days: int) -> float:
    if days >= 30:
        return 0.0
    return _IOF[max(days, 1) - 1] / 100


def regressive_rate(days: int) -> float:
    """Tabela regressiva da renda fixa: 22,5% até 180 dias, ..., 15% acima de 720."""
    if days <= 180:
        return 0.225
    if days <= 360:
        return 0.20
    if days <= 720:
        return 0.175
    return 0.15


def pgbl_regressive_rate(years: float) -> float:
    """Previdência, tabela regressiva: 35% até 2 anos, caindo 5 p.p. a cada 2 anos, 10% após 10."""
    for limit, rate in ((2, 0.35), (4, 0.30), (6, 0.25), (8, 0.20), (10, 0.15)):
        if years <= limit:
            return rate
    return 0.10


def income_tax_rate(product: str, days: int, issue_date: date | None = None) -> float:
    p = product.upper()
    if p in SEMPRE_ISENTOS:
        return 0.0
    if p in ISENTOS_TRIBUTADOS_2027:
        if issue_date is None or issue_date < CUTOFF_2027:
            return 0.0
        return LCI_LCA_RATE_2027
    if p in REGRESSIVA:
        return regressive_rate(days)
    raise ValueError(f"produto desconhecido: {product}")


def net_annual_yield(product: str, gross_annual: float, days: int, issue_date: date | None = None) -> float:
    """Rentabilidade anual equivalente líquida de IR e IOF para um prazo em dias corridos."""
    years = days / 365
    gross_total = (1 + gross_annual) ** years - 1
    after_iof = gross_total * (1 - iof_rate(days))
    net_total = after_iof * (1 - income_tax_rate(product, days, issue_date))
    return (1 + net_total) ** (1 / years) - 1


def equivalent_gross(net_annual: float, days: int) -> float:
    """Quanto um CDB precisaria render (bruto) para igualar um isento com rendimento líquido dado."""
    years = days / 365
    net_total = (1 + net_annual) ** years - 1
    gross_total = net_total / (1 - regressive_rate(days))
    return (1 + gross_total) ** (1 / years) - 1


def compare_products(cdi_annual: float, days: int) -> list[dict]:
    """Comparador da tela Impostos 2027: percentuais do CDI típicos, líquido de IR."""
    cases = [
        ("CDB 100% CDI", "CDB", 1.00, None),
        ("CDB 110% CDI", "CDB", 1.10, None),
        ("Tesouro Selic (~100% CDI)", "TESOURO", 1.00, None),
        ("LCI/LCA 90% CDI emitida em 2026", "LCI", 0.90, date(2026, 12, 15)),
        ("LCI/LCA 90% CDI emitida em 2027", "LCI", 0.90, date(2027, 1, 15)),
        ("LCI/LCA 95% CDI emitida em 2027", "LCI", 0.95, date(2027, 1, 15)),
    ]
    out = []
    for label, product, pct, issue in cases:
        gross = cdi_annual * pct
        net = net_annual_yield(product, gross, days, issue)
        out.append({"label": label, "product": product, "pct_cdi": pct, "gross": gross, "net": net,
                    "net_pct_cdi": net / cdi_annual})
    return sorted(out, key=lambda r: r["net"], reverse=True)


def pgbl_deduction_limit(annual_taxable_income: float) -> float:
    return annual_taxable_income * 0.12


def pgbl_refund(annual_contribution: float, annual_taxable_income: float, marginal: float = 0.275) -> float:
    return min(annual_contribution, pgbl_deduction_limit(annual_taxable_income)) * marginal
