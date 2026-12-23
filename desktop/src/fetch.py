"""Baixa um .zip ou .tar.* e extrai na pasta indicada, sem depender de unzip, zstd ou curl no sistema.

O app roda isto com o Python 3.14 do uv (o tarfile lê .tar.zst a partir do 3.14):
    uv run --no-project --python 3.14 python -c <este arquivo> URL DESTINO
"""

import os
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path


def download(url: str, file: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as r, open(file, "wb") as out:
        total, done, last = int(r.headers.get("Content-Length") or 0), 0, 0.0
        while chunk := r.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
            if time.monotonic() - last > 5:
                last = time.monotonic()
                print(f"baixando {done >> 20} MB" + (f" de {total >> 20} MB" if total else ""), flush=True)


def extract(file: Path, dest: Path) -> None:
    if file.name.endswith(".zip"):
        with zipfile.ZipFile(file) as z:
            for info in z.infolist():
                path = z.extract(info, dest)
                mode = info.external_attr >> 16
                if mode & 0o111:  # o zipfile não guarda a permissão de execução
                    os.chmod(path, mode & 0o777)
        return
    with tarfile.open(file, "r:zst" if file.name.endswith(".zst") else "r:*") as t:
        t.extractall(dest, filter="tar")


def main() -> None:
    url, dest = sys.argv[1], Path(sys.argv[2]).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / url.rsplit("/", 1)[-1]
        download(url, file)
        print(f"extraindo em {dest}", flush=True)
        extract(file, dest)
    shutil.rmtree(dest / "__MACOSX", ignore_errors=True)


main()
