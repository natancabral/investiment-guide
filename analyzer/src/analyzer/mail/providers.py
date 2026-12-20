"""Leitura (só leitura) e envio: Gmail por IMAP/SMTP, Hotmail/Outlook pelo Microsoft Graph.

A busca é sempre filtrada pelos remetentes configurados: o resto da caixa não é baixado.
"""

from __future__ import annotations

import base64
import email
import imaplib
import smtplib
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

import httpx

from analyzer.mail import accounts

GRAPH = "https://graph.microsoft.com/v1.0/me"
MAX_PER_SENDER = 25
MAX_ATTACHMENT = 15 * 1024 * 1024


@dataclass
class Mail:
    message_id: str
    sender: str
    subject: str
    received_at: datetime | None
    text: str
    html: str
    attachments: list[tuple[str, bytes]] = field(default_factory=list)


def matches(sender: str, rule: str) -> bool:
    """rule é um endereço (a@b.com) ou um domínio (b.com, vale para subdomínios)."""
    sender, rule = sender.lower(), rule.lower().lstrip("@")
    if "@" in rule:
        return sender == rule
    domain = sender.rpartition("@")[2]
    return domain == rule or domain.endswith("." + rule)


def _gmail(account: dict) -> imaplib.IMAP4_SSL:
    imap = imaplib.IMAP4_SSL("imap.gmail.com", timeout=60)
    imap.login(account["address"], accounts.secret(account))
    return imap


def _parse(raw: bytes) -> Mail:
    msg = email.message_from_bytes(raw, policy=policy.default)
    try:
        received = parsedate_to_datetime(msg["date"]) if msg["date"] else None
    except ValueError:
        received = None
    plain = msg.get_body(preferencelist=("plain",))
    rich = msg.get_body(preferencelist=("html",))
    files = [(p.get_filename(), p.get_payload(decode=True)) for p in msg.iter_attachments() if p.get_filename()]
    return Mail(str(msg["message-id"] or hash(raw)), parseaddr(str(msg["from"]))[1], str(msg["subject"] or ""), received,
                plain.get_content() if plain else "", rich.get_content() if rich else "",
                [(n, d) for n, d in files if d and len(d) <= MAX_ATTACHMENT])


def _fetch_gmail(account: dict, rules: list[str], days: int) -> Iterator[Mail]:
    with _gmail(account) as imap:
        imap.select("INBOX", readonly=True)
        since = (datetime.now(UTC) - timedelta(days=days)).strftime("%d-%b-%Y")
        for rule in rules:
            _, data = imap.search(None, "SINCE", since, "FROM", '"' + rule.replace('"', "") + '"')
            for num in data[0].split()[-MAX_PER_SENDER:]:
                _, parts = imap.fetch(num, "(BODY.PEEK[])")
                mail = _parse(parts[0][1])
                if matches(mail.sender, rule):
                    yield mail


def _fetch_outlook(account: dict, rules: list[str], days: int) -> Iterator[Mail]:
    headers = {"Authorization": f"Bearer {accounts.outlook_token(account)}"}
    since = datetime.now(UTC) - timedelta(days=days)
    with httpx.Client(headers=headers, timeout=60) as http:
        for rule in rules:
            r = http.get(f"{GRAPH}/messages", params={"$search": f'"from:{rule.replace(chr(34), "")}"', "$top": MAX_PER_SENDER,
                                                      "$select": "id,receivedDateTime,from"})
            r.raise_for_status()
            for m in r.json()["value"]:
                sender = (m.get("from") or {}).get("emailAddress", {}).get("address", "")
                if not matches(sender, rule) or datetime.fromisoformat(m["receivedDateTime"]) < since:
                    continue
                raw = http.get(f"{GRAPH}/messages/{m['id']}/$value")
                raw.raise_for_status()
                yield _parse(raw.content)


def fetch(account: dict, rules: list[str], days: int = 30) -> Iterator[Mail]:
    if not rules:
        return iter(())
    return (_fetch_gmail if account["provider"] == "gmail" else _fetch_outlook)(account, rules, days)


def check(account: dict) -> None:
    if account["provider"] == "gmail":
        with _gmail(account) as imap:
            imap.select("INBOX", readonly=True)
    else:
        httpx.get(f"{GRAPH}/mailFolders/inbox", timeout=30,
                  headers={"Authorization": f"Bearer {accounts.outlook_token(account)}"}).raise_for_status()


def send_to_self(account: dict, subject: str, body: str) -> None:
    """O app só envia para o próprio endereço da conta."""
    if account["provider"] == "gmail":
        msg = EmailMessage()
        msg["From"] = msg["To"] = account["address"]
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
            smtp.login(account["address"], accounts.secret(account))
            smtp.send_message(msg)
        return
    msg = EmailMessage()
    msg["To"] = account["address"]
    msg["Subject"] = subject
    msg.set_content(body)
    httpx.post(f"{GRAPH}/sendMail", content=base64.b64encode(msg.as_bytes()), timeout=60, headers={
        "Authorization": f"Bearer {accounts.outlook_token(account)}", "Content-Type": "text/plain"}).raise_for_status()
