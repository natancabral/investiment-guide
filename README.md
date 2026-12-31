<p align="center">
  <img src="desktop/build/icon.png" alt="Investiment Guide icon" width="128">
</p>

<h1 align="center">Investiment Guide</h1>

<p align="center">
  <strong>English</strong> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a>
</p>

<p align="center">
  Your portfolio, the market, taxes and what to learn, in an app that runs on your own computer.<br>
  Built mainly for the <strong>Brazilian stock exchange (B3)</strong> and <strong>retirement planning</strong>.<br>
  <strong>Educational</strong> analysis: it sends no orders and is not investment advice.
</p>

<p align="center">
  <a href="https://github.com/natancabral/investiment-guide/releases/latest"><strong>⬇ Download the latest version</strong></a>
  &nbsp;·&nbsp; macOS · Windows 64-bit · Linux (.deb and .rpm)
</p>

<p align="center">
  <img src="docs/images/carteira.webp" alt="Portfolio: net worth, allocation by asset class, income, capital gains and net worth over time" width="900">
</p>

## Focus

The app is built around the Brazilian investor: stocks, REITs (FIIs) and ETFs listed on **B3**, Brazilian fixed income (CDB, LCI, LCA, Tesouro Direto), Brazilian income tax (IRPF) and **planning for retirement**, including INSS (Brazilian social security). The interface is in Portuguese.

## Why use it

- **Local and private.** Database, statements and keys stay on your computer; keys are encrypted with the system keychain. No login, no cloud.
- **Your portfolio comes from the B3 statements.** Import the files from the B3 Investor Area (Área do Investidor) and the app computes average cost, realized gains, income and your net worth over time.
- **From basics to taxes.** Action Plan, stock screening, FII scores, fixed income, crypto, IRPF and stock market tax in one place.
- **Retirement in view.** The Action Plan and the projection show how your savings and contributions grow up to retirement, with the tax of each asset class and the INSS benefit, in today's money.
- **Orders you confirm.** The app turns the monthly plan into draft orders: crypto (Binance, Mercado Bitcoin), B3 stocks and FIIs through a MetaTrader 5 bridge, and US ETFs through Interactive Brokers. Everything starts in simulation; nothing is sent until you turn on real sending for a broker and confirm each order. Fixed income has no buy API for individuals, so you buy it at your bank and record it here.
- **Optional AI.** Ollama runs locally (default); Claude, OpenAI or OpenRouter if you want.

## Screens

> Screenshots use a fictitious portfolio.

### Home

Today's indices, a ticker strip, top gainers and losers (day, week, month, 3 months) and a shortcut to the beginner's guide.

<p align="center"><img src="docs/images/inicio.webp" alt="Home screen: today's indices, top gainers and losers" width="900"></p>

### Portfolio

Net worth, allocation by asset class, unrealized gains, realized gains, best and worst position and a chart of net worth against amount invested. Also in dark theme.

<p align="center"><img src="docs/images/carteira-dark.webp" alt="Portfolio in dark theme" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/proventos.webp" alt="Income received per month: FII income, dividends and JCP"><br><b>Income</b>: what was paid each month, split into FII income, dividends and JCP (interest on equity).</td>
    <td width="50%"><img src="docs/images/lancamentos.webp" alt="Buys and sells, entered and imported"><br><b>Buys and sells</b>: the transaction ledger, imported from B3 or entered by hand.</td>
  </tr>
</table>

### Plan

The **Action Plan** asks for your risk profile, time horizon and how much you will invest, splits the money by asset class, tells you what to buy today and projects 1 to 30 years ahead with the tax of each class.

<p align="center"><img src="docs/images/plano.webp" alt="Action Plan: questions, portfolio split and projection" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/avaliar.webp" alt="Stock screening: criteria met by each stock"><br><b>Stock screening</b>: type the tickers and see, criterion by criterion, whether a stock is worth studying.</td>
    <td width="50%"><img src="docs/images/rendafixa.webp" alt="Fixed income offers from banks"><br><b>Fixed income</b>: CDB, LCI, LCA and Tesouro from the banks, with net yield and yield above inflation.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/projecao.webp" alt="Net worth projection up to retirement"><br><b>Retirement projection</b>: net worth, contributions and INSS over the years, in today's money.</td>
    <td width="50%"></td>
  </tr>
</table>

### Orders

**Planejar › Ordens** creates drafts from the monthly plan (or by hand). You review each one and simulate or send it. Safeguards:

- **Simulation by default.** Real sending is turned on per broker in **Ajustes › Ordens**, with an explicit confirmation.
- **Limits.** A cap per order and per day (per currency), an optional list of allowed assets, and the general pause from recurring purchases.
- **No double sends.** Each order carries its own id (`ig-o-<n>`); a second click or a lost reply never creates a second order.
- **History.** Every order and every step (blocked, confirmed, sent, filled, cancelled) stays in the database. Real fills go to the ledger and to "plan vs. bought".
- **Funding.** The app never moves money. When the broker balance is short, it builds a Pix "copia e cola" code with the missing amount and the broker's Pix key, and you pay it in your bank app.

Brokers: all keys and accounts (B3 via brapi and MetaTrader 5, Interactive Brokers, Binance, Mercado Bitcoin, Pluggy) live in **Ajustes › Conexões**; crypto uses the accounts from recurring purchases; B3 needs a Windows machine running the bridge in [`bridges/mt5`](bridges/mt5/README.md); Interactive Brokers needs TWS or IB Gateway and `uv sync --extra trading`. Start with demo or paper accounts.

**Open Finance (Pluggy), read-only:** in **Ajustes › Conexões**, save the Pluggy keys and the ids of the connected institutions; the app reads the investments every day at 6:30 and keeps a new snapshot of the portfolio. **Carteira › Posições** shows the last read and a "Sincronizar agora" button.

### Market

<table>
  <tr>
    <td width="50%"><img src="docs/images/mercado.webp" alt="Stocks, FIIs and ETFs with 200-day average and RSI"><br><b>Stocks, FIIs and ETFs</b>: price against the 200-day moving average, RSI, drawdown from the high and an AI reading of the chart.</td>
    <td width="50%"><img src="docs/images/fiis.webp" alt="FII scores"><br><b>FII scores</b>: funds compared with others of the same type (price, income, liquidity and management).</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/cripto.webp" alt="Bitcoin price gauges"><br><b>Crypto</b>: Mayer Multiple, weekly RSI, Fear &amp; Greed and a recurring-contribution calculator.</td>
    <td width="50%"><img src="docs/images/noticias.webp" alt="News and videos with sentiment"><br><b>News and videos</b>: portals, channels and official sources, summarized and scored for sentiment by AI.</td>
  </tr>
</table>

### Taxes

Simplified or itemized return? The questionnaire builds the Brazilian income tax return (IRPF) step by step and compares both, with the rules and official sources for each year. It also computes stock market tax from the B3 trading statement.

<p align="center"><img src="docs/images/irpf.webp" alt="Income tax: questionnaire and simulation" width="900"></p>

### Learn (tips)

Two short guides, in chapters: **Everyday money** (habits, emergency fund, debt, budget, with calculators) and **Investing** (from the emergency fund to your first portfolio).

<table>
  <tr>
    <td width="50%"><img src="docs/images/habitos.webp" alt="Everyday money: chapters and budget calculator"></td>
    <td width="50%"><img src="docs/images/aprender.webp" alt="For beginners: chapters of the investing guide"></td>
  </tr>
</table>

## Install

Download the installer for your system from the [Releases](https://github.com/natancabral/investiment-guide/releases/latest) page:

| System | File | Installation |
| --- | --- | --- |
| macOS | `-mac-arm64.dmg` (Apple Silicon) or `-mac-x64.dmg` (Intel) | drag the app into Applications. Unsigned: if macOS blocks it, allow it in Settings › Privacy & Security |
| Windows | `.exe` | run the installer |
| Debian/Ubuntu | `.deb` | `sudo apt install ./<file>.deb` |
| Fedora/RHEL | `.rpm` | `sudo dnf install ./<file>.rpm` |

On first launch the app installs whatever is missing by itself (uv/Python 3.13 and the libraries; Deno, if possible) and opens, with no buttons and no administrator password, on macOS, Windows and Linux. The database (PostgreSQL 16) ships inside the app: no Docker needed. Local AI (Ollama and the `gemma3:4b` model) is installed afterwards, in the background; everything works without it except summaries and news analysis. Cloud AI keys and e-mail are optional, under Advanced settings. If you used a Docker-based version, your data is brought over automatically on first launch. The app uses its own database and ports (25441 and 28418) and does not touch the development environment.

## Getting started

1. **Portfolio:** in the B3 Investor Area, download the **Negociação** (trading) and **Movimentação** (activity) statements and import them under Carteira › Posições. They build the transaction ledger (average cost, realized gains, splits, bonus shares, income and net worth over time). The Posição (holdings) snapshot still applies to fixed income, Tesouro and private pension plans.
2. **Action Plan:** answer the questions under Planejar to see the suggested split, what to buy and the projection up to retirement.
3. **AI:** choose provider and model under Ajustes › IA. Ollama (`gemma3:4b`) is the default; for Claude, set `ANTHROPIC_API_KEY` or run `ant auth login`.

## How it's built

| Part | Technology | Role |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Collects RSS/YouTube/Copom, e-mail, B3 market data, Tesouro, macro, crypto, AI (Ollama/Claude), signals, projections, API |
| `dashboard/` | React, Vite, TypeScript | Sections in the sidebar and tabs on top, at http://localhost:36254 |
| `bridges/mt5/` | Python, MetaTrader5, FastAPI (Windows) | Bridge that sends B3 orders through the broker's MT5 terminal |
| `desktop/` | Electron | Desktop app, setup wizard and key vault |
| `db/migrations/` | Postgres 16 (applied by the analyzer, Flyway format) | Single schema |
| `config/` | YAML | `app.yaml` (intervals, watchlist, profile), `sources.yaml` (sources and blocklists) |

Rules worth reading: the Action Plan in `analyzer/src/analyzer/planner/action_plan.py`, the portfolio ledger in `analyzer/src/analyzer/portfolio/ledger.py` and the order safeguards in `analyzer/src/analyzer/execution/guard.py`.

## Development

```bash
npm run dev
```

One terminal: creates `.env` if missing, starts Postgres with the migrations, the API and the dashboard at http://localhost:36254 (with Docker Desktop running). Fill in `BRAPI_TOKEN` and `ANTHROPIC_API_KEY` in `.env` if you want. The `Makefile` still works (`make up`, `make analyzer`, `make dashboard`).

```bash
npm test
```

Evaluate AI models: `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` writes `docs/llm-eval.md`. Run at login: see `ops/README.md`.

## Building

| Command | Builds | Where to run |
| --- | --- | --- |
| `npm run build` | everything the system can build | macOS: all four |
| `npm run build:mac` | `.dmg` arm64 and x64 | macOS |
| `npm run build:win` | `.exe` x64 installer | macOS or Windows |
| `npm run build:deb` | `.deb` x64 | macOS or Linux |
| `npm run build:rpm` | `.rpm` x64 | macOS or Linux |

Dependencies are installed automatically. For `.rpm` on macOS, the script runs `brew install rpm` if needed; on Linux, install the `rpm`/`rpm-build` package first. Windows and Linux have not yet been tested on a real machine.

Third-party libraries and data: [THIRD_PARTY.md](THIRD_PARTY.md).

## License

The MIT License. See [LICENSE](LICENSE).

## Author

<table>
  <tr>
    <td>
      <img src="https://github.com/natancabral.png?s=100" width="100"/>
    </td>
    <td>
      Natan Cabral<br />
      <a href="mailto:natancabral@hotmail.com">natancabral@hotmail.com</a><br />
      <a href="https://github.com/natancabral/">https://github.com/natancabral/</a>
    </td>
  </tr>
</table>
