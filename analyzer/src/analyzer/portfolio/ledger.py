"""Livro de movimentações da carteira: a posição só muda por compra, venda ou evento registrado.

Lê os dois extratos que a Área do Investidor da B3 deixa baixar (Excel ou CSV):
- "Negociação": cada compra e venda com a data do pregão.
- "Movimentação": liquidações (D+2, a data do negócio é reconstruída voltando os pregões), desdobramentos,
  grupamentos, bonificações, frações leiloadas, subscrições, incorporações e os proventos que caíram na conta.

Regras (adaptadas do Carteirada, MIT, © Matheus Mongarde; reescritas aqui):
- desdobramento e grupamento ficam no livro como o fator ("1 virou N"), calculado com a posição do dia anterior;
- os eventos de um dia valem antes das compras e vendas desse dia;
- venda sai pelo preço médio e deixa o resultado apurado; o custo das taxas entra no preço médio;
- incorporação/troca de código com as duas pontas no mesmo dia leva o custo do papel velho para o novo;
- recibo de subscrição vira o papel definitivo (ITSA9 -> ITSA3, XPML13 -> XPML11) pelo preço pago;
- importar o mesmo arquivo de novo, ou os dois extratos do mesmo período, não duplica nada;
- linha que não é ação/FII/ETF/BDR (Tesouro, CDB, aluguel, transferência) é contada como ignorada, nunca some calada.
Estimativa para acompanhar a carteira; não substitui a nota de corretagem nem o informe da B3.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas as pd

TICKER = re.compile(r"^(?=[A-Z0-9]{0,3}[A-Z])[A-Z0-9]{4}\d{1,2}$")
ADDS = ("compra", "bonificacao", "incorporacao_entrada")
REMOVES = ("venda", "incorporacao_saida")
SPLITS = ("desdobramento", "grupamento")
KINDS = ADDS + REMOVES + SPLITS
# eventos do dia que valem antes das compras e vendas do mesmo dia
DAY_FIRST = SPLITS + ("bonificacao", "incorporacao_saida", "incorporacao_entrada")

EXTERIOR_ETFS = {"IVVB11", "MUND11", "WRLD11", "VWRA11", "SPXI11", "NASD11", "ACWI11", "EURP11", "XINA11", "GOLD11"}
RENDA_FIXA_ETFS = {"LFTB11", "IMAB11", "IB5M11", "B5P211", "FIXA11", "IRFM11", "LFTS11", "IMBB11"}
CRIPTO_ETFS = {"HASH11", "QBTC11", "BITH11", "ETHE11", "QETH11", "DEFI11", "WEB311"}
FII_ETFS = {"XFIX11"}


# ---------------------------------------------------------------- leitura do arquivo

def _norm(t) -> str:
    t = unicodedata.normalize("NFKD", str(t if t is not None else "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def read_rows(content: bytes) -> list[list]:
    """Linhas da primeira planilha (.xlsx) ou do CSV (vírgula ou ponto e vírgula)."""
    if content[:2] == b"PK":
        df = pd.read_excel(io.BytesIO(content), header=None, dtype=object)
        return [["" if pd.isna(v) else v for v in row] for row in df.itertuples(index=False)]
    for enc in ("utf-8-sig", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("arquivo não reconhecido: use o Excel (.xlsx) ou o CSV baixado da Área do Investidor")
    sample = text[:2000]
    return list(csv.reader(io.StringIO(text), delimiter=";" if sample.count(";") > sample.count(",") else ","))


def _num(v) -> float | None:
    if isinstance(v, int | float) and not isinstance(v, bool):
        return None if pd.isna(v) else float(v)
    t = str(v or "").replace("R$", "").replace("\xa0", "").strip()
    if not t or t == "-":
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _date(v) -> date | None:
    if isinstance(v, datetime | pd.Timestamp):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, int | float) and 20000 < v < 80000:  # número de série do Excel
        return date(1899, 12, 30) + timedelta(days=int(v))
    t = str(v or "").strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def receipt_base(ticker: str) -> str | None:
    """Recibo de subscrição vira o papel: ação final 9 -> 3 e 10 -> 4; fundo final 13, 14 ou 15 -> 11."""
    if not ticker[:4].isalpha():
        return None
    end = {"9": "3", "10": "4", "13": "11", "14": "11", "15": "11"}.get(ticker[4:])
    return ticker[:4] + end if end else None


def ticker_of(v) -> str | None:
    t = str(v or "").strip().upper().split(" - ")[0].strip()
    if len(t) in (6, 7) and t.endswith("F") and TICKER.match(t[:-1]):
        t = t[:-1]  # mercado fracionário: é o mesmo papel
    if not TICKER.match(t):
        return None
    return receipt_base(t) or t


def _broker(v) -> str | None:
    t = " ".join(str(v or "").split())
    return t.upper() or None


# ---------------------------------------------------------------- calendário da B3

def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    return date(year, month, (h + m - 7 * n + 114) % 31 + 1)


@lru_cache(maxsize=64)
def holidays(year: int) -> frozenset[date]:
    """Feriados nacionais em que a B3 não abre (Carnaval, Sexta-feira Santa e Corpus Christi inclusos)."""
    e = _easter(year)
    fixed = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25), (12, 31)]
    if year >= 2024:
        fixed.append((11, 20))  # Consciência Negra (Lei 14.759/2023)
    return frozenset([date(year, m, d) for m, d in fixed]
                     + [e - timedelta(days=48), e - timedelta(days=47), e - timedelta(days=2), e + timedelta(days=60)])


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def trading_days_before(d: date, n: int) -> date:
    while n:
        d -= timedelta(days=1)
        if is_trading_day(d):
            n -= 1
    return d


def settlement_lag(settled: date) -> int:
    """D+3 até os negócios de 24/05/2019; D+2 a partir de 27/05/2019 (liquidados a partir de 29/05/2019)."""
    return 3 if settled < date(2019, 5, 29) else 2


# ---------------------------------------------------------------- interpretação

def _header(rows: list[list]) -> tuple[int, dict[str, int], str]:
    for i, row in enumerate(rows[:15]):
        cols = {_norm(c): j for j, c in enumerate(row) if str(c).strip()}
        if "codigo de negociacao" in cols and ("tipo de movimentacao" in cols or "data do negocio" in cols):
            return i, cols, "negociacao"
        if "produto" in cols and "movimentacao" in cols:
            return i, cols, "movimentacao"
    raise ValueError("não achei as colunas do extrato da B3 (Negociação ou Movimentação)")


def interpret(rows: list[list]) -> dict:
    """Linhas do extrato -> movimentações do livro, proventos e o que foi ignorado (ainda sem gravar).

    Desdobros e grupamentos voltam em `events` como ações creditadas/debitadas: o fator depende da posição
    no dia, que `resolve_events` calcula junto com o que já está no livro."""
    i0, cols, fmt = _header(rows)

    def get(row, *names):
        return next((row[cols[n]] for n in names if n in cols and cols[n] < len(row)), "")

    movs: list[dict] = []
    events: list[dict] = []
    income: list[dict] = []
    conversions: list[dict] = []
    auctions: list[dict] = []
    ignored: Counter = Counter()
    source = f"b3_{fmt}"

    for row in rows[i0 + 1:]:
        if not any(str(c).strip() for c in row):
            continue
        if fmt == "negociacao":
            code = str(get(row, "codigo de negociacao")).strip().upper()
            tk, day = ticker_of(code), _date(get(row, "data do negocio", "data"))
            kind = _norm(get(row, "tipo de movimentacao", "tipo"))
            q, px = _num(get(row, "quantidade")), _num(get(row, "preco", "preco unitario"))
            market = _norm(get(row, "mercado"))
            if "opcao" in market or "exercicio" in market or "termo" in market or "futuro" in market:
                ignored[f"{market or 'derivativo'} (fora do livro nesta versão)"] += 1
                continue
            if not tk:
                ignored[f"não é ação/FII/ETF/BDR: {code[:30]}"] += 1
                continue
            if not day or not q:
                ignored["linha sem data ou quantidade"] += 1
                continue
            if kind.startswith(("compra", "venda")):
                movs.append({"symbol": tk, "date": day, "kind": "compra" if kind.startswith("compra") else "venda",
                             "quantity": q, "price": px or 0.0, "broker": _broker(get(row, "instituicao")),
                             "source": source, "origin": "B3 negociação"})
            else:
                ignored[f"tipo {kind or '?'}"] += 1
            continue

        # extrato de movimentação
        tk = ticker_of(get(row, "produto"))
        mov = _norm(get(row, "movimentacao"))
        credit = _norm(get(row, "entrada saida")).startswith("cred")
        day = _date(get(row, "data"))
        q, px = _num(get(row, "quantidade")), _num(get(row, "preco unitario"))
        value = _num(get(row, "valor da operacao", "valor"))
        broker = _broker(get(row, "instituicao"))
        if not tk:
            ignored[f"não é ação/FII/ETF/BDR: {str(get(row, 'produto'))[:30]}"] += 1
            continue
        if not day:
            ignored["linha sem data"] += 1
            continue
        if mov.startswith("transferencia liquidacao"):
            if not q:
                ignored["liquidação sem quantidade"] += 1
                continue
            lag = settlement_lag(day)
            movs.append({"symbol": tk, "date": trading_days_before(day, lag), "kind": "compra" if credit else "venda",
                         "quantity": q, "price": px or 0.0, "broker": broker, "source": source,
                         "origin": f"B3 movimentação (negócio = liquidação − {lag} pregões)"})
        elif mov.startswith(("desdobro", "grupamento")):
            events.append({"symbol": tk, "date": day, "kind": "desdobramento" if mov.startswith("desdobro") else "grupamento",
                           "delta": (q or 0.0) * (1 if credit else -1)})
        elif mov.startswith("bonificacao"):
            if q and credit:
                movs.append({"symbol": tk, "date": day, "kind": "bonificacao", "quantity": q, "price": 0.0,
                             "broker": broker, "source": source, "origin": "B3 movimentação (bonificação)"})
        elif mov.startswith("fracao em ativos"):
            if q and not credit:  # fração que a B3 leiloou: sai da posição; o dinheiro vem no "leilão de fração"
                movs.append({"symbol": tk, "date": day, "kind": "venda", "quantity": q, "price": 0.0, "broker": broker,
                             "source": source, "origin": "B3 movimentação (fração)"})
        elif mov.startswith("leilao de fracao") and credit:
            auctions.append({"symbol": tk, "date": day, "quantity": q or 0.0, "value": value or (q or 0) * (px or 0)})
        elif mov.startswith("recibo de subscricao") and credit:
            if not q:
                ignored["recibo sem quantidade"] += 1
                continue
            price = px or (value / q if value else 0.0)
            movs.append({"symbol": tk, "date": day, "kind": "compra", "quantity": q, "price": price, "broker": broker,
                         "source": source, "origin": "B3 movimentação (subscrição)" if price
                         else "B3 movimentação (subscrição sem preço: informe o preço pago)"})
        elif mov.startswith(("incorporacao", "atualizacao")) and q:
            conversions.append({"symbol": tk, "date": day, "kind": "incorporacao_entrada" if credit else "incorporacao_saida",
                                "quantity": q, "price": 0.0, "broker": broker, "source": source,
                                "origin": "B3 movimentação (incorporação/troca de código)"})
        elif mov.startswith("resgate") and q and not credit:
            movs.append({"symbol": tk, "date": day, "kind": "venda", "quantity": q, "price": px or 0.0, "broker": broker,
                         "source": source, "origin": "B3 movimentação (resgate)"})
        elif credit and mov.startswith(("dividendo", "juros sobre capital", "rendimento")):
            if value:
                income.append({"symbol": tk, "date": day, "broker": broker, "quantity": q, "unit_value": px, "value": value,
                               "kind": "jcp" if mov.startswith("juros") else "rendimento" if mov.startswith("rendimento")
                               else "dividendo"})
            else:
                ignored["provento sem valor"] += 1
        else:
            ignored[f"movimentação {mov or '?'}"] += 1

    # conversão só vale com as duas pontas no mesmo dia e papéis diferentes (recibo -> papel já entrou como compra)
    for day in sorted({c["date"] for c in conversions}):
        today = [c for c in conversions if c["date"] == day]
        out = [c for c in today if c["kind"] == "incorporacao_saida"]
        into = [c for c in today if c["kind"] == "incorporacao_entrada"]
        same = {c["symbol"] for c in out} == {c["symbol"] for c in into}
        if out and into and not same:
            movs.extend(out + into)
        else:
            ignored["conversão sem as duas pontas no mesmo dia" if not (out and into)
                    else "atualização do recibo para o papel (já contado na subscrição)"] += len(today)

    _price_fractions(movs, auctions)
    return {"format": fmt, "movs": movs, "events": events, "income": income, "ignored": dict(ignored)}


def _price_fractions(movs: list[dict], auctions: list[dict]) -> None:
    """A fração debitada chega sem preço; o dinheiro dela vem depois no "leilão de fração". Junta as duas."""
    used: set[int] = set()
    for m in movs:
        if m["origin"] != "B3 movimentação (fração)" or m["price"]:
            continue
        cands = [(i, a) for i, a in enumerate(auctions) if i not in used and a["symbol"] == m["symbol"] and a["value"] > 0
                 and m["date"] <= a["date"] <= m["date"] + timedelta(days=120)]
        cands.sort(key=lambda x: (abs(x[1]["quantity"] - m["quantity"]) > 1e-6, x[1]["date"]))
        if cands:
            i, a = cands[0]
            used.add(i)
            m["price"] = round(a["value"] / m["quantity"], 6)
            m["origin"] = "B3 movimentação (fração, preço do leilão)"


def _sort_key(m: dict):
    return (m["date"], m["kind"] not in DAY_FIRST, m.get("id") or 0)


def quantity_on(rows: list[dict], symbol: str, day: date) -> float:
    """Quantidade do papel no fim do dia, pelo livro."""
    q = 0.0
    for m in sorted((r for r in rows if r["symbol"] == symbol and r["date"] <= day), key=_sort_key):
        q = apply(q, m["kind"], float(m["quantity"]))
    return q


def apply(q: float, kind: str, x: float) -> float:
    if kind in ADDS:
        return q + x
    if kind in REMOVES:
        return max(0.0, q - x)
    if kind == "desdobramento" and x > 0:
        return q * x
    if kind == "grupamento" and x > 0:
        return q / x
    return q


def resolve_events(movs: list[dict], events: list[dict], existing: list[dict]) -> tuple[list[dict], list[str]]:
    """Desdobro/grupamento: ações creditadas/debitadas -> fator, com a posição do papel no dia anterior."""
    grouped: dict[tuple, float] = defaultdict(float)
    for e in events:
        grouped[(e["symbol"], e["date"], e["kind"])] += e["delta"]
    out: list[dict] = []
    problems: list[str] = []
    for (sym, day, kind), delta in sorted(grouped.items(), key=lambda x: x[0][1]):
        before = quantity_on(existing + movs + out, sym, day - timedelta(days=1))
        after = before + delta
        if before <= 0 or after <= 0:
            problems.append(f"{kind} de {sym} em {day:%d/%m/%Y}: sem posição anterior no livro para calcular a proporção")
            continue
        factor = after / before if kind == "desdobramento" else before / after
        if factor <= 1:
            problems.append(f"{kind} de {sym} em {day:%d/%m/%Y}: a quantidade não bate ({before:g} → {after:g})")
            continue
        out.append({"symbol": sym, "date": day, "kind": kind, "quantity": round(factor, 8), "price": 0.0, "broker": None,
                    "source": "b3_movimentacao", "origin": f"B3 movimentação ({before:g} → {after:g})"})
    return out, problems


def dedup(incoming: list[dict], existing: list[dict]) -> tuple[list[dict], list[int]]:
    """O que ainda não está no livro, e os lançamentos manuais que o extrato substitui.

    Compra e venda contam pela soma do dia no papel: se o livro já tem o dia vindo do outro extrato (Negociação x
    Movimentação), o novo é pulado. Lançamento manual do mesmo papel, dia e tipo dá lugar ao do extrato. Do mesmo
    extrato, cada linha igual (papel, dia, tipo, quantidade, preço) conta uma vez a mais que o livro já tem: duas
    compras iguais no mesmo dia são reais."""
    trade_days: dict[tuple, set[str]] = defaultdict(set)
    manual: dict[tuple, list[int]] = defaultdict(list)
    seen: Counter = Counter()
    for r in existing:
        src = r.get("source") or "manual"
        if r["kind"] in ("compra", "venda"):
            if src == "manual":
                manual[(r["symbol"], r["date"], r["kind"])].append(r["id"])
                continue
            trade_days[(r["symbol"], r["date"], r["kind"])].add(src)
        seen[_key(r)] += 1
    out, replaced = [], []
    for m in incoming:
        day = (m["symbol"], m["date"], m["kind"])
        if m["kind"] in ("compra", "venda") and trade_days.get(day, set()) - {m["source"]}:
            continue
        k = _key(m)
        if seen[k]:
            seen[k] -= 1
            continue
        if m["source"] != "manual" and day in manual:
            replaced.extend(manual.pop(day))
        out.append(m)
    return out, replaced


def _key(r: dict) -> tuple:
    return (r["symbol"], r["date"], r["kind"], round(float(r["quantity"]), 6), round(float(r.get("price") or 0), 4))


# ---------------------------------------------------------------- classe e eventos de fora

def asset_class(symbol: str, kind: str | None) -> str:
    """Chave da alocação-alvo (config/app.yaml: portfolio_target). kind vem do COTAHIST: acao | fii | etf | bdr."""
    s = symbol.upper()
    if s in EXTERIOR_ETFS or kind == "bdr" or re.search(r"3[2-9]$", s):
        return "exterior"
    if s in RENDA_FIXA_ETFS:
        return "renda_fixa_longa"
    if s in CRIPTO_ETFS:
        return "cripto"
    if s in FII_ETFS or kind == "fii":
        return "fiis"
    return "acoes_brasil"


def missing_splits(rows: list[dict], splits: dict[str, list[tuple[date, float]]]) -> list[dict]:
    """Desdobramentos/grupamentos/bonificações que o Yahoo conhece e o livro não tem (só quem importou a Negociação).

    `splits`: papel -> [(data, razão)], razão 2.0 = desdobro 1:2, 0.1 = grupamento 10:1, 1.1 = bonificação de 10%.
    Só entram eventos depois da primeira linha do papel e com posição no dia anterior. Razão até 1,25 entra como
    bonificação (a quantidade que a pessoa ganhou); o custo atribuído pela empresa fica para conferir."""
    out = []
    for sym, items in splits.items():
        mine = [r for r in rows if r["symbol"] == sym]
        if not mine:
            continue
        first = min(r["date"] for r in mine)
        known = [r["date"] for r in mine if r["kind"] in SPLITS + ("bonificacao",)]
        for day, ratio in items:
            if day <= first or not ratio or abs(ratio - 1) < 1e-9 or any(abs((day - k).days) <= 10 for k in known):
                continue
            before = quantity_on(rows + out, sym, day - timedelta(days=1))
            if before <= 0:
                continue
            note = "Yahoo Finance (evento que não estava no extrato; confira na B3)"
            if 1 < ratio <= 1.25:  # razão pequena e quebrada é bonificação (ex.: 1,1 = 10%), não desdobro
                out.append({"symbol": sym, "date": day, "kind": "bonificacao", "quantity": round(before * (ratio - 1), 6),
                            "price": 0.0, "broker": None, "source": "yahoo", "origin": note})
                continue
            kind = "desdobramento" if ratio > 1 else "grupamento"
            out.append({"symbol": sym, "date": day, "kind": kind, "quantity": round(ratio if ratio > 1 else 1 / ratio, 8),
                        "price": 0.0, "broker": None, "source": "yahoo", "origin": note})
    return out


# ---------------------------------------------------------------- posição e resultado

def positions(rows: list[dict]) -> dict:
    """Por papel: quantidade, custo (com taxas), preço médio e resultado das vendas. Mais os avisos."""
    acc: dict[str, dict] = {}
    warnings: list[str] = []
    by_day: dict[date, list[dict]] = defaultdict(list)
    for r in rows:
        by_day[r["date"]].append(r)
    for day in sorted(by_day):
        moved_cost = 0.0  # custo das saídas de incorporação do dia, que passa para as entradas
        entries = [r for r in by_day[day] if r["kind"] == "incorporacao_entrada"]
        for r in sorted(by_day[day], key=_sort_key):
            p = acc.setdefault(r["symbol"], {"symbol": r["symbol"], "asset_class": r["asset_class"], "quantity": 0.0,
                                             "cost": 0.0, "realized": 0.0, "fees": 0.0, "first": day, "last": day,
                                             "brokers": set()})
            q, px, fees = float(r["quantity"]), float(r.get("price") or 0), float(r.get("fees") or 0)
            p["last"] = day
            p["fees"] += fees
            if r.get("broker"):
                p["brokers"].add(r["broker"])
            kind = r["kind"]
            if kind == "compra":
                p["quantity"] += q
                p["cost"] += q * px + fees
            elif kind == "bonificacao":
                p["quantity"] += q
                p["cost"] += q * px
            elif kind == "venda":
                if q > p["quantity"] + 1e-9:
                    warnings.append(f"{r['symbol']}: venda de {q:g} em {day:%d/%m/%Y} com só {p['quantity']:g} no livro "
                                    "(falta compra anterior ou evento)")
                    q_cost = p["quantity"]
                else:
                    q_cost = q
                avg = p["cost"] / p["quantity"] if p["quantity"] else 0.0
                p["realized"] += q * px - fees - q_cost * avg
                p["cost"] -= q_cost * avg
                p["quantity"] = max(0.0, p["quantity"] - q)
            elif kind == "incorporacao_saida":
                share = min(1.0, q / p["quantity"]) if p["quantity"] else 0.0
                moved_cost += p["cost"] * share
                p["cost"] -= p["cost"] * share
                p["quantity"] = max(0.0, p["quantity"] - q)
            elif kind == "incorporacao_entrada":
                total_in = sum(float(e["quantity"]) for e in entries) or q
                p["quantity"] += q
                p["cost"] += moved_cost * q / total_in
            elif kind in SPLITS:
                p["quantity"] = apply(p["quantity"], kind, q)
            if p["quantity"] < 1e-9:
                p["quantity"], p["cost"] = 0.0, 0.0
    out = []
    for p in acc.values():
        out.append({**p, "quantity": round(p["quantity"], 6), "cost": round(p["cost"], 2),
                    "realized": round(p["realized"], 2), "fees": round(p["fees"], 2),
                    "average_price": round(p["cost"] / p["quantity"], 4) if p["quantity"] else 0.0,
                    "first": p["first"].isoformat(), "last": p["last"].isoformat(), "brokers": sorted(p["brokers"])})
    out.sort(key=lambda p: (p["quantity"] == 0, -p["cost"]))
    return {"positions": out, "warnings": warnings}


def value_positions(pos: list[dict], prices: dict[str, tuple[date, float, float]]) -> list[dict]:
    """Junta cotação (data, último, anterior) à posição aberta: valor de mercado, resultado e variação do dia."""
    out = []
    for p in pos:
        if p["quantity"] <= 0:
            continue
        price = prices.get(p["symbol"])
        value = p["quantity"] * price[1] if price else None
        out.append({**p, "price": price[1] if price else None, "price_date": price[0].isoformat() if price else None,
                    "day_change": (price[1] / price[2] - 1) if price and price[2] else None,
                    "value": round(value, 2) if value is not None else None,
                    "gain": round(value - p["cost"], 2) if value is not None else None,
                    "gain_pct": (value / p["cost"] - 1) if value is not None and p["cost"] else None})
    return out


def adjusted_quantities(rows: list[dict], symbol: str) -> list[tuple[date, float]]:
    """(data, quantidade nas unidades de hoje) a cada mudança do papel.

    O histórico do Yahoo vem ajustado por desdobramentos e bonificações; passar a quantidade antiga para as unidades
    de hoje (multiplicando pelos eventos posteriores) faz quantidade × preço ajustado = valor que a pessoa tinha."""
    mine = sorted((r for r in rows if r["symbol"] == symbol), key=_sort_key)
    steps: list[tuple[date, float]] = []
    factors: list[tuple[date, float]] = []  # bonificação conta como desdobro, como no Yahoo
    q = 0.0
    for r in mine:
        before = q
        q = apply(q, r["kind"], float(r["quantity"]))
        if r["kind"] in SPLITS:
            factors.append((r["date"], float(r["quantity"]) if r["kind"] == "desdobramento" else 1 / float(r["quantity"])))
        elif r["kind"] == "bonificacao" and before > 0:
            factors.append((r["date"], q / before))
        steps.append((r["date"], q))
    out = []
    for day, qty in steps:
        f = 1.0
        for d, k in factors:
            if d > day:
                f *= k
        out.append((day, qty * f))
    return out


def invested_steps(rows: list[dict]) -> list[tuple[date, float]]:
    """Custo das posições abertas no fim de cada dia com movimento (o "aplicado")."""
    ordered = sorted(rows, key=_sort_key)
    out = []
    for day in sorted({r["date"] for r in rows}):
        pos = positions([r for r in ordered if r["date"] <= day])["positions"]
        out.append((day, sum(p["cost"] for p in pos)))
    return out


def equity_series(rows: list[dict], closes: dict[str, pd.Series], max_points: int = 400) -> dict:
    """Patrimônio em bolsa dia a dia (quantidade × fechamento) e o custo das posições abertas ("aplicado").

    Dias sem cotação usam o último fechamento conhecido. Papel sem cotação nenhuma fica fora e é listado."""
    if not rows:
        return {"points": [], "missing": []}
    start = min(r["date"] for r in rows)
    days = pd.bdate_range(start, date.today())
    if len(days) == 0:
        return {"points": [], "missing": []}
    value = pd.Series(0.0, index=days)
    inv = invested_steps(rows)
    invested = (pd.Series([c for _, c in inv], index=pd.to_datetime([d for d, _ in inv]))
                .reindex(days, method="ffill").fillna(0.0))
    missing = []
    for sym in sorted({r["symbol"] for r in rows}):
        steps = adjusted_quantities(rows, sym)
        qty = (pd.Series([q for _, q in steps], index=pd.to_datetime([d for d, _ in steps]))
               .groupby(level=0).last().reindex(days, method="ffill").fillna(0.0))
        series = closes.get(sym)
        if series is None or series.empty:
            if qty.iloc[-1] > 0:
                missing.append(sym)
            continue
        px = series.sort_index()
        px = px[~px.index.duplicated(keep="last")]
        px = px.reindex(px.index.union(days)).ffill().reindex(days)
        value += (qty * px).fillna(0.0)
    step = max(1, len(days) // max_points)
    keep = list(range(len(days) - 1, -1, -step))[::-1]
    return {"points": [{"date": days[i].date().isoformat(), "value": round(float(value.iloc[i]), 2),
                        "invested": round(float(invested.iloc[i]), 2)} for i in keep],
            "missing": missing}
