"""IR mensal de operações em bolsa (ações, ETFs, BDRs e FIIs) para pessoa física.

Estrutura inspirada em guilhermecgs/ir (MPL-2.0), reescrita. Regras aplicadas:
- ações (swing): isento o ganho no mês em que as VENDAS de ações somam até R$ 20 mil;
- ETF e BDR: 15%, sem essa isenção;
- day trade: 20%;  FII: 20% (swing e day trade), com prejuízo só entre FIIs;
- prejuízo acumulado por grupo compensa ganhos futuros;
- DARF abaixo de R$ 10 acumula para o mês seguinte.
Não cobre venda a descoberto, opções, futuros, aluguel, proventos nem eventos societários
(desdobramento, grupamento, bonificação): informe-os como ajuste ou confira à mão.
Estimativa para conferência; não substitui o contador nem o informe da B3.
"""

from __future__ import annotations

import io
from collections import defaultdict

import pandas as pd

EXEMPT_STOCK_SALES = 20_000.0
MIN_DARF = 10.0
RATES = {"comum": 0.15, "daytrade": 0.20, "fii": 0.20}
IRRF_SWING = 0.00005  # "dedo-duro" sobre o valor vendido
KINDS = ("acao", "etf", "bdr", "fii")


def read_trades(content: bytes, filename: str) -> pd.DataFrame:
    """XLSX de Negociação da Área do Investidor B3, ou CSV date,symbol,side,qty,price[,fees]."""
    if filename.lower().endswith((".xlsx", ".xls")):
        raw = pd.read_excel(io.BytesIO(content))
        cols = {"Data do Negócio": "date", "Código de Negociação": "symbol", "Tipo de Movimentação": "side",
                "Quantidade": "qty", "Preço": "price"}
        missing = set(cols) - set(raw.columns)
        if missing:
            raise ValueError(f"colunas ausentes no arquivo: {sorted(missing)}")
        df = raw.rename(columns=cols)[list(cols.values())]
        df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y")
    else:
        df = pd.read_csv(io.BytesIO(content))
        missing = {"date", "symbol", "side", "qty", "price"} - set(df.columns)
        if missing:
            raise ValueError(f"colunas ausentes no CSV: {sorted(missing)}")
        df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper().str.replace(r"(?<=\d)F$", "", regex=True)
    df["side"] = df["side"].astype(str).str.strip().str.upper().str[0]  # Compra/Venda -> C/V
    if not df["side"].isin(["C", "V"]).all():
        raise ValueError("tipo de movimentação deve ser Compra/Venda (C/V)")
    df["qty"] = pd.to_numeric(df["qty"])
    df["price"] = pd.to_numeric(df["price"])
    df["fees"] = pd.to_numeric(df["fees"]).fillna(0) if "fees" in df else 0.0
    return df.sort_values("date", kind="stable").reset_index(drop=True)


def calculate(trades: pd.DataFrame, kinds: dict[str, str]) -> dict:
    """kinds: symbol -> acao | etf | bdr | fii. Código sem classe fica fora do cálculo."""
    warnings: list[str] = []
    unknown = sorted(set(trades["symbol"]) - {s for s, k in kinds.items() if k in KINDS})
    if unknown:
        warnings.append(f"sem classificação, fora do cálculo: {', '.join(unknown)}")
    trades = trades[~trades["symbol"].isin(unknown)]
    position: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])  # qtd, custo total
    broken: set[str] = set()
    months: dict[str, dict] = {}

    for (day, symbol), g in trades.groupby([trades["date"].dt.date, "symbol"], sort=True):
        month = months.setdefault(f"{day:%Y-%m}", {"comum": 0.0, "daytrade": 0.0, "fii": 0.0, "acoes": 0.0,
                                                   "vendas_acoes": 0.0, "vendas": 0.0})
        if symbol in broken:
            continue
        kind = kinds[symbol]
        buys, sells = g[g["side"] == "C"], g[g["side"] == "V"]
        bq, sq = buys["qty"].sum(), sells["qty"].sum()
        buy_unit = ((buys["qty"] * buys["price"]).sum() + buys["fees"].sum()) / bq if bq else 0.0
        sell_unit = ((sells["qty"] * sells["price"]).sum() - sells["fees"].sum()) / sq if sq else 0.0
        day_qty = min(bq, sq)
        month["vendas"] += float((sells["qty"] * sells["price"]).sum())
        if day_qty:
            month["fii" if kind == "fii" else "daytrade"] += day_qty * (sell_unit - buy_unit)
        pos = position[symbol]
        if bq > day_qty:
            pos[0] += bq - day_qty
            pos[1] += (bq - day_qty) * buy_unit
        sold = sq - day_qty
        if sold > 0:
            if sold > pos[0] + 1e-9:
                warnings.append(f"{symbol}: venda em {day:%d/%m/%Y} maior que a posição conhecida. Importe o "
                                "histórico completo; o ativo saiu do cálculo a partir dessa data.")
                broken.add(symbol)
                continue
            average = pos[1] / pos[0]
            result = sold * (sell_unit - average)
            pos[0] -= sold
            pos[1] -= sold * average
            gross = sold * float((sells["qty"] * sells["price"]).sum()) / sq
            if kind == "fii":
                month["fii"] += result
            elif kind == "acao":
                month["acoes"] += result
                month["vendas_acoes"] += gross
            else:
                month["comum"] += result

    carry = {k: 0.0 for k in RATES}  # prejuízos acumulados (valores <= 0)
    pending = 0.0
    report = []
    for key in sorted(months):
        m = months[key]
        exempt = 0.0
        common = m["comum"]
        if m["acoes"] > 0 and m["vendas_acoes"] <= EXEMPT_STOCK_SALES:
            exempt = m["acoes"]
        else:
            common += m["acoes"]
        results = {"comum": common, "daytrade": m["daytrade"], "fii": m["fii"]}
        tax = 0.0
        for group, value in results.items():
            net = value + carry[group]
            carry[group] = min(net, 0.0)
            tax += max(net, 0.0) * RATES[group]
        irrf = m["vendas"] * IRRF_SWING
        due = max(tax - irrf, 0.0) + pending
        darf, pending = (due, 0.0) if due >= MIN_DARF else (0.0, due)
        report.append({"mes": key, "vendas_acoes": round(m["vendas_acoes"], 2), "ganho_isento": round(exempt, 2),
                       "resultado_comum": round(common, 2), "resultado_daytrade": round(m["daytrade"], 2),
                       "resultado_fii": round(m["fii"], 2), "imposto": round(tax, 2),
                       "irrf_estimado": round(irrf, 2), "darf": round(darf, 2)})
    return {
        "meses": report,
        "prejuizo_acumulado": {k: round(v, 2) for k, v in carry.items()},
        "posicao": [{"symbol": s, "quantidade": q, "preco_medio": round(c / q, 4)}
                    for s, (q, c) in sorted(position.items()) if q > 1e-9 and s not in broken],
        "darf_pendente_abaixo_do_minimo": round(pending, 2),
        "avisos": warnings,
    }
