from analyzer.mail.providers import _parse, matches
from analyzer.mail.service import safe_name


def test_sender_rules():
    assert matches("avisos@investidor.b3.com.br", "b3.com.br")
    assert matches("A@X.com", "a@x.com")
    assert not matches("golpe@b3.com.br.evil.com", "b3.com.br")
    assert not matches("x@falsab3.com.br", "b3.com.br")


def test_attachment_name_cannot_escape_folder():
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("..") == "anexo"


def test_parse_mime():
    raw = (b"From: B3 <a@b3.com.br>\r\nSubject: Extrato\r\nMessage-ID: <1@x>\r\n"
           b'Content-Type: multipart/mixed; boundary="z"\r\n\r\n--z\r\nContent-Type: text/plain\r\n\r\nola\r\n'
           b'--z\r\nContent-Type: text/csv\r\nContent-Disposition: attachment; filename="p.csv"\r\n\r\na,b\r\n--z--\r\n')
    mail = _parse(raw)
    assert mail.sender == "a@b3.com.br" and mail.text.strip() == "ola"
    assert mail.attachments[0][0] == "p.csv"


def test_long_secret_is_split_for_windows(monkeypatch):
    from analyzer import vault as cofre
    from analyzer.mail import accounts

    vault = {}
    monkeypatch.setattr(cofre.keyring, "set_password", lambda s, k, v: vault.__setitem__(k, v))
    monkeypatch.setattr(cofre.keyring, "get_password", lambda s, k: vault.get(k))
    monkeypatch.setattr(cofre.keyring, "delete_password", lambda s, k: vault.pop(k, None))
    accounts._store("outlook:a@b.com", "x" * 2500)
    assert max(len(v) for v in vault.values()) <= cofre.CHUNK
    assert accounts._load("outlook:a@b.com") == "x" * 2500
    accounts._store("outlook:a@b.com", "curto")
    assert vault == {"outlook:a@b.com": "curto"}
