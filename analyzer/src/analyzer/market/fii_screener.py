"""Nota de FIIs comparando cada fundo com os do mesmo tipo (tijolo, papel, FoF, híbrido).

Método adaptado do Jabuti Finanças (lgili/jabuti, MIT): z-escore robusto (mediana e MAD)
dentro do grupo e os mesmos pesos por fator. Diferenças: sem vacância nem spread sobre
NTN-B; o "DY contra o próprio histórico" foi trocado pelo DY de 12 meses.
Dados: informe mensal da CVM e preços oficiais da B3 (ligados pelo ISIN).
A nota descreve os números; não é recomendação.
"""

from __future__ import annotations

import logging
import time
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from analyzer.config import ROOT
from analyzer.market import cotahist
from analyzer.market.http import get

log = logging.getLogger(__name__)
URL = "https://dados.cvm.gov.br/dados/FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{year}.zip"
CACHE = ROOT / "analyzer" / "data" / "cvm"
MIN_TRADED = 500_000.0
MIN_MONTHS = 6
# fator -> (peso, [(métrica, +1 maior é melhor / -1 menor é melhor)])
FACTORS = {
    "preco": (0.35, [("pvp", -1), ("dy_12m", 1)]),
    "renda": (0.30, [("estabilidade", 1), ("variacao_vp", 1)]),
    "liquidez": (0.20, [("volume_dia", 1), ("cotistas", 1)]),
    "gestao": (0.15, [("alavancagem", -1), ("taxa_adm", -1)]),
}
_cache: dict = {"at": 0.0, "rows": []}


def _zip(year: int) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"inf_mensal_fii_{year}.zip"
    if not path.exists() or time.time() - path.stat().st_mtime > 7 * 86400:
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(get(URL.format(year=year), timeout=180).content)
        tmp.replace(path)
    return path


def _table(name: str, years: list[int]) -> pd.DataFrame:
    frames = []
    for y in years:
        with zipfile.ZipFile(_zip(y)) as z, z.open(f"inf_mensal_fii_{name}_{y}.csv") as f:
            frames.append(pd.read_csv(f, sep=";", encoding="latin-1", low_memory=False))
    df = pd.concat(frames, ignore_index=True)
    # fica a última versão entregue de cada fundo e mês
    return (df.sort_values("Versao").drop_duplicates(["CNPJ_Fundo_Classe", "Data_Referencia"], keep="last")
            .sort_values(["CNPJ_Fundo_Classe", "Data_Referencia"]))


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def fund_kind(buildings: float, paper: float, funds: float) -> str:
    total = buildings + paper + funds
    if total > 0:
        for label, part in (("tijolo", buildings), ("papel", paper), ("fundo de fundos", funds)):
            if part / total >= 2 / 3:
                return label
    return "híbrido"


def metrics(months: pd.DataFrame, price: float, volume: float) -> dict | None:
    """months: informe mensal (já mesclado) de um fundo, em ordem de data, últimos 12."""
    m = months.tail(12)
    last = m.iloc[-1]
    vp = last["Valor_Patrimonial_Cotas"]
    if not vp or vp <= 0 or price <= 0:
        return None
    dist = (m["Rendimentos_Distribuir"] / m["Cotas_Emitidas"]).where(m["Rendimentos_Distribuir"] > 0)
    dist = dist.fillna(m["Percentual_Dividend_Yield_Mes"].clip(lower=0) * m["Valor_Patrimonial_Cotas"]).dropna()
    enough = len(dist) >= MIN_MONTHS and dist.mean() > 0
    assets = last["Valor_Ativo"]
    buildings = sum(last[c] for c in ("Direitos_Bens_Imoveis", "Acoes_Sociedades_Atividades_FII",
                                      "Cotas_Sociedades_Atividades_FII"))
    paper = sum(last[c] for c in ("CRI_CRA", "CRI", "LCI", "LCI_LCA", "LIG", "Letras_Hipotecarias"))
    return {
        "tipo": fund_kind(buildings, paper, last["FII"]),
        "preco": price,
        "vp_cota": float(vp),
        "pvp": float(price / vp),
        "dy_12m": float(dist.sum() * 12 / len(dist) / price) if enough else np.nan,
        "estabilidade": float(1 - min(dist.std() / dist.mean(), 1)) if enough else np.nan,
        "variacao_vp": float(vp / m["Valor_Patrimonial_Cotas"].iloc[0] - 1) if len(m) >= MIN_MONTHS else np.nan,
        "volume_dia": volume,
        "cotistas": float(last["Total_Numero_Cotistas"]),
        "alavancagem": float(max(last["Total_Passivo"] - last["Rendimentos_Distribuir"], 0) / assets)
        if assets > 0 else np.nan,
        "taxa_adm": float(last["Percentual_Despesas_Taxa_Administracao"] * 12),
        "mes": str(last["Data_Referencia"])[:7],
    }


def robust_z(s: pd.Series) -> pd.Series:
    mad = (s - s.median()).abs().median()
    if not mad or np.isnan(mad):
        return s * 0
    return ((s - s.median()) / (1.4826 * mad)).clip(-3, 3)


def score(funds: pd.DataFrame) -> pd.DataFrame:
    """Escore por grupo (tipo). Positivo = melhor que a mediana dos pares."""
    out = []
    for _, group in funds.groupby("tipo"):
        g = group.copy()
        total = pd.Series(0.0, index=g.index)
        weight = pd.Series(0.0, index=g.index)
        for name, (w, items) in FACTORS.items():
            z = pd.concat([robust_z(g[k]) * d for k, d in items], axis=1).mean(axis=1)
            g[f"fator_{name}"] = z.round(2)
            total += z.fillna(0) * w
            weight += w * z.notna()
        # sem histórico de rendimento o fundo não entra no ranking
        g["nota"] = (total / weight.replace(0, np.nan)).where(g["dy_12m"].notna()).round(2)
        g["pares"] = len(g)
        out.append(g)
    return pd.concat(out).sort_values("nota", ascending=False)


def flags(row: dict) -> list[str]:
    out = []
    if row["pvp"] < 0.7:
        out.append("preço muito abaixo do patrimônio: investigue o motivo")
    if row["dy_12m"] > 0.18:
        out.append("rendimento muito alto: pode não se repetir")
    if row["alavancagem"] > 0.3:
        out.append("alavancagem acima de 30%")
    return out


def build(year: int | None = None) -> list[dict]:
    year = year or date.today().year
    years = [year - 1, year]
    geral, comp, bal = (_table(n, years) for n in ("geral", "complemento", "ativo_passivo"))
    keys = ["CNPJ_Fundo_Classe", "Data_Referencia"]
    data = comp.merge(bal.drop(columns="Versao"), on=keys)
    numeric = [c for c in data.columns if c not in (*keys, "Data_Informacao_Numero_Cotistas")]
    data[numeric] = data[numeric].apply(_num).fillna(0)
    cnpj_by_isin = dict(zip(geral["Codigo_ISIN"].astype(str).str.strip(), geral["CNPJ_Fundo_Classe"], strict=True))
    names = dict(zip(geral["CNPJ_Fundo_Classe"], geral["Nome_Fundo_Classe"], strict=True))

    cotahist.year_file(year)
    prices = cotahist.load(year)
    prices = prices[prices["bdi"] == "12"]
    recent = prices[prices["date"] > prices["date"].max() - pd.Timedelta(days=90)]
    rows = []
    by_fund = dict(tuple(data.groupby("CNPJ_Fundo_Classe")))
    for symbol, p in recent.groupby("symbol"):
        cnpj = cnpj_by_isin.get(p["isin"].iloc[-1])
        volume = float(p["volume"].mean())
        if cnpj not in by_fund or volume < MIN_TRADED:
            continue
        m = metrics(by_fund[cnpj], float(p["close"].iloc[-1]), volume)
        if m:
            rows.append({"ticker": symbol, "nome": names.get(cnpj, ""), "data_preco": p["date"].iloc[-1].date().isoformat(),
                         **m})
    if not rows:
        return []
    table = score(pd.DataFrame(rows))
    records = table.replace({np.nan: None}).to_dict("records")
    for r in records:
        r["alertas"] = flags({k: (v if v is not None else np.nan) for k, v in r.items()})
    return records


def latest() -> list[dict]:
    """Resultado em memória, recalculado a cada 6 h."""
    if time.time() - _cache["at"] > 6 * 3600 or not _cache["rows"]:
        _cache.update(rows=build(), at=time.time())
    return _cache["rows"]
