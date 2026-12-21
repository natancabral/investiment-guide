#!/usr/bin/env python3
"""Sobe a versão do projeto em todos os arquivos que a guardam.

Uso:
  bump-version.py --hook            chamado pelo .githooks/post-commit
  bump-version.py minor|patch       sobe à mão, só na cópia de trabalho

Regra (o major nunca muda):
  fix: ...        -> patch   0.2.0 -> 0.2.1
  qualquer outro  -> minor   0.2.1 -> 0.3.0

No modo --hook, o commit que acabou de ser feito é refeito (amend) já com a
versão nova e ganha a tag vX.Y.Z. Amend, rebase, cherry-pick e revert não
sobem versão. Para pular uma vez: SKIP_VERSION_BUMP=1 git commit ...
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


def hook() -> None:
    if os.environ.get("SKIP_VERSION_BUMP"):
        return
    # Só commits novos: "commit:", "commit (initial):", "commit (merge):".
    # Amend, rebase, cherry-pick e revert deixam outro texto no reflog.
    action = git("reflog", "-1", "--format=%gs", "HEAD", check=False)
    if not re.match(r"commit( \((initial|merge)\))?:", action):
        return

    def head_blob(rel):
        r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    subject = git("log", "-1", "--format=%s")
    kind = "patch" if PATCH_RE.match(subject) else "minor"
    new = bump(version_from(head_blob), kind)

    # 1. blobs novos, a partir do conteúdo do HEAD (não da cópia de trabalho)
    entries = {}
    for rel in TARGETS:
        old = head_blob(rel)
        if old is None and rel != "VERSION":
            continue
        sha = git("hash-object", "-w", "--stdin", input=rewrite(rel, old or "", new)).strip()
        entries[rel] = (sha, git("rev-parse", f"HEAD:{rel}", check=False).strip() if old is not None else None)

    # 2. árvore nova num índice temporário, sem tocar no índice do usuário
    tmp_index = str(Path(git("rev-parse", "--git-dir").strip()).resolve() / "index.bump")
    env = {"GIT_INDEX_FILE": tmp_index}
    try:
        git("read-tree", "HEAD", env=env)
        for rel, (sha, _) in entries.items():
            git("update-index", "--add", "--cacheinfo", f"100644,{sha},{rel}", env=env)
        tree = git("write-tree", env=env).strip()
    finally:
        Path(tmp_index).unlink(missing_ok=True)

    # 3. refaz o commit com a mesma mensagem, autor e pais
    head = git("rev-parse", "HEAD").strip()
    raw = git("cat-file", "commit", head)
    message = raw.split("\n\n", 1)[1] if "\n\n" in raw else ""
    name, email, date = git("log", "-1", "--format=%an%x00%ae%x00%ad", "--date=raw").split("\x00")
    parents = [a for p in git("rev-parse", "HEAD^@").split() for a in ("-p", p)]
    commit = git(
        "commit-tree", tree, *parents, input=message,
        env={"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": date.strip()},
    ).strip()
    git("update-ref", "-m", f"commit (amend): versão {new}", "HEAD", commit, head)

    # 4. índice e cópia de trabalho acompanham (sem engolir mudanças não commitadas)
    for rel, (sha, old_sha) in entries.items():
        staged = git("ls-files", "-s", "--", rel).split()
        if not staged or staged[1] == old_sha:
            git("update-index", "--add", "--cacheinfo", f"100644,{sha},{rel}")
        p = ROOT / rel
        if p.exists() or rel == "VERSION":
            p.write_text(rewrite(rel, p.read_text() if p.exists() else "", new))

    if not git("tag", "-l", f"v{new}").strip():
        git("tag", f"v{new}")
    print(f"versão {new} ({kind})")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--hook"]:
        hook()
    elif len(args) == 1 and args[0] in ("minor", "patch"):
        manual(args[0])
    else:
        raise SystemExit(__doc__)
