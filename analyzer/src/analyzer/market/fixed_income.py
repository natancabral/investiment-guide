"""Ofertas de CDB, RDB, LCI e LCA pela API aberta do Open Finance Brasil (sem login).

O diretório público lista os participantes e, para cada um, o endpoint da família
`opendata-investments_bank-fixed-incomes`. Cada endpoint devolve as condições que a instituição pratica:
emissor, indexador, faixas de taxa (quartis das operações), prazo em faixas de dias, liquidez e mínimo.
Não é a vitrine ao vivo do app: o vencimento vem em faixas e a taxa é a do período informado.
"""

from __future__ import annotations

import logging
import re
import ssl
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import certifi

from analyzer import db
from analyzer.market.http import get

log = logging.getLogger(__name__)

DIRECTORY_URL = "https://data.directory.openbankingbrasil.org.br/participants"
FAMILY = "opendata-investments_bank-fixed-incomes"
PAGE_SIZE = 1000
MAX_PAGES = 20
# Raiz da ICP-Brasil (v10), baixada do ITI (acraiz.icpbrasil.gov.br) e conferida contra a cadeia que Bradesco e
# Caixa enviam. SHA-256 6E:0B:FF:06:9A:26:99:4C:15:DE:2C:48:88:CC:54:AF:84:88:2E:54:95:B7:FB:F6:6B:E9:CC:FF:EC:74:89:F6.
# Vários participantes (Bradesco, Ágora, Caixa, Inter, Sicoob, PagSeguro, InfinitePay) usam certificado ICP-Brasil, que
# não está no pacote do certifi. Só as requisições deste módulo confiam nela, somada às raízes do certifi. Vence em 2032.
ICP_BRASIL_ROOT = Path(__file__).with_name("certs") / "icp-brasil-raiz-v10.pem"
INDEXERS = {"CDI": "CDI", "DI": "CDI", "PRE_FIXADO": "PRE", "IPCA": "IPCA", "SELIC": "SELIC"}
FIELDS = ("source_url", "distributor", "distributor_cnpj", "issuer", "issuer_cnpj", "product", "indexer", "rate_min",
          "rate_max", "rate_typical", "minimum_amount", "redemption", "term_bucket", "grace_bucket")


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    """Raízes do certifi mais a raiz da ICP-Brasil. A verificação continua ligada."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cafile=str(ICP_BRASIL_ROOT))
    return ctx


def endpoints(directory: list[dict]) -> list[str]:
    """Endpoints únicos da família de renda fixa bancária no diretório de participantes."""
    seen: dict[str, None] = {}
    for org in directory:
        for server in org.get("AuthorisationServers") or []:
            for res in server.get("ApiResources") or []:
                if res.get("ApiFamilyType") == FAMILY:
                    for ep in res.get("ApiDiscoveryEndpoints") or []:
                        if ep.get("ApiEndpoint"):
                            seen[ep["ApiEndpoint"].rstrip("/")] = None
    return list(seen)


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _scale(indexer: str, v: float) -> float:
    """Alguns participantes mandam em porcentagem (102,5) em vez de fração (1,025)."""
    if indexer in ("CDI", "SELIC"):
        return v / 100 if v > 5 else v
    return v / 100 if v > 1 else v


def parse_offer(item: dict, source_url: str) -> dict | None:
    """Uma oferta para pessoa física com taxa válida, ou None."""
    if item.get("targetAudience") != "PESSOA_NATURAL":
        return None
    idx = item.get("index") or {}
    indexer = INDEXERS.get(idx.get("indexer") or "")
    rate = idx.get("issueRemunerationRate") or {}
    if not indexer or not item.get("issuerInstitutionName"):
        return None
    prices = [(_num(p.get("value")), _num(p.get("operationRate"))) for p in rate.get("prices") or []]
    prices = [(_scale(indexer, v), w or 0.0) for v, w in prices if v is not None and v > 0]
    lo, hi = _num(rate.get("minimum")), _num(rate.get("maximum"))
    lo = _scale(indexer, lo) if lo else None
    hi = _scale(indexer, hi) if hi else None
    values = [v for v, _ in prices]
    hi = hi or (max(values) if values else None)
    if not hi:
        return None
    lo = lo or (min(values) if values else hi)
    weight = sum(w for _, w in prices)
    typical = sum(v * w for v, w in prices) / weight if weight > 0 else (lo + hi) / 2
    typical = min(max(typical, lo), hi)
    cond = item.get("investmentConditions") or {}
    part = item.get("participant") or {}
    return {
        "source_url": source_url,
        "distributor": part.get("brand") or part.get("name") or "",
        "distributor_cnpj": part.get("cnpjNumber"),
        "issuer": item["issuerInstitutionName"].strip(),
        "issuer_cnpj": item.get("issuerInstitutionCnpjNumber"),
        "product": item.get("investmentType") or "",
        "indexer": indexer,
        "rate_min": lo, "rate_max": hi, "rate_typical": typical,
        "minimum_amount": _num(cond.get("minimumAmount")),
        "redemption": cond.get("redemptionTerm"),
        "term_bucket": cond.get("expirationPeriod"),
        "grace_bucket": cond.get("gracePeriod"),
    }


def parse_page(payload: dict, source_url: str) -> list[dict]:
    out, seen = [], set()
    for item in payload.get("data") or []:
        row = parse_offer(item, source_url)
        if row:
            key = tuple(row[f] for f in FIELDS)
            if key not in seen:
                seen.add(key)
                out.append(row)
    return out


def fetch_source(url: str) -> list[dict]:
    rows: list[dict] = []
    seen: set[tuple] = set()
    page, total = 1, 1
    while page <= min(total, MAX_PAGES):
        payload = get(url, params={"page": page, "page-size": PAGE_SIZE}, timeout=60, retries=2,
                      verify=ssl_context()).json()
        total = int((payload.get("meta") or {}).get("totalPages") or 1)
        batch = parse_page(payload, url)
        if not batch and not payload.get("data"):
            break
        for r in batch:
            key = tuple(r[f] for f in FIELDS)
            if key not in seen:
                seen.add(key)
                rows.append(r)
        page += 1
    return rows


def _save(url: str, rows: list[dict]) -> int:
    db.execute("DELETE FROM fixed_income_offers WHERE source_url = %s", (url,))
    cols = ", ".join(FIELDS)
    marks = ", ".join(["%s"] * len(FIELDS))
    return db.execute_many(f"INSERT INTO fixed_income_offers ({cols}) VALUES ({marks})",
                           [tuple(r[f] for f in FIELDS) for r in rows])


def update_offers() -> int:
    """Baixa o diretório, lê cada endpoint em paralelo e substitui as ofertas de cada fonte que respondeu."""
    urls = endpoints(get(DIRECTORY_URL, timeout=120).json())

    def one(url: str) -> tuple[str, list[dict] | None]:
        try:
            return url, fetch_source(url)
        except Exception as exc:  # uma instituição fora do ar não derruba a coleta
            log.info("renda fixa: %s falhou: %s", url, exc)
            return url, None

    total = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for url, rows in pool.map(one, urls):
            if rows is not None:
                total += _save(url, rows)
    return total


# Marca de quem vende -> nome exibido. Cada participante preenche a marca do seu jeito ("Itau", "ITAU UNIBANCO S A"...).
# Não se agrupa pelo CNPJ porque XP, Rico, Clear e Monte Bravo dividem o mesmo e são lugares diferentes para comprar,
# e cada cooperativa do Sicoob tem o seu.
DISTRIBUTORS = {
    "itau": "Itaú", "itau unibanco": "Itaú", "itau private bank": "Itaú Private Bank",
    "btg banking": "BTG Pactual", "btg investimentos": "BTG Pactual",
    "xp": "XP", "rico": "Rico", "clear": "Clear", "montebravo": "Monte Bravo", "azimut": "Azimut", "whg": "WHG",
    "banco do brasil": "Banco do Brasil", "banco de brasilia": "BRB", "banco bradesco": "Bradesco",
    "banco digital next": "Next (Bradesco)", "agora investimentos": "Ágora (Bradesco)",
    "pagseguro internet instituicao de pagamento": "PagBank", "picpay servicos": "PicPay", "banco safra": "Safra",
    "banco bmg": "BMG", "banco pan": "Pan", "banco santander": "Santander", "banco mercantil": "Mercantil",
    "banco bv": "BV", "banco digio": "Digio", "uber conta by digio": "Digio", "stone pagamentos": "Stone",
    "mercado pago": "Mercado Pago", "midway s a credito financiamento e investimento": "Midway", "midway credito financiamento e investimento": "Midway", "caixa": "Caixa",
    "sicoob": "Sicoob", "sicredi": "Sicredi", "unicred": "Unicred", "neon": "Neon", "nubank": "Nubank",
    "banrisul": "Banrisul", "infinitepay": "InfinitePay", "inter dtvm": "Inter",
}
_SUFFIX = {"s", "a", "sa", "ltda"}
_SMALL = {"de", "do", "da", "dos", "das", "e"}


def name_key(name: str) -> str:
    """Chave para comparar nomes: sem acento, caixa, pontuação e sufixos como S.A. e Ltda."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("_", " ")
    words = [w for w in re.split(r"[^a-z0-9]+", plain) if w]
    while words and words[-1] in _SUFFIX:
        words.pop()
    return " ".join(words)


def tidy(name: str) -> str:
    """Tira sufixos societários e põe em caixa normal os nomes que vêm todos em maiúsculas."""
    name = re.sub(r"\s+", " ", name.replace("_", " ")).strip()
    name = re.sub(r"[\s,-]+(S\.?\s?/?A\.?|SA|LTDA\.?)$", "", name, flags=re.I).strip()
    if name.isupper():
        words = []
        for i, w in enumerate(name.split()):
            lw = w.lower()
            if i and lw in _SMALL:
                words.append(lw)
            elif len(w) <= 3 or any(ch.isdigit() for ch in w):
                words.append(w)  # siglas: BTG, BMG, ABC, BS2
            else:
                words.append(w.capitalize())
        name = " ".join(words)
    return name


def distributor_name(brand: str) -> str:
    return DISTRIBUTORS.get(name_key(brand)) or tidy(brand)


def _score(name: str, count: int) -> tuple:
    """Prefere o nome em caixa normal, inteiro (não cortado em 40 letras), com espaço (não sigla) e mais usado."""
    return (any(c.islower() for c in name), not 39 <= len(name) <= 41, " " in name.strip(), "_" not in name, count)


def issuer_names(rows: list[dict]) -> dict[str, str]:
    """Raiz do CNPJ do emissor (8 dígitos) -> nome exibido. É pela raiz que o FGC conta o limite."""
    counts: dict[str, dict[str, int]] = {}
    for r in rows:
        root = re.sub(r"\D", "", r.get("issuer_cnpj") or "")[:8]
        if root:
            names = counts.setdefault(root, {})
            names[r["issuer"]] = names.get(r["issuer"], 0) + 1
    return {root: tidy(max(names.items(), key=lambda kv: _score(*kv))[0]) for root, names in counts.items()}


DEDUPE = ("distributor", "issuer", "product", "indexer", "rate_min", "rate_max", "minimum_amount", "redemption",
          "term_bucket")


def offers() -> list[dict]:
    """Ofertas guardadas com nomes unificados, sem repetir a mesma condição publicada duas vezes."""
    rows = [dict(r) for r in db.fetch_all(
        f"SELECT {', '.join(FIELDS)}, collected_at FROM fixed_income_offers ORDER BY collected_at DESC")]
    issuers = issuer_names(rows)
    out, seen = [], set()
    for d in rows:
        for k in ("rate_min", "rate_max", "rate_typical", "minimum_amount"):
            d[k] = float(d[k]) if d[k] is not None else None
        root = re.sub(r"\D", "", d.get("issuer_cnpj") or "")[:8]
        d["issuer"] = issuers.get(root) or tidy(d["issuer"])
        d["distributor"] = distributor_name(d["distributor"])
        key = tuple(d[k] for k in DEDUPE)
        if key in seen:
            continue
        seen.add(key)
        d["collected_at"] = d["collected_at"].isoformat()
        out.append(d)
    return out


def sources() -> list[dict]:
    rows = db.fetch_all("SELECT source_url, max(distributor) AS distributor, count(*) AS n, max(collected_at) AS at "
                        "FROM fixed_income_offers GROUP BY source_url ORDER BY 2")
    return [{"source_url": r["source_url"], "distributor": distributor_name(r["distributor"]), "offers": r["n"],
             "collected_at": r["at"].isoformat()} for r in rows]
