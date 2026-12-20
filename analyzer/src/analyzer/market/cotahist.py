"""Série oficial de cotações da B3 (arquivo COTAHIST), com o leitor reescrito em Python.

Layout de largura fixa conforme a B3 e o template do pacote R rb3 (ropensci/rb3, MIT).
Os preços são SEM ajuste por desdobramentos. Por isso não substituem o histórico: servem
para (1) corrigir cotações erradas do Yahoo e (2) classificar cada código (FII, ETF, unit...).
"""

from __future__ import annotations

import io
import logging
import time
import zipfile
from functools import lru_cache
from pathlib import Path

import pandas as pd

from analyzer.config import ROOT
from analyzer.market.http import get

log = logging.getLogger(__name__)
URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{year}.ZIP"
CACHE = ROOT / "analyzer" / "data" / "cotahist"
MAX_AGE_S = 7 * 86400

# posições (base 0) do registro tipo 01
FIELDS = {"date": (2, 10), "bdi": (10, 12), "symbol": (12, 24), "market": (24, 27), "spec": (39, 49),
          "open": (56, 69), "high": (69, 82), "low": (82, 95), "close": (108, 121), "volume": (170, 188),
          "isin": (230, 242)}
PRICE = ("open", "high", "low", "close", "volume")


def parse(lines, symbols: set[str] | None = None) -> pd.DataFrame:
    """Só mercado à vista (010). Valores monetários têm 2 casas implícitas."""
    rows = []
    for line in lines:
        if not line.startswith("01") or line[24:27] != "010":
            continue
        symbol = line[12:24].strip()
        if symbols is not None and symbol not in symbols:
            continue
        rows.append({k: line[a:b].strip() for k, (a, b) in FIELDS.items()} | {"symbol": symbol})
    df = pd.DataFrame(rows, columns=list(FIELDS))
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    for col in PRICE:
        df[col] = pd.to_numeric(df[col]) / 100
    return df


def year_file(year: int) -> Path:
    """Baixa o ZIP anual (~100 MB) se não houver cópia com menos de 7 dias."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"COTAHIST_A{year}.ZIP"
    if not path.exists() or time.time() - path.stat().st_mtime > MAX_AGE_S:
        log.info("baixando COTAHIST %s da B3", year)
        content = get(URL.format(year=year), timeout=600).content
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)
    return path


def load(year: int, symbols: set[str] | None = None) -> pd.DataFrame:
    with zipfile.ZipFile(year_file(year)) as z, z.open(z.namelist()[0]) as f:
        df = parse(io.TextIOWrapper(f, encoding="latin-1"), symbols)
    return df.sort_values(["symbol", "date"], ignore_index=True)  # o arquivo não vem em ordem de data


def fix_outliers(yahoo: pd.Series, official: pd.Series, tolerance: float = 0.05) -> tuple[pd.Series, list]:
    """Corrige pontos em que o Yahoo diverge da B3.

    A razão Yahoo/B3 é estável (1, ou um fator fixo após desdobramento). Um dia cuja razão
    foge da mediana vizinha é cotação errada: troca pelo valor oficial vezes a mediana.
    """
    both = pd.concat([yahoo, official], axis=1, keys=["y", "b"]).dropna()
    if len(both) < 10:
        return yahoo, []
    ratio = both["y"] / both["b"]
    local = ratio.rolling(11, center=True, min_periods=5).median()
    bad = (ratio / local - 1).abs() > tolerance
    fixed = yahoo.copy()
    fixed.loc[both.index[bad]] = both["b"][bad] * local[bad]
    return fixed, list(both.index[bad])


def kind_from(bdi: str, spec: str) -> str | None:
    """Classe do ativo pelo código BDI e especificação do papel."""
    if spec.startswith("UNT"):
        return "acao"
    if spec.startswith("DR"):
        return "bdr"
    if bdi == "12":
        return "fii"
    if bdi == "14" or spec.startswith("CI"):
        return "etf"
    if bdi == "02" and spec.startswith(("ON", "PN")):
        return "acao"
    return None


@lru_cache(maxsize=4)
def instruments(year: int) -> dict[str, dict]:
    """symbol -> {kind, isin} usando o último pregão de cada código. Só lê o cache local."""
    path = CACHE / f"COTAHIST_A{year}.ZIP"
    if not path.exists():
        return {}
    df = load(year).drop_duplicates("symbol", keep="last")
    return {r.symbol: {"kind": kind_from(r.bdi, r.spec), "isin": r.isin, "close": r.close} for r in df.itertuples()}
