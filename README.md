<p align="center">
  <img src="desktop/build/icon.png" alt="Ícone do Investiment Guide" width="128">
</p>

<h1 align="center">Investiment Guide</h1>

<p align="center">Versão 0.1.0 · macOS, Windows 64 bits, Linux (.deb e .rpm)</p>

Plataforma local de acompanhamento de investimentos (análise **educacional**, sem envio de ordens).

<p align="center">
  <img src="docs/images/inicio.webp" alt="Tela Início: índices, maiores altas e baixas do dia e gráfico do Ibovespa" width="900">
</p>

<p align="center">
  <img src="docs/images/planejar.webp" alt="Tela Planejar: divisão da carteira por tipo de investimento e o que comprar hoje" width="900">
</p>

## Instalar e rodar

Baixe o projeto e abra o arquivo do seu sistema:

| Sistema | Como abrir |
| --- | --- |
| macOS | duplo clique em `start.command` |
| Windows | duplo clique em `start.cmd` |
| Linux | `./start.sh` |

Ou, com o Node.js 22.12+ instalado:

```bash
npm start
```

Esse comando instala as dependências, compila o dashboard e abre o app. Na primeira abertura, o assistente instala o que faltar (Docker Desktop, uv/Python 3.13, Deno, Ollama).

### Instalar a partir do pacote gerado

| Sistema | Arquivo em `desktop/release/` | Instalação |
| --- | --- | --- |
| macOS | `Investiment Guide-0.1.0-<arch>.dmg` | arraste o app para Aplicativos. Sem assinatura: se o macOS bloquear, libere em Ajustes › Privacidade e Segurança |
| Windows | `investiment-guide-desktop-0.1.0-win-x64.exe` | execute o instalador |
| Debian/Ubuntu | `investiment-guide-desktop-0.1.0-linux-amd64.deb` | `sudo apt install ./<arquivo>.deb` |
| Fedora/RHEL | `investiment-guide-desktop-0.1.0-linux-x86_64.rpm` | `sudo dnf install ./<arquivo>.rpm` |

## Gerar o build

| Comando | Gera | Onde rodar |
| --- | --- | --- |
| `npm run build` | todos os que o sistema consegue | macOS: os quatro |
| `npm run build:mac` | `.dmg` (arquitetura do Mac usado) | macOS |
| `npm run build:win` | instalador `.exe` x64 | macOS ou Windows |
| `npm run build:deb` | `.deb` x64 | macOS ou Linux |
| `npm run build:rpm` | `.rpm` x64 | macOS ou Linux |

As dependências são instaladas automaticamente. Para o `.rpm` no macOS, o script roda `brew install rpm` se faltar; no Linux, instale o pacote `rpm`/`rpm-build` antes. Windows e Linux ainda não foram testados em uma máquina real.

## Como é feito

| Parte | Tecnologia | Função |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Coleta RSS/YouTube/Copom, e-mail, mercado B3, Tesouro, macro, cripto, IA (Ollama/Claude), sinais, projeções, API |
| `dashboard/` | React, Vite, TypeScript | 9 telas em http://localhost:36254 |
| `db/migrations/` | Postgres 16 (aplicadas pelo analyzer, formato Flyway) | Schema único |
| `config/` | YAML | `app.yaml` (intervalos, watchlist, perfil), `sources.yaml` (fontes e bloqueios) |

## App de desktop (Electron)

No Linux o assistente abre a página oficial de cada requisito, e o Docker precisa rodar sem sudo. Na primeira abertura ele também pede as chaves, testa as APIs e conecta o e-mail. Sem login. Chaves cifradas com o cofre do sistema. O app usa banco e portas próprios (25440 e 28418) e não mexe no ambiente de desenvolvimento.

## Desenvolvimento

```bash
npm run dev
```

Um terminal só: cria o `.env` se faltar, sobe o Postgres com as migrações, a API e o dashboard em http://localhost:36254 (Docker Desktop aberto). Preencha `BRAPI_TOKEN` e `ANTHROPIC_API_KEY` no `.env` se quiser. Testes: `npm test`. O `Makefile` continua valendo (`make up`, `make analyzer`, `make dashboard`).

Plano de Ação: perfil, percentuais, o que comprar e reserva opcional, histórico desde 2004 e projeção de 1 a 30 anos com IR por classe, e avaliação das ações que você digitar (regras em `analyzer/src/analyzer/planner/action_plan.py`).
IA: Ollama (padrão, `gemma3:4b`), Claude, OpenAI ou OpenRouter; provedor e modelo na aba IA. Claude: defina `ANTHROPIC_API_KEY` ou rode `ant auth login`.
Carteira: importe o Excel da Área do Investidor B3 na tela Carteira (ou `analyzer import-portfolio arquivo.xlsx`).
Avaliar modelos: `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` gera `docs/llm-eval.md`.
Rodar no login: ver `ops/README.md`.
