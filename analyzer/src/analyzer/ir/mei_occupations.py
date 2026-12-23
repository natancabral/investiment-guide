"""Ocupações permitidas ao MEI (Anexo XI da Resolução CGSN 140/2018), do Portal do Empreendedor (gov.br).

A página oficial monta a tabela por JavaScript a partir da API do portal (Plone): uma página por letra, com
um bloco "table" de duas colunas (OCUPAÇÃO, CNAE). A lista não traz o tipo de atividade; ele sai da seção do
CNAE, que define o percentual isento do lucro (8%, 16% ou 32%). Atualizada uma vez por mês.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime

log = logging.getLogger(__name__)
PAGE = "https://www.gov.br/empresas-e-negocios/pt-br/empreendedor/quero-ser-mei/atividades-permitidas"
API = "https://www.gov.br/empresas-e-negocios/++api++/pt-br/empreendedor/quero-ser-mei/atividades-permitidas"
CNAE_RE = re.compile(r"^\d{4}-\d/\d{2}$")
MIN_ROWS = 300  # abaixo disso a leitura falhou: não apaga a lista guardada
STALE_DAYS = 30


def atividade(cnae: str) -> str:
    """Tipo de atividade pelo CNAE (seções da CNAE 2.0), para o percentual de presunção do lucro do MEI."""
    digits = re.sub(r"\D", "", cnae)
    division, group = int(digits[:2]), digits[:4]
    if group in ("4921", "4922", "4923", "4924", "4929", "5011", "5012", "5091", "5099"):
        return "transporte_passageiros"
    if group in ("4930", "5021", "5022", "5030"):
        return "transporte_cargas"
    if 45 <= division <= 47:
        return "comercio"
    if 5 <= division <= 33:
        return "industria"
    return "servicos"


def _text(node) -> str:
    """Junta o texto de uma célula do editor do Plone (listas de nós com 'text' e 'children')."""
    if isinstance(node, dict):
        return (node.get("text") or "") + "".join(_text(c) for c in node.get("children", []))
    if isinstance(node, list):
        return " ".join(_text(n) for n in node)
    return ""


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def parse_letter(page: dict, letter: str) -> list[dict]:
    """Linhas (ocupação, CNAE) de uma página de letra. Ignora cabeçalho e linhas sem CNAE válido."""
    out = []
    for block in (page.get("blocks") or {}).values():
        table = block.get("table") if isinstance(block, dict) else None
        if not table:
            continue
        for row in table.get("rows", []):
            cells = [_clean(_text(c.get("value"))) for c in row.get("cells", [])]
            if len(cells) < 2 or not CNAE_RE.match(cells[1]):
                continue
            out.append({"occupation": cells[0], "cnae": cells[1], "atividade": atividade(cells[1]), "letter": letter,
                        "source_url": f"{PAGE}/{letter}", "page_modified": page.get("modified")})
    return out


def fetch() -> list[dict]:
    from analyzer.market import http

    index = http.get(API, headers={"Accept": "application/json"}).json()
    letters = [i["@id"].rstrip("/").rsplit("/", 1)[-1] for i in index.get("items", [])]
    rows: dict[str, dict] = {}
    for letter in letters:
        page = http.get(f"{API}/{letter}", headers={"Accept": "application/json"}).json()
        for r in parse_letter(page, letter):
            rows.setdefault(r["occupation"], r)
    return list(rows.values())


def update() -> int:
    """Baixa a lista e troca a guardada. Devolve quantas ocupações ficaram."""
    from analyzer import db

    rows = fetch()
    if len(rows) < MIN_ROWS:
        raise RuntimeError(f"lista do MEI veio com só {len(rows)} ocupações; mantida a anterior")
    db.execute_many(
        "INSERT INTO mei_occupations (occupation, cnae, atividade, letter, source_url, page_modified, fetched_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, now()) ON CONFLICT (occupation) DO UPDATE SET cnae = EXCLUDED.cnae, "
        "atividade = EXCLUDED.atividade, letter = EXCLUDED.letter, source_url = EXCLUDED.source_url, "
        "page_modified = EXCLUDED.page_modified, fetched_at = now()",
        [(r["occupation"], r["cnae"], r["atividade"], r["letter"], r["source_url"], r["page_modified"]) for r in rows])
    db.execute("DELETE FROM mei_occupations WHERE NOT (occupation = ANY(%s))", ([r["occupation"] for r in rows],))
    return len(rows)


def stale() -> bool:
    from analyzer import db

    row = db.fetch_one("SELECT count(*) AS n, min(fetched_at) AS at FROM mei_occupations")
    if not row or not row["n"]:
        return True
    return (datetime.now(row["at"].tzinfo) - row["at"]).days >= STALE_DAYS


def all_rows() -> list[dict]:
    from analyzer import db

    rows = db.fetch_all("SELECT occupation, cnae, atividade, page_modified, fetched_at FROM mei_occupations "
                        "ORDER BY occupation")
    return [{**r, "page_modified": r["page_modified"].isoformat() if r["page_modified"] else None,
             "fetched_at": r["fetched_at"].isoformat()} for r in rows]


def norm(s: str) -> str:
    return _clean(unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper())


def is_allowed(occupation: str, names: list[str]) -> bool | None:
    """True/False se a ocupação está na lista oficial; None se a lista não estiver carregada."""
    if not names:
        return None
    return norm(occupation) in {norm(n) for n in names}
