"""Linha de comando: analyzer serve | run | migrate | eval | import-portfolio | check | mail."""

from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import sys
from pathlib import Path


def _exit_with_parent() -> None:
    """Usado pelo app de desktop: ele deixa um pipe aberto no stdin deste processo. Quando o app termina, de
    qualquer jeito (fechado, Ctrl+C, travou, foi morto), o sistema fecha o pipe e o servidor se encerra junto.
    Sem isso, cada abertura deixava um servidor órfão coletando em segundo plano."""
    import signal
    import threading
    import time

    def watch() -> None:
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except (OSError, ValueError):
            pass
        logging.getLogger(__name__).info("o app fechou: encerrando o servidor")
        signal.raise_signal(signal.SIGTERM)  # o uvicorn para o agendador e fecha as conexões
        time.sleep(15)
        os._exit(0)  # não parou a tempo

    threading.Thread(target=watch, name="exit-with-parent", daemon=True).start()


def _port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _mail(action: str) -> None:
    """Dados sensíveis chegam por stdin (JSON), nunca por argumento de linha de comando."""
    from analyzer.mail import accounts, providers

    def emit(**data) -> None:
        print(json.dumps(data, ensure_ascii=False), flush=True)

    try:
        data = json.loads(sys.stdin.read() or "{}") if action in ("add-gmail", "remove") else {}
        if action == "add-gmail":
            account = {"provider": "gmail", "address": data["address"].strip()}
            accounts.add("gmail", account["address"], data["password"].replace(" ", ""))
            try:
                providers.check(account)
            except Exception:
                accounts.remove("gmail", account["address"])
                raise
            emit(ok=True, address=account["address"])
        elif action == "add-outlook":
            emit(ok=True, address=accounts.outlook_connect(lambda code, url: emit(code=code, url=url)))
        elif action == "remove":
            accounts.remove(data["provider"], data["address"])
            emit(ok=True)
        elif action == "test":
            for account in accounts.list_accounts():
                providers.check(account)
            emit(ok=True)
        else:
            emit(ok=True, accounts=accounts.list_accounts())
    except Exception as exc:
        emit(ok=False, error=str(exc))


def main() -> None:
    parser = argparse.ArgumentParser(prog="analyzer", description="Investiment Guide analyzer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="API + agendador (roda o ciclo a cada N minutos)")
    s.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "28417")))
    s.add_argument("--no-scheduler", action="store_true")
    s.add_argument("--no-run-now", action="store_true", help="não roda um ciclo ao subir")

    r = sub.add_parser("run", help="roda um job uma vez")
    r.add_argument("job", nargs="?", default="cycle",
                   choices=["cycle", "collect", "email", "market", "crypto", "signals", "news", "html_sources", "digest",
                            "fees", "institution_suggestions", "plan_rules"])

    e = sub.add_parser("eval", help="compara modelos na leitura de notícias (docs/llm-eval.md)")
    e.add_argument("--models", default="ollama:gemma3:4b",
                   help="lista separada por vírgula: ollama:<modelo>, claude:<modelo>, finbert")

    i = sub.add_parser("import-portfolio", help="importa XLSX da Área do Investidor B3 ou CSV simples")
    i.add_argument("file", type=Path)

    sub.add_parser("migrate", help="aplica as migrações pendentes de db/migrations (o serve já faz isso)")
    d = sub.add_parser("db-import", help="copia todos os dados de outro banco para o DATABASE_URL (saída em JSON)")
    d.add_argument("--from", dest="source", required=True, help="URL do banco de origem")
    sub.add_parser("check", help="testa as APIs externas e imprime JSON")
    m = sub.add_parser("mail", help="contas de e-mail (usado pelo app; saída em JSON)")
    m.add_argument("action", choices=["list", "add-gmail", "add-outlook", "remove", "test"])

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "migrate":
        from analyzer.migrate import migrate

        applied = migrate()
        print("aplicadas: " + ", ".join(applied) if applied else "banco já está em dia")
    elif args.cmd == "db-import":
        from analyzer.config import database_url
        from analyzer.db_import import copy_all

        copied = copy_all(args.source, database_url())
        print(json.dumps({"ok": True, "tables": len(copied), "rows": sum(copied.values())}))
    elif args.cmd == "check":
        from analyzer.checks import run_checks

        print(json.dumps(run_checks(), ensure_ascii=False))
    elif args.cmd == "mail":
        _mail(args.action)
    elif args.cmd == "serve":
        import uvicorn

        from analyzer.api.app import create_app

        if _port_in_use(args.port):  # falha antes de ligar o agendador, sem deixar processo meio vivo
            raise SystemExit(f"A porta {args.port} já está em uso: o analyzer já está rodando. "
                             "Para parar: make stop")
        if os.getenv("INVEST_EXIT_WITH_PARENT") == "1":
            _exit_with_parent()
        uvicorn.run(create_app(with_scheduler=not args.no_scheduler, run_now=not args.no_run_now),
                    host="127.0.0.1", port=args.port)
    elif args.cmd == "run":
        from analyzer.jobs import JOBS

        JOBS[args.job]()
    elif args.cmd == "eval":
        from analyzer.nlp.evaluate import run_eval

        print(run_eval(args.models.split(",")))
    elif args.cmd == "import-portfolio":
        from analyzer.portfolio import importer

        content = args.file.read_bytes()
        rows = importer.parse_b3_xlsx(content) if args.file.suffix in (".xlsx", ".xls") else importer.parse_csv(content)
        print(f"{len(rows)} posições importadas (import_id {importer.save(rows)})")


if __name__ == "__main__":
    main()
