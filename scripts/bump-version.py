#!/usr/bin/env python3
"""Sobe a versão do projeto em todos os arquivos que a guardam.

Uso:
  bump-version.py --build           chamado pelo build dos instaladores
  bump-version.py minor|patch       sobe à mão, só na cópia de trabalho

A versão só muda no build, não a cada commit. Regra (o major nunca muda),
olhando os commits desde a última tag vX.Y.Z:
  só fix: ...     -> patch   0.2.0 -> 0.2.1
  qualquer outro  -> minor   0.2.1 -> 0.3.0

No modo --build sai um commit "chore: versão X.Y.Z" só com os arquivos da
versão, e a tag vX.Y.Z. Sem commit novo desde a última tag, nada muda (gerar
mac e win em seguida dá a mesma versão). Para pular: SKIP_VERSION_BUMP=1
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# arquivo -> (regex, quantas ocorrências trocar). None = arquivo inteiro.
TARGETS: dict[str, tuple[str, int] | None] = {
    "VERSION": None,
    "package.json": (r'^(  "version": )"[^"]*"', 1),
    "dashboard/package.json": (r'^(  "version": )"[^"]*"', 1),
    "desktop/package.json": (r'^(  "version": )"[^"]*"', 1),
    # topo do lock e packages[""] são as duas primeiras ocorrências
    "dashboard/package-lock.json": (r'^(\s*"version": )"[^"]*"', 2),
    "desktop/package-lock.json": (r'^(\s*"version": )"[^"]*"', 2),
    "analyzer/pyproject.toml": (r'^(version = )"[^"]*"', 1),
    "analyzer/uv.lock": (r'^(name = "analyzer"\nversion = )"[^"]*"', 1),
}
PATCH_RE = re.compile(r"^fix\b", re.I)


def git(*args: str, input: str | None = None, env: dict | None = None, check=True) -> str:
    r = subprocess.run(
        ["git", *args], cwd=ROOT, input=input, capture_output=True, text=True,
        env={**os.environ, **(env or {})},
    )
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} falhou: {r.stderr.strip()}")
    return r.stdout


def rewrite(rel: str, text: str, version: str) -> str:
    spec = TARGETS[rel]
    if spec is None:
        return version + "\n"
    pattern, count = spec
    new, n = re.subn(pattern, rf'\g<1>"{version}"', text, count=count, flags=re.M)
    if n == 0:
        print(f"aviso: versão não encontrada em {rel}", file=sys.stderr)
    return new


def bump(version: str, kind: str) -> str:
    major, minor, patch = (int(p) for p in version.strip().split("."))
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise SystemExit(f"tipo inválido: {kind} (use minor ou patch)")


def version_from(read) -> str:
    """read(rel) -> conteúdo ou None. VERSION manda; package.json é o fallback."""
    v = read("VERSION")
    if v and v.strip():
        return v.strip()
    m = re.search(r'"version":\s*"([^"]+)"', read("package.json") or "")
    return m.group(1) if m else "0.1.0"


def manual(kind: str) -> None:
    def read(rel):
        p = ROOT / rel
        return p.read_text() if p.exists() else None

    new = bump(version_from(read), kind)
    for rel in TARGETS:
        p = ROOT / rel
        if rel == "VERSION" or p.exists():
            p.write_text(rewrite(rel, read(rel) or "", new))
    print(new)


def build() -> None:
    """Sobe a versão antes de gerar os instaladores: commit "chore: versão X.Y.Z" só com os arquivos da versão, e tag.

    Sem commit novo desde a última tag (outro alvo do mesmo build, ou build repetido) a versão fica como está.
    """
    if os.environ.get("SKIP_VERSION_BUMP"):
        return
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ROOT, capture_output=True).returncode != 0:
        return  # fora de um repositório git (código baixado em .zip): gera com a versão que está

    def read(rel):
        p = ROOT / rel
        return p.read_text() if p.exists() else None

    current = version_from(read)
    last = git("describe", "--tags", "--abbrev=0", "--match", "v*", check=False).strip()
    if last and not git("rev-list", f"{last}..HEAD").strip():
        print(f"versão {current} (sem commit novo desde {last})")
        return

    files = [rel for rel in TARGETS if (ROOT / rel).exists()]
    dirty = git("status", "--porcelain", "--", *files).strip()
    if dirty:
        raise SystemExit(f"Commite antes de gerar: há mudanças em arquivos da versão\n{dirty}")

    subjects = git("log", "--format=%s", f"{last}..HEAD" if last else "HEAD").splitlines()
    kind = "patch" if subjects and all(PATCH_RE.match(s) for s in subjects) else "minor"
    new = bump(current, kind)
    for rel in files:
        (ROOT / rel).write_text(rewrite(rel, read(rel) or "", new))
    git("commit", "-q", "-m", f"chore: versão {new}", "--", *files)
    git("tag", f"v{new}")
    print(f"versão {new} ({kind}, {len(subjects)} commits desde {last or 'o início'})")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--build"]:
        build()
    elif len(args) == 1 and args[0] in ("minor", "patch"):
        manual(args[0])
    else:
        raise SystemExit(__doc__)
