"""Pix copia e cola (BR Code estático, padrão EMV do Banco Central) para depositar na corretora.

O app não move dinheiro: só monta o código com a chave Pix da corretora e o valor que falta. A pessoa cola o código
no app do banco e confirma lá. Corretoras só aceitam depósito vindo de conta no mesmo CPF.
"""

from __future__ import annotations

import re
import unicodedata

from analyzer.execution.money import to_decimal


def _field(tag: str, value: str) -> str:
    if len(value) > 99:
        raise ValueError(f"campo {tag} do Pix passa de 99 caracteres")
    return f"{tag}{len(value):02d}{value}"


def _plain(text: str, size: int) -> str:
    """Nome e cidade do recebedor: sem acento, maiúsculas, no tamanho do padrão."""
    ascii_ = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9 .\-]", "", ascii_).strip().upper()[:size] or "NA"


def crc16(payload: str) -> str:
    """CRC16-CCITT (polinômio 0x1021, início 0xFFFF), como pede o manual do BR Code."""
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def brcode(key: str, amount_minor: int | None, name: str, city: str, txid: str = "***") -> str:
    key = key.strip()
    if not key:
        raise ValueError("cadastre a chave Pix da corretora")
    txid = re.sub(r"[^A-Za-z0-9]", "", txid)[:25] or "***"
    payload = (_field("00", "01")
               + _field("26", _field("00", "br.gov.bcb.pix") + _field("01", key))
               + _field("52", "0000") + _field("53", "986"))
    if amount_minor:
        payload += _field("54", f"{to_decimal(amount_minor):.2f}")
    payload += (_field("58", "BR") + _field("59", _plain(name, 25)) + _field("60", _plain(city, 15))
                + _field("62", _field("05", txid)) + "6304")
    return payload + crc16(payload)
