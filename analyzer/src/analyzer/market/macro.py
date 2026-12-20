"""Séries macro do Banco Central (SGS) e comunicados do Copom."""

from __future__ import annotations

from datetime import date, timedelta

from bcb import Expectativas, sgs

from analyzer import db
from analyzer.market.http import get

SGS = {
    "selic_meta": 432,     # % a.a., diária (inclui datas futuras até a próxima reunião)
    "cdi_anual": 4389,     # % a.a. base 252
    "ipca_mensal": 433,    # % no mês
    "ipca_12m": 13522,     # % acumulado em 12 meses
    "usdbrl_ptax": 1,      # R$ por US$ (venda)
}


def fetch_sgs(code: int, days: int = 400) -> list[tuple[date, float]]:
    """Série do SGS via python-bcb (wilsonfreitas/python-bcb, MIT). Descarta datas futuras."""
    today = date.today()
    df = sgs.get({"v": code}, start=today - timedelta(days=days), end=today)
    return [(ts.date(), float(v)) for ts, v in df["v"].dropna().items() if ts.date() <= today]


def focus(indicators: tuple[str, ...] = ("IPCA", "Selic"), years: int = 3) -> list[dict]:
    """Medianas anuais mais recentes do Boletim Focus (Olinda, via python-bcb)."""
    ep = Expectativas().get_endpoint("ExpectativasMercadoAnuais")
    since = (date.today() - timedelta(days=21)).isoformat()
    this_year = date.today().year
    out = []
    for name in indicators:
        df = ep.query().filter(ep.Indicador == name, ep.Data >= since).orderby(ep.Data.desc()).limit(60).collect()
        if df.empty:
            continue
        df = df[df["Data"] == df["Data"].max()].drop_duplicates("DataReferencia")
        for r in df.sort_values("DataReferencia").itertuples():
            year = int(r.DataReferencia)
            if this_year <= year < this_year + years:
                out.append({"indicador": name, "ano": year, "mediana": float(r.Mediana),
                            "data": str(r.Data)[:10]})
    return out


def update_macro() -> int:
    n = 0
    for name, code in SGS.items():
        rows = fetch_sgs(code, 400 if name not in ("ipca_mensal", "ipca_12m") else 1900)
        n += db.execute_many(
            "INSERT INTO macro_series (code, date, value) VALUES (%s, %s, %s) "
            "ON CONFLICT (code, date) DO UPDATE SET value = EXCLUDED.value",
            [(name, d, v) for d, v in rows])
    return n


def copom_statements(n: int = 5) -> list[dict]:
    data = get("https://www.bcb.gov.br/api/servico/sitebcb/copom/comunicados",
               params={"quantidade": n}).json()
    return data.get("conteudo", [])


def latest() -> dict[str, dict]:
    rows = db.fetch_all(
        "SELECT DISTINCT ON (code) code, date, value FROM macro_series ORDER BY code, date DESC")
    return {r["code"]: {"date": r["date"].isoformat(), "value": float(r["value"])} for r in rows}
