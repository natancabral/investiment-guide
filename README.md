# Investiment Guide

Plataforma local de acompanhamento de investimentos (análise **educacional**, sem envio de ordens).

| Parte | Tecnologia | Função |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Coleta RSS/YouTube/Copom, e-mail, mercado B3, Tesouro, macro, cripto, IA (Ollama/Claude), sinais, projeções, API |
| `dashboard/` | React, Vite, TypeScript | 9 telas em http://localhost:36254 |
| `db/migrations/` | Flyway + Postgres 16 | Schema único |
| `config/` | YAML | `app.yaml` (intervalos, watchlist, perfil), `sources.yaml` (fontes e bloqueios) |

## App de desktop (Electron)

```bash
cd desktop && npm install && npm run build:mac
```

Gera `desktop/release/`. Também há `build:win` (instalador NSIS x64), `build:deb` e `build:rpm` (x64; no Mac o rpm exige `brew install rpm`). O assistente instala os requisitos com Homebrew (macOS) ou winget (Windows); no Linux ele abre a página oficial de cada um, e o Docker precisa rodar sem sudo. Windows e Linux ainda não foram testados em uma máquina real. Na primeira abertura o assistente instala o que faltar (Docker Desktop, uv/Python 3.13, Deno, Ollama), pede as chaves, testa as APIs e conecta o e-mail. Sem login. Chaves cifradas com o cofre do sistema. O app usa banco e portas próprios (25440 e 28418) e não mexe no ambiente de desenvolvimento.

## Desenvolvimento
```bash
cp .env.example .env     # preencha BRAPI_TOKEN (opcional) e, se quiser, ANTHROPIC_API_KEY
make up                  # Postgres + migrações (Docker Desktop aberto)
make analyzer            # terminal 1: API + agendador (ciclo a cada 60 min, configurável)
make dashboard           # terminal 3: http://localhost:36254
```
Plano de Ação: perfil, percentuais, o que comprar e reserva opcional, histórico desde 2004 e projeção de 1 a 30 anos com IR por classe, e avaliação das ações que você digitar (regras em `analyzer/src/analyzer/planner/action_plan.py`).
IA: Ollama (padrão, `gemma3:4b`), Claude, OpenAI ou OpenRouter; provedor e modelo na tela Configurações. Claude: defina `ANTHROPIC_API_KEY` ou rode `ant auth login`.
Carteira: importe o Excel da Área do Investidor B3 na tela Carteira (ou `analyzer import-portfolio arquivo.xlsx`).
Avaliar modelos: `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` gera `docs/llm-eval.md`.
Rodar no login: ver `ops/README.md`.
