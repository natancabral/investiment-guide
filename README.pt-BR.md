<p align="center">
  <img src="desktop/build/icon.png" alt="Ícone do Investiment Guide" width="128">
</p>

<h1 align="center">Investiment Guide</h1>

<p align="center">
  <a href="README.md">English</a> · <strong>Português</strong> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a>
</p>

<p align="center">
  Sua carteira, o mercado, o imposto e o que estudar, num app que roda no seu computador.<br>
  Feito principalmente para a <strong>bolsa brasileira (B3)</strong> e o <strong>plano de aposentadoria</strong>.<br>
  Análise <strong>educacional</strong>: não envia ordens e não é recomendação de investimento.
</p>

<p align="center">
  <a href="https://github.com/natancabral/investiment-guide/releases/latest"><strong>⬇ Baixar a última versão</strong></a>
  &nbsp;·&nbsp; macOS · Windows 64 bits · Linux (.deb e .rpm)
</p>

<p align="center">
  <img src="docs/images/carteira.webp" alt="Carteira: patrimônio, alocação por classe, proventos, ganho de capital e evolução do patrimônio" width="900">
</p>

## Foco

O app é pensado para o investidor brasileiro: ações, FIIs e ETFs da **B3**, renda fixa (CDB, LCI, LCA, Tesouro Direto), Imposto de Renda (IRPF) e o **planejamento da aposentadoria**, incluindo o INSS.

## Por que usar

- **Local e privado.** Banco, extratos e chaves ficam no seu computador; as chaves são cifradas com o cofre do sistema. Sem login, sem nuvem.
- **A carteira sai do extrato da B3.** Importe os arquivos da Área do Investidor e o app calcula preço médio, resultado das vendas, proventos e o patrimônio ao longo do tempo.
- **Do básico ao imposto.** Plano de Ação, avaliação de ações, nota de FIIs, renda fixa, cripto, IRPF e IR da bolsa no mesmo lugar.
- **A aposentadoria à vista.** O Plano de Ação e a projeção mostram como o patrimônio e os aportes crescem até a aposentadoria, com o IR de cada classe e o INSS, em valores de hoje.
- **IA opcional.** Ollama roda local (padrão); Claude, OpenAI ou OpenRouter se você quiser.

## Telas

> As capturas usam uma carteira fictícia.

### Início

Índices do dia, faixa de cotações, quem subiu e quem caiu (dia, semana, mês, 3 meses) e um atalho para o guia de iniciantes.

<p align="center"><img src="docs/images/inicio.webp" alt="Tela Início: índices do dia, maiores altas e baixas" width="900"></p>

### Carteira

Patrimônio, alocação por classe, ganho em aberto, resultado das vendas, melhor e pior posição e o gráfico do patrimônio contra o valor aplicado. Também em tema escuro.

<p align="center"><img src="docs/images/carteira-dark.webp" alt="Carteira em tema escuro" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/proventos.webp" alt="Proventos recebidos por mês: rendimentos, dividendos e JCP"><br><b>Proventos</b>: o que caiu na conta por mês, separado em rendimento, dividendo e JCP.</td>
    <td width="50%"><img src="docs/images/lancamentos.webp" alt="Compras e vendas lançadas e importadas"><br><b>Compras e vendas</b>: o livro de movimentações, importado da B3 ou lançado à mão.</td>
  </tr>
</table>

### Planejar

O **Plano de Ação** pergunta seu perfil, prazo e quanto vai investir, divide o dinheiro por classe, diz o que comprar hoje e projeta de 1 a 30 anos com o IR de cada classe.

<p align="center"><img src="docs/images/plano.webp" alt="Plano de Ação: perguntas, divisão da carteira e projeção" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/avaliar.webp" alt="Avaliar ações: critérios atendidos por cada ação"><br><b>Avaliar ações</b>: digite os códigos e veja, critério a critério, se vale estudar a compra.</td>
    <td width="50%"><img src="docs/images/rendafixa.webp" alt="Ofertas de renda fixa dos bancos"><br><b>Renda fixa</b>: CDB, LCI, LCA e Tesouro dos bancos, com o rendimento líquido e acima da inflação.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/projecao.webp" alt="Projeção de patrimônio até a aposentadoria"><br><b>Projeção</b>: patrimônio, aportes e INSS ao longo dos anos, em valores de hoje.</td>
    <td width="50%"></td>
  </tr>
</table>

### Mercado

<table>
  <tr>
    <td width="50%"><img src="docs/images/mercado.webp" alt="Ações, FIIs e ETFs com média de 200 dias e RSI"><br><b>Ações, FIIs e ETFs</b>: preço contra a média de 200 dias, RSI, queda desde a máxima e leitura do gráfico pela IA.</td>
    <td width="50%"><img src="docs/images/fiis.webp" alt="Nota de FIIs"><br><b>Nota de FIIs</b>: fundos comparados com os do mesmo tipo (preço, renda, liquidez e gestão).</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/cripto.webp" alt="Réguas de preço do Bitcoin"><br><b>Cripto</b>: Mayer Multiple, RSI semanal, Fear &amp; Greed e a calculadora de aporte recorrente.</td>
    <td width="50%"><img src="docs/images/noticias.webp" alt="Notícias e vídeos com sentimento"><br><b>Notícias e vídeos</b>: portais, canais e fontes oficiais, resumidos e com sentimento pela IA.</td>
  </tr>
</table>

### Imposto

Simplificada ou completa? O questionário monta a declaração por etapas e compara as duas, com as regras e fontes oficiais de cada ano. Também calcula o IR da bolsa a partir do extrato de negociação.

<p align="center"><img src="docs/images/irpf.webp" alt="Imposto de Renda: questionário e simulação" width="900"></p>

### Aprender (dicas)

Dois guias curtos, em capítulos: **Dinheiro no dia a dia** (hábitos, reserva, dívidas, orçamento, com calculadoras) e **Investir** (da reserva de emergência à primeira carteira).

<table>
  <tr>
    <td width="50%"><img src="docs/images/habitos.webp" alt="Dinheiro no dia a dia: capítulos e calculadora de orçamento"></td>
    <td width="50%"><img src="docs/images/aprender.webp" alt="Para iniciantes: capítulos do guia de investimentos"></td>
  </tr>
</table>

## Instalar

Baixe o instalador do seu sistema na página de [Releases](https://github.com/natancabral/investiment-guide/releases/latest):

| Sistema | Arquivo | Instalação |
| --- | --- | --- |
| macOS | `-mac-arm64.dmg` (Apple Silicon) ou `-mac-x64.dmg` (Intel) | arraste o app para Aplicativos. Sem assinatura: se o macOS bloquear, libere em Ajustes › Privacidade e Segurança |
| Windows | `.exe` | execute o instalador |
| Debian/Ubuntu | `.deb` | `sudo apt install ./<arquivo>.deb` |
| Fedora/RHEL | `.rpm` | `sudo dnf install ./<arquivo>.rpm` |

Na primeira abertura o app instala sozinho o que faltar (uv/Python 3.13 e as bibliotecas; o Deno, se possível) e abre, sem botões nem senha de administrador, no macOS, no Windows e no Linux. O banco de dados (PostgreSQL 16) vem dentro do app: não precisa de Docker. A IA local (Ollama e o modelo `gemma3:4b`) é instalada depois, em segundo plano; sem ela tudo funciona, menos resumos e análise de notícias. Chaves de IA na nuvem e e-mail ficam em Configurações avançadas, opcionais. Quem usava uma versão com Docker tem os dados trazidos sozinhos na primeira abertura. O app usa banco e portas próprios (25441 e 28418) e não mexe no ambiente de desenvolvimento.

## Primeiros passos

1. **Carteira:** na Área do Investidor B3, baixe os extratos de **Negociação** e **Movimentação** e importe em Carteira › Posições. Eles montam o livro de movimentações (preço médio, resultado das vendas, desdobramentos, bonificações, proventos e o patrimônio ao longo do tempo). A foto da Posição continua valendo para renda fixa, Tesouro e previdência.
2. **Plano de Ação:** responda as perguntas em Planejar para ver a divisão sugerida, o que comprar e a projeção.
3. **IA:** escolha provedor e modelo em Ajustes › IA. Ollama (`gemma3:4b`) é o padrão; para Claude, defina `ANTHROPIC_API_KEY` ou rode `ant auth login`.

## Como é feito

| Parte | Tecnologia | Função |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Coleta RSS/YouTube/Copom, e-mail, mercado B3, Tesouro, macro, cripto, IA (Ollama/Claude), sinais, projeções, API |
| `dashboard/` | React, Vite, TypeScript | Seções na barra lateral e abas no topo, em http://localhost:36254 |
| `desktop/` | Electron | App de desktop, assistente de instalação e cofre de chaves |
| `db/migrations/` | Postgres 16 (aplicadas pelo analyzer, formato Flyway) | Schema único |
| `config/` | YAML | `app.yaml` (intervalos, watchlist, perfil), `sources.yaml` (fontes e bloqueios) |

Regras que valem ler: Plano de Ação em `analyzer/src/analyzer/planner/action_plan.py` e livro da carteira em `analyzer/src/analyzer/portfolio/ledger.py`.

## Desenvolvimento

```bash
npm run dev
```

Um terminal só: cria o `.env` se faltar, sobe o Postgres com as migrações, a API e o dashboard em http://localhost:36254 (Docker Desktop aberto). Preencha `BRAPI_TOKEN` e `ANTHROPIC_API_KEY` no `.env` se quiser. O `Makefile` continua valendo (`make up`, `make analyzer`, `make dashboard`).

```bash
npm test
```

Avaliar modelos de IA: `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` gera `docs/llm-eval.md`. Rodar no login: ver `ops/README.md`.

## Gerar o build

| Comando | Gera | Onde rodar |
| --- | --- | --- |
| `npm run build` | todos os que o sistema consegue | macOS: os quatro |
| `npm run build:mac` | `.dmg` arm64 e x64 | macOS |
| `npm run build:win` | instalador `.exe` x64 | macOS ou Windows |
| `npm run build:deb` | `.deb` x64 | macOS ou Linux |
| `npm run build:rpm` | `.rpm` x64 | macOS ou Linux |

As dependências são instaladas automaticamente. Para o `.rpm` no macOS, o script roda `brew install rpm` se faltar; no Linux, instale o pacote `rpm`/`rpm-build` antes. Windows e Linux ainda não foram testados em uma máquina real.

Bibliotecas e dados de terceiros: [THIRD_PARTY.md](THIRD_PARTY.md).

## Licença

Licença MIT. Veja [LICENSE](LICENSE).

## Autor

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
