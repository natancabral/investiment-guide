"""Leitura do gráfico pela IA: compara o modelo da plataforma (zona barato/neutro/caro) com o desenho do preço.

O modelo é uma régua de preço relativo ao próprio histórico: diz se está "barato" quando o preço caiu em relação
às médias e à máxima. O desenho do gráfico (tendência, médias cruzando, suportes) pode concordar ou não: um ativo
"barato" que segue caindo é diferente de um "barato" que já voltou a subir. Os números do desenho são calculados
aqui; a IA (fila "plan", a principal com as reservas) só lê e explica, sem inventar preços.
"""

from __future__ import annotations

import json
import logging
import math

import pandas as pd

from analyzer.signals import indicators as ind

log = logging.getLogger(__name__)

VERDICTS = ("favoravel", "neutro", "desfavoravel")

SYSTEM = """Você analisa o gráfico de um ativo para um simulador educacional brasileiro de investimentos.
Recebe no bloco <modelo> o sinal da plataforma (zona barato/neutro/caro, escore de -100 a +100, explicação e
backtest da regra de aportes) e no bloco <grafico> os números do desenho do preço (médias, tendência, retornos,
queda desde a máxima, suporte e resistência, volatilidade, RSI). As médias do gráfico são de
50 e 200 dias (não semanas); as do modelo podem ser de semanas, como diz a explicação: não misture as duas.

Compare os dois:
- O modelo mede preço em relação ao próprio histórico. "Barato" quer dizer que caiu, não que vai subir.
- O gráfico mostra a direção: tendência de alta, de baixa ou lateral, e se o preço está perto de suporte ou
  resistência. Diga se o desenho confirma o modelo ou contradiz (por exemplo, barato mas ainda em queda).
- Conclua se o momento é favorável, neutro ou desfavorável para comprar AOS POUCOS, dentro da regra de aportes.
  Nunca mande comprar tudo de uma vez, vender, nem fale em preço-alvo ou previsão.

Regras:
- Use só os números recebidos. Não invente preços, notícias, datas nem fundamentos.
- Fale direto com a pessoa ("você"), em português simples, frases curtas.
- Números com vírgula decimal (7,10%) e datas no formato brasileiro.

Responda SÓ com JSON neste formato:
{"leitura": "favoravel" | "neutro" | "desfavoravel",
 "titulo": "uma frase curta com a conclusão",
 "modelo": "uma ou duas frases: o que o modelo diz",
 "grafico": "uma ou duas frases: o que o desenho mostra",
 "concordam": true | false,
 "a_favor": ["até 3 pontos, cada um citando o número"],
 "contra": ["até 3 pontos, cada um citando o número"],
 "resumo": "um parágrafo curto juntando tudo, terminando com o lembrete de que é análise educacional e não
 recomendação"}"""


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def _ret(close: pd.Series, days: int) -> float | None:
    past = close[close.index <= close.index[-1] - pd.Timedelta(days=days)]
    return _r(close.iloc[-1] / past.iloc[-1] - 1) if len(past) else None


def _trend(close: pd.Series, ma50: pd.Series, ma200: pd.Series) -> str:
    last, m50, m200 = close.iloc[-1], ma50.iloc[-1], ma200.iloc[-1]
    slope = ma200.iloc[-1] / ma200.iloc[-21] - 1 if len(ma200.dropna()) > 21 else 0
    if last > m50 > m200 and slope > 0:
        return "alta"
    if last < m50 < m200 and slope < 0:
        return "baixa"
    return "lateral"


def _last_cross(ma50: pd.Series, ma200: pd.Series, within: int = 90) -> dict | None:
    """Cruzamento recente da média de 50 com a de 200 (cruz dourada = 50 passa para cima)."""
    diff = (ma50 - ma200).dropna()
    flips = diff[(diff > 0) != (diff.shift() > 0)].iloc[1:] if len(diff) > 1 else diff.iloc[:0]
    if flips.empty or (diff.index[-1] - flips.index[-1]).days > within:
        return None
    up = bool(flips.iloc[-1] > 0)
    return {"tipo": "dourada (50 cruzou a 200 para cima)" if up else "da morte (50 cruzou a 200 para baixo)",
            "data": flips.index[-1].strftime("%d/%m/%Y")}


def features(close: pd.Series) -> dict:
    """Números do desenho do gráfico, a partir dos fechamentos diários."""
    close = close.dropna()
    if close.size < 60:
        raise ValueError("histórico curto demais para ler o gráfico")
    ma50, ma200 = ind.sma(close, 50), ind.sma(close, 200)
    last = float(close.iloc[-1])
    year = close[close.index > close.index[-1] - pd.Timedelta(days=365)]
    quarter = close[close.index > close.index[-1] - pd.Timedelta(days=91)]
    return {
        "data": close.index[-1].strftime("%d/%m/%Y"),
        "preco": _r(last, 2),
        "media_50_dias": _r(ma50.iloc[-1], 2),
        "media_200_dias": _r(ma200.iloc[-1], 2),
        "preco_vs_media_50_dias": _r(last / ma50.iloc[-1] - 1),
        "preco_vs_media_200_dias": _r(last / ma200.iloc[-1] - 1),
        "media_200_dias_inclinacao_1m": _r(ma200.iloc[-1] / ma200.iloc[-21] - 1) if ma200.dropna().size > 21 else None,
        "tendencia": _trend(close, ma50, ma200) if ma200.dropna().size else "sem média de 200 ainda",
        "cruzamento_recente": _last_cross(ma50, ma200),
        "retorno_1m": _ret(close, 30), "retorno_3m": _ret(close, 91),
        "retorno_6m": _ret(close, 182), "retorno_12m": _ret(close, 365),
        "queda_desde_maxima_12m": _r(last / year.max() - 1),
        "acima_da_minima_12m": _r(last / year.min() - 1),
        "suporte_3m": _r(quarter.min(), 2), "resistencia_3m": _r(quarter.max(), 2),
        "rsi_14": _r(ind.rsi(close).iloc[-1], 1),
        "volatilidade_anual_3m": _r(ind.volatility(close).iloc[-1]),
    }


def _first_json(text: str) -> dict:
    decoder = json.JSONDecoder()
    pos = 0
    while (start := text.find("{", pos)) >= 0:
        try:
            obj, _ = decoder.raw_decode(text, start)
        except ValueError:
            pos = start + 1
            continue
        if isinstance(obj, dict) and "leitura" in obj:
            return obj
        pos = start + 1
    raise ValueError("a IA não devolveu o JSON pedido")


def parse(text: str) -> dict:
    obj = _first_json(text)
    verdict = str(obj.get("leitura", "")).lower().replace("á", "a").replace("ó", "o")
    if verdict not in VERDICTS:
        verdict = "neutro"
    points = lambda k: [str(p)[:300] for p in (obj.get(k) or []) if str(p).strip()][:3]  # noqa: E731
    return {"verdict": verdict, "title": str(obj.get("titulo") or "")[:200],
            "model": str(obj.get("modelo") or "")[:600], "chart": str(obj.get("grafico") or "")[:600],
            "agree": bool(obj.get("concordam")), "pros": points("a_favor"), "cons": points("contra"),
            "summary": str(obj.get("resumo") or "").strip()[:2000]}


PCT_KEYS = ("preco_vs", "media_200_dias_inclinacao", "retorno", "queda", "acima", "volatilidade")
PRICE_KEYS = ("preco", "media_50_dias", "media_200_dias", "suporte_3m", "resistencia_3m")


def _br(x: float, nd: int) -> str:
    return f"{x:,.{nd}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def readable(chart: dict) -> dict:
    """Números já no formato brasileiro (-22,3%, 46.361,79): modelos pequenos erram ao converter frações."""
    out = {}
    for k, v in chart.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if k.startswith(PCT_KEYS):
                v = f"{_br(v * 100, 1)}%"
            elif k in PRICE_KEYS:
                v = _br(v, 2)
            else:
                v = _br(v, 1)
        out[k] = v
    return out


def prompt(signal: dict | None, chart: dict) -> str:
    model = {k: signal.get(k) for k in ("symbol", "asset_class", "zone", "score", "explanation", "dca_hint", "backtest")} \
        if signal else {"aviso": "sem sinal da plataforma para este ativo"}
    return (f"<modelo>\n{json.dumps(model, ensure_ascii=False, default=str)}\n</modelo>\n"
            f"<grafico>\n{json.dumps(readable(chart), ensure_ascii=False, default=str)}\n</grafico>")


_cache: dict[tuple, dict] = {}


def cached(symbol: str, signal: dict | None, close: pd.Series) -> dict | None:
    return _cache.get(_key(symbol, signal, close))


def _key(symbol: str, signal: dict | None, close: pd.Series) -> tuple:
    # Muda quando chega candle novo ou sinal novo: até lá, a mesma leitura vale.
    return symbol, str(close.index[-1].date()) if close.size else "", (signal or {}).get("created_at")


def ask(symbol: str, signal: dict | None, close: pd.Series) -> dict:
    from analyzer.llm.providers import provider_for

    chart = features(close)
    text_in = prompt(signal, chart)
    provider = provider_for("plan")
    text = provider.write(SYSTEM, text_in)
    try:
        view = parse(text)
    except ValueError:  # modelos pequenos às vezes erram o JSON: uma nova tentativa
        view = parse(provider.write(SYSTEM, text_in))
    result = {**view, "symbol": symbol, "features": chart, "zone": (signal or {}).get("zone"),
              "provider": provider.name, "model_name": provider.model,
              "created_at": pd.Timestamp.now(tz="America/Sao_Paulo").isoformat()}
    _cache[_key(symbol, signal, close)] = result
    return result
