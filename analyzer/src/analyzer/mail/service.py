"""Os três usos do e-mail: notas/extratos, newsletters como notícia e envio do resumo diário."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import date
from pathlib import Path

from analyzer import db
from analyzer.collector.feeds import extract_article
from analyzer.config import ROOT, setting
from analyzer.mail import accounts, providers

log = logging.getLogger(__name__)
ATTACHMENTS = ROOT / "analyzer" / "data" / "email_attachments"
DOC_TYPES = (".pdf", ".xlsx", ".xls", ".csv")
DEFAULTS = {"statement_senders": ["b3.com.br"], "newsletter_senders": [], "send_digest": False, "send_alerts": True}


def preferences() -> dict:
    return {**DEFAULTS, **(setting("email_preferences") or {})}


def safe_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]", "_", Path(name).name).lstrip(".")[-120:] or "anexo"


def _save_documents(account: dict, mail: providers.Mail) -> int:
    n = 0
    key = hashlib.sha256(f"{account['address']}{mail.message_id}".encode()).hexdigest()[:16]
    for filename, content in mail.attachments:
        name = safe_name(filename)
        if not name.lower().endswith(DOC_TYPES):
            continue
        path = ATTACHMENTS / key / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        n += db.fetch_one(
            "INSERT INTO email_documents (account, message_id, sender, subject, received_at, filename, path) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
            (account["address"], mail.message_id, mail.sender, mail.subject[:300], mail.received_at, name,
             str(path))) is not None
    return n


def _save_newsletter(rule: str, mail: providers.Mail) -> int:
    slug = "email-" + re.sub(r"[^a-z0-9]+", "-", rule.lower()).strip("-")
    db.execute("INSERT INTO sources (slug, name, kind, url, category, preferred, enabled) "
               "VALUES (%s, %s, 'email', %s, 'newsletter', false, true) ON CONFLICT (slug) DO NOTHING",
               (slug, f"Newsletter {rule}", f"mailto:{mail.sender}"))
    text = (extract_article(mail.html) if mail.html else None) or mail.text.strip() or None
    h = hashlib.sha256(mail.message_id.encode()).hexdigest()
    return db.fetch_one(
        "INSERT INTO articles (source_slug, url, url_hash, kind, title, content, author, published_at) "
        "VALUES (%s, %s, %s, 'article', %s, %s, %s, %s) ON CONFLICT (url_hash) DO NOTHING RETURNING id",
        (slug, f"email:{h}", h, mail.subject or "(sem assunto)", text, mail.sender, mail.received_at)) is not None


def sync() -> int:
    """Busca nas contas conectadas. Devolve quantos itens novos entraram."""
    prefs, total, failures = preferences(), 0, []
    for account in accounts.list_accounts():
        try:
            for mail in providers.fetch(account, prefs["statement_senders"]):
                total += _save_documents(account, mail)
            for rule in prefs["newsletter_senders"]:
                for mail in providers.fetch(account, [rule]):
                    total += _save_newsletter(rule, mail)
        except Exception as exc:
            log.warning("e-mail %s falhou: %s", account["address"], exc)
            failures.append(f"{account['address']}: {exc}")
    if failures:
        raise RuntimeError("; ".join(failures))
    return total


def send_digest() -> int:
    if not preferences()["send_digest"]:
        return 0
    digest = db.fetch_one("SELECT content FROM digests ORDER BY created_at DESC LIMIT 1")
    if not digest:
        return 0
    sent = 0
    for account in accounts.list_accounts():
        try:
            providers.send_to_self(account, f"Resumo diário {date.today():%d/%m/%Y}", digest["content"])
            sent += 1
        except Exception as exc:
            log.warning("não enviei o resumo para %s: %s", account["address"], exc)
    return sent
