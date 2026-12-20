"""Avalia ações que o usuário sugerir, com critérios fixos de longo prazo.

Descreve números de preço e de balanço. Não olha dívida, governança nem o negócio, e não é recomendação.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import yfinance as yf

from analyzer.market import b3
from analyzer.signals import scoring

log = logging.getLogger(__name__)
MAX_SYMBOLS = 10
HIGH_DY = 0.18  # mesmo limite do alerta da Nota de FIIs
TICKER = re.compile(r"^[A-Z][A-Z0-9]{3}\d{1,2}$")


def parse(text: str) -> list[str]:
    """'petr4, VALE3; itub4f' -> ['PETR4', 'VALE3', 'ITUB4'] (sem repetir)."""
    out: list[str] = []
    for part in re.split(r"[,;\s]+", text.upper()):
        symbol = part.removesuffix(".SA")
        if symbol.endswith("F") and TICKER.match(symbol[:-1]):  # código do mercado fracionário
            symbol = symbol[:-1]
        if symbol and symbol not in out:
            out.append(symbol)
    return out


def assess(symbol: str, close: pd.Series, fundamentals: dict, ibov: pd.Series) -> dict:
    """close e ibov: fechamentos diários ajustados por proventos, com índice de datas sem fuso."""
    f = fundamentals
    start = max(close.index[0], ibov.index[0]) if len(ibov) else close.index[0]
    mine, index = close[close.index >= start], ibov[ibov.index >= start]
    years = max((mine.index[-1] - mine.index[0]).days / 365.25, 0.01)
    total = mine.iloc[-1] / mine.iloc[0] - 1
    index_total = index.iloc[-1] / index.iloc[0] - 1 if len(index) else None
    drop = float((close / close.cummax() - 1).min())
    signal = scoring.stock_signal(symbol, "acao", close, f)
    pl, pvp, roe, dy = (f.get(k) for k in ("pl", "pvp", "roe", "dy_12m"))

    checks: list[dict] = []

    def check(label: str, value: str, ok: bool | None) -> None:
        if ok is not None:
            checks.append({"label": label, "value": value, "ok": bool(ok)})

    def br(x: float, nd: int = 1) -> str:
        return f"{x:.{nd}f}".replace(".", ",")

    check("Preço/Lucro entre 0 e 15", br(pl) if pl is not None else "", None if pl is None else 0 < pl <= 15)
    check("Preço/Valor patrimonial até 2", br(pvp, 2) if pvp is not None else "",
          None if pvp is None else 0 < pvp <= 2)
    check("Retorno sobre patrimônio de 10% ou mais", f"{br(roe * 100)}%" if roe is not None else "",
          None if roe is None else roe >= 0.10)
    check("Dividendos de 4% ou mais em 12 meses", f"{br(dy * 100)}%" if dy is not None else "",
          None if dy is None else dy >= 0.04)
    if index_total is not None and years >= 3:
        check("Rendeu mais que o Ibovespa", f"{br(total * 100, 0)}% contra {br(index_total * 100, 0)}% em "
              f"{br(years)} anos", total > index_total)
    check("Nunca caiu mais de 50% no período", f"maior queda {br(drop * 100, 0)}%", drop > -0.50)
    if signal:
        check("Preço não está esticado", f"zona {signal.zone}", signal.zone != "caro")

    passed = sum(c["ok"] for c in checks)
    loss = (pl is not None and pl < 0) or (roe is not None and roe < 0)
    if years < 1 or len(checks) < 4:
        verdict = "dados insuficientes"
    elif passed / len(checks) >= 0.7 and not loss:
        verdict = "vale estudar"
    elif passed / len(checks) >= 0.4:
        verdict = "com ressalvas"
    else:
        verdict = "não passa nos critérios"
    notes = []
    if loss:
        notes.append("A empresa teve prejuízo nos últimos 12 meses.")
    if dy is not None and dy > HIGH_DY:
        notes.append(f"⚠ Dividendo de {br(dy * 100)}% em 12 meses é muito alto e pode não se repetir: "
                     "veja se houve pagamento extraordinário ou queda forte do preço.")
    if not f.get("setor"):
        notes.append("Pode ser FII ou ETF: estes critérios foram feitos para ações.")
    if years < 3:
        notes.append(f"Histórico curto ({br(years)} anos).")
    return {"symbol": symbol, "name": f.get("nome"), "sector": f.get("setor"), "price": round(float(close.iloc[-1]), 2),
            "verdict": verdict, "passed": passed, "total": len(checks), "checks": checks, "notes": notes}


def _history(yahoo: str) -> tuple[pd.Series, float | None]:
    """(fechamentos ajustados, dividendos dos últimos 12 meses sobre o preço atual)."""
    df = yf.Ticker(yahoo).history(period="5y", interval="1d", auto_adjust=True)
    if df.empty:
        return pd.Series(dtype=float), None
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    close = df["Close"].dropna()
    paid = df["Dividends"][df.index > df.index[-1] - pd.Timedelta(days=365)].sum() if "Dividends" in df else 0
    return close, float(paid / close.iloc[-1]) if paid > 0 else None


def evaluate(symbols: list[str]) -> list[dict]:
    try:
        ibov, _ = _history("^BVSP")
    except Exception as exc:
        log.warning("Ibovespa indisponível: %s", exc)
        ibov = pd.Series(dtype=float)

    def one(symbol: str) -> dict:
        error = {"symbol": symbol, "verdict": "não encontrado", "checks": [], "notes": []}
        if not TICKER.match(symbol):
            return {**error, "notes": ["Código inválido. Exemplo: PETR4."]}
        try:
            close, dividends = _history(f"{symbol}.SA")
            if close.empty:
                return {**error, "notes": ["Sem cotações para este código."]}
            fundamentals = {**b3.fundamentals(symbol), "dy_12m": dividends}
            return assess(symbol, close, fundamentals, ibov)
        except Exception as exc:
            log.warning("avaliação de %s falhou: %s", symbol, exc)
            return {**error, "verdict": "falhou", "notes": ["Não foi possível buscar os dados agora."]}

    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(one, symbols))
