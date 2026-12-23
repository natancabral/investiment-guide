# Plano: módulo "IR" (Imposto de Renda da pessoa física)

> Documento de planejamento, escrito em 23/12/2026. **Fases 1 e 2 implementadas em 23/12/2026** (`analyzer/src/analyzer/ir/`, `V11__ir.sql`, tela `/irpf`, `tests/test_ir.py`). Já entraram também a curva de PGBL e o "plano de saúde no CPF" (previstos para a fase 3).
> Também em 23/12/2026: Plano de Ação passa a usar o perfil do IR no PGBL (`ir/plan_link.py`); ocupações do MEI vêm da lista oficial (`ir/mei_occupations.py`, tabela `mei_occupations`, 468 itens); plano de saúde dividido em CPF e MEI; etapa de patrimônio (ficha Bens e Direitos e obrigatoriedade).
> FGTS (Lei 8.036/1990, arts. 13 e 15, conferidos no texto literal): depósitos no relatório do IR e bloco separado no Plano de Ação. Relatório do IR com a projeção do ano mês a mês (salário, férias, 13º em duas parcelas, INSS, IR retido, FGTS, lucro do MEI e acerto da declaração).
> Valores da seção 4 conferidos nas fontes oficiais: o teto do desconto simplificado para o ano-calendário 2026 é **R$ 17.640,00** (Lei 15.270/2025). Tabela do INSS 2026 e limite do MEI seguem "pendentes" (lidos só em resumo da página oficial).
> Postura: a de um contador experiente que explica, simula e prepara a conversa com o profissional.
> O módulo **não** entrega a declaração, **não** acessa o e-CAC e **não** faz recomendação de investimento.

## 1. Objetivo

Responder, com números e fontes, às perguntas que um contribuinte faz todo ano:

1. Para mim, a declaração **simplificada** ou a **completa** é a melhor? Quanto muda?
2. **PGBL** compensa? Quanto aportar até 31/12 e quanto isso economiza de verdade (já descontando o "empate" com o desconto simplificado)?
3. Como entram **dependentes** (filho, cônjuge), **saúde**, **educação** e **plano de saúde** (no CPF ou pago pelo CNPJ)?
4. Tenho **renda extra** (MEI, aluguel, autônomo, exterior, bolsa, cripto)? O que é isento, o que é tributável e o que é exclusivo na fonte?
5. O que muda com as leis novas (Lei 15.270/2025: faixa de isenção até R$ 5 mil, redutor, tributação mínima de altas rendas e dividendos)?
6. Que **documentos** juntar, quais **prazos** cumprir e o que **levar ao contador**?

### Fora do escopo (de propósito)
- Transmitir a declaração ou gerar o arquivo `.DEC` da Receita.
- Guardar CPF, senha gov.br ou certificado digital.
- Indicar produto, seguradora ou fundo específico. O módulo mostra a conta. A decisão é do usuário.
- Planejamento de pessoa jurídica além do MEI (Simples, Presumido e Real ficam para depois).

## 2. Como o módulo se encaixa no que já existe

| Já existe | Uso no módulo IR |
|---|---|
| `planner/rules.py` + tabelas `plan_rules`/`plan_rule_changes` (valor, fonte, trecho de evidência, `checked_at`, conferência semanal por Claude web ou IA local) | Mesmo padrão para as regras do IR, mas **versionadas por ano-calendário** (tabela nova `ir_rules`) |
| `planner/tax.py` (`pgbl_deduction_limit`, `pgbl_refund`, `pgbl_regressive_rate`) | Migra para `ir/` e passa a considerar o empate com a simplificada (hoje o `pgbl_refund` superestima a economia) |
| `planner/ir_bolsa.py` + tela "IR da bolsa" | Os resultados (ganhos isentos, tributação exclusiva e prejuízos a compensar) alimentam as fichas de renda variável da simulação anual |
| `collector/` + `config/sources.yaml` (rss, youtube, html, official) + `media/transcript.py` | Fontes novas com `category: imposto`; vídeos transcritos viram material de explicação, **nunca** fonte de número |
| `llm/providers.py` (`provider_for(task)`, fallback Ollama/Claude/OpenAI) | Tarefas novas: `ir_rules` (conferir valores) e `ir_explain` (parecer em linguagem de contador) |
| `plan_runs` (respostas + resultado em JSONB, histórico, download JSON) | Mesmo desenho para `ir_simulations` |
| Formulário do Plano de Ação em `localStorage` | Rascunho do questionário em `localStorage`. O definitivo vai para o Postgres |
| Tela "Impostos 2027" e `TaxInfo.tsx` | Continuam (são sobre investimentos). Ganham um link para o módulo IR |

Estrutura nova:

```
analyzer/src/analyzer/ir/
  __init__.py
  rules.py         # regras versionadas por ano, seed, conferência (espelha planner/rules.py)
  tables.py        # tabela progressiva mensal/anual, redutor da Lei 15.270, IRPFM
  engine.py        # simulação anual: simplificada x completa, fichas, imposto devido/restituir
  strategies.py    # PGBL ótimo, quem declara o dependente, saúde no CPF x CNPJ, MEI
  mei.py           # lucro, parcela isenta (8/16/32%), parcela tributável, alertas de CNAE
  calendar.py      # prazos do ano (IRPF, DASN-SIMEI, carnê-leão, PGBL 31/12, DARF bolsa)
  checklist.py     # documentos a juntar, a partir das respostas
  research.py      # fontes, ranking de confiabilidade, conferência das regras, novidades
  explain.py       # parecer por IA restrito a regras e fontes do banco
  schemas.py       # Pydantic: questionário, resultado, parecer
db/migrations/V11__ir.sql
dashboard/src/pages/ir/  (IrHome, Questionario, Simulacao, Estrategias, Calendario, Documentos, Regras, Novidades)
analyzer/tests/test_ir_*.py
```

## 3. Fontes de informação e hierarquia de confiança

Regra de ouro de contador: **número só vem de norma ou da Receita**. Notícia, contabilidade e vídeo servem para descobrir que algo mudou e para explicar, nunca para fixar um valor sozinhos.

| Nível | Tipo | Exemplos | Pode fixar valor? |
|---|---|---|---|
| 1 | Norma | Leis e MPs no Planalto (`planalto.gov.br/ccivil_03`), Diário Oficial (`in.gov.br`), Instruções Normativas no Sijut (`normas.receita.fazenda.gov.br`, base: IN RFB 1.500/2014 e as INs anuais da DIRPF), Lei 15.270/2025, LC 123/2006 e Resolução CGSN 140/2018 (MEI) | **Sim** |
| 2 | Receita/Governo | "Perguntas e Respostas IRPF" do ano (PDF oficial), páginas de IRPF e de tabelas no `gov.br/receitafederal`, notícias da Receita, Portal do Empreendedor (`gov.br/empresas-e-negocios`, lista de ocupações do MEI) | **Sim** (com referência à norma) |
| 3 | Contabilidade | CFC/CRCs, portais contábeis com RSS (ex.: Contábeis, Jornal Contábil) | Não: só sinaliza mudança e explica |
| 4 | Imprensa | Agência Brasil, Valor e os portais já em `sources.yaml` | Não: só sinaliza mudança |
| 5 | Vídeo | Canal oficial da Receita no YouTube e canais de contadores escolhidos pelo usuário (transcritos) | Não: só explicação e "veja também" |

Detalhes de implementação:
- Novas entradas em `config/sources.yaml` com `category: imposto` e um campo novo `trust: 1..5`. Cada feed é conferido (HTTP 200 com itens) antes de entrar, como já é feito hoje. IDs de canal e URLs de RSS **só entram depois de conferidos**. Não inventar.
- O `blocklist` atual continua valendo.
- Filtro `TAX_WORDS` (já existe em `rules.py`) ampliado com termos de IRPF: `dedu[cç]`, `dependente`, `carn[eê]-le[aã]o`, `PGBL`, `livro-caixa`, `DIRPF`, `restitui`, `MEI`, `DASN`, `15\.270`, `IRPFM`.
- `research.py` guarda, por artigo, o nível de confiança e as regras que ele menciona (tabela `ir_rule_mentions`). A tela "Novidades" mostra primeiro o nível 1–2.

### Conferência automática das regras (igual ao `plan_rules`, mais rígida)
1. Toda semana (e diariamente entre fevereiro e maio, época da declaração), as regras conferidas há mais de 7 dias entram na fila.
2. **Com Claude:** busca na web com `allowed_domains` restrito aos níveis 1 e 2. **Sem Claude:** a IA local lê o que já foi coletado (níveis 1 e 2 primeiro) e as páginas de origem.
3. O valor só muda se o **trecho citado** contiver o número novo (reaproveitar `grounded()` e `plausible()`) **e** a URL for de nível 1 ou 2. Mudança vinda só de nível 3–5 vira **"pendente de confirmação"** e não entra na conta.
4. Cada mudança vai para `ir_rule_changes`, com valor antigo, valor novo, fonte e trecho. A tela mostra o selo "conferido em dd/mm/aaaa" e a fonte de cada número.
5. Regra com `checked_at` acima de 30 dias ou pendente: a simulação mostra um aviso no topo.

## 4. Regras a modelar (seed inicial, por ano-calendário)

Todos os valores entram no seed **com a fonte e o trecho** e são reconferidos pelo passo 3 antes de liberar o módulo. Os números abaixo são o ponto de partida para pesquisa, não estão validados.

| Chave | Descrição | Observação |
|---|---|---|
| `tabela_mensal` / `tabela_anual` | Faixas e parcelas a deduzir | Faixa isenta e redutor da Lei 15.270/2025 a partir de 2026 (isenção efetiva até R$ 5 mil/mês, redução parcial até ~R$ 7.350) |
| `desconto_simplificado_pct` / `_teto` | 20% dos rendimentos tributáveis, com teto (~R$ 16.754,34 no último valor conhecido) | Conferir o teto do ano-calendário 2026 |
| `dependente_anual` | ~R$ 2.275,08 | |
| `educacao_teto` | ~R$ 3.561,50 por pessoa | Só ensino formal; curso livre não entra |
| `saude` | Sem teto, exige recibo e CPF/CNPJ do prestador | Plano no CPF do titular ou de dependente; reembolso abate |
| `pgbl_pct` | 12% dos rendimentos tributáveis | Exige contribuição ao RGPS ou RPPS; aporte até 31/12; dependente maior de 16 também precisa contribuir |
| `inss` | Dedução integral do INSS pago | |
| `pensao_judicial` | Integral, por decisão judicial ou escritura | |
| `livro_caixa` | Autônomo com carnê-leão | |
| `mei_presuncao` | 8% comércio/indústria, 16% transporte de passageiros, 32% serviços | Parcela isenta = presunção × receita bruta. O restante do lucro só é tributável se houver escrituração que comprove |
| `mei_limite` | Teto de faturamento anual do MEI | Conferir se mudou |
| `irpfm` | Tributação mínima para renda acima de R$ 600 mil por ano, crescente até 10% em R$ 1,2 milhão | Lei 15.270/2025 |
| `dividendos_irrf` | 10% sobre o que passar de R$ 50 mil por mês da mesma empresa | Já existe em `plan_rules`: reaproveitar |
| `decimo_terceiro` | Tributação exclusiva | Não entra na base da simplificada nem da completa |
| `obrigatoriedade_*` | Limites de quem é obrigado a declarar (rendimentos, bens, bolsa, atividade rural) | Mudam todo ano |
| `prazos_*` | Prazo da DIRPF, DASN-SIMEI (31/05), carnê-leão (último dia útil do mês seguinte) | `calendar.py` |

## 5. Questionário (perguntas de contador)

Assistente em etapas, com progresso salvo a cada etapa. Linguagem simples, com um "por que perguntamos isso" em cada bloco. Nenhum campo obrigatório além do ano e da renda principal: o que faltar vira **suposição explícita** no resultado.

**Etapa 0: ano**
- Ano-calendário que você quer simular (padrão: o corrente) e se quer projetar o próximo.

**Etapa 1: você e sua família**
- Estado civil e regime (casado, união estável).
- O cônjuge tem renda? Declara junto (como dependente) ou separado?
- Filhos e outros dependentes: idade, se estudam (escola, faculdade), se têm renda. Inclui "planejo ter um filho no ano X" como cenário.
- Pensão alimentícia paga ou recebida (judicial ou escritura)?

**Etapa 2: rendimentos**
- CLT: salário bruto mensal, INSS e IRRF do holerite (ou "não sei, estime"), 13º, férias, PLR. Atalho: importar os valores do informe de rendimentos (digitados, sem PDF na primeira versão).
- Mais de um emprego no ano?
- MEI: atividade (lista de ocupações com o tipo comércio, serviço ou transporte), faturamento anual, despesas (DAS, contador, insumos), se há escrituração (livro-caixa ou contador). Pergunta-alerta: "sua ocupação está na lista do MEI?" (várias atividades de TI não estão).
- Autônomo ou carnê-leão, aluguel recebido, pensão, rendimentos do exterior.
- Investimentos: puxar da Carteira e do "IR da bolsa" (ganhos, prejuízos, dividendos, JCP) com confirmação; renda fixa (informe do banco); cripto.

**Etapa 3: despesas dedutíveis**
- Saúde: plano (de quem, **pago pelo CPF ou pelo CNPJ**), consultas, dentista, psicólogo, exames, com reembolsos.
- Educação por pessoa.
- Previdência: PGBL já aportado no ano, VGBL (não deduz, só informativo), previdência da empresa e FAPI.
- Doações incentivadas (ECA, idoso), que abatem do imposto devido na completa.

**Etapa 4: patrimônio e obrigações**
- Bens acima dos limites de obrigatoriedade (imóvel, veículo, saldo, participação no MEI).
- Dívidas e financiamentos.

**Etapa 5: objetivos**
- "Quero pagar menos imposto este ano", "quero me organizar para o próximo ano", "quero saber se preciso de contador".
- Horizonte do dinheiro que iria para PGBL (menos de 2, 2–10 ou mais de 10 anos) e se ele é separado da reserva de emergência. Isso não vira recomendação, mas entra na lista de **riscos** do resultado.

Validações de contador (avisos no próprio formulário):
- Plano de saúde pago pelo CNPJ → "não é dedutível na pessoa física; leve ao contador".
- Dependente com renda → "a renda dele entra na sua declaração".
- PGBL sem contribuição ao INSS → "não deduz".
- Faturamento do MEI acima do teto, ou ocupação fora da lista → alerta vermelho.
- Despesa de educação com curso livre ou idiomas → "não é dedutível".

## 6. Armazenamento (cache + SQL)

- **Rascunho:** `localStorage` (`ir:draft:<ano>`), gravado a cada etapa. Funciona sem API.
- **Definitivo:** Postgres, ao concluir uma etapa ou clicar em "Salvar".
- **Cache de cálculo:** resultado guardado com o hash das respostas e a versão das regras. Se nada mudou, não recalcula. Se uma regra mudou, a simulação antiga ganha o selo "regras mudaram desde esta simulação, recalcular?".

`db/migrations/V11__ir.sql` (formato Flyway, aplicado pelo analyzer):

```sql
-- Regras do IR por ano-calendário, com fonte e evidência (como plan_rules)
CREATE TABLE ir_rules (
    year        INTEGER NOT NULL,          -- ano-calendário
    key         TEXT NOT NULL,
    value       JSONB NOT NULL,            -- número ou estrutura (ex.: faixas da tabela)
    unit        TEXT NOT NULL,             -- pct | brl | table | date
    category    TEXT NOT NULL,             -- tabela | deducao | limite | mei | prazo | obrigatoriedade
    label       TEXT NOT NULL,
    legal_basis TEXT,                      -- "Lei 9.250/1995, art. 8º, II, b"
    source_url  TEXT,
    source_trust SMALLINT,                 -- 1..5 (seção 3)
    evidence    TEXT,
    status      TEXT NOT NULL DEFAULT 'confirmado',  -- confirmado | pendente | previsto
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_by  TEXT NOT NULL DEFAULT 'inicial',
    PRIMARY KEY (year, key)
);
CREATE TABLE ir_rule_changes (
    id BIGSERIAL PRIMARY KEY, year INTEGER NOT NULL, key TEXT NOT NULL,
    old_value JSONB, new_value JSONB NOT NULL, source_url TEXT, evidence TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (year, key) REFERENCES ir_rules (year, key) ON DELETE CASCADE
);

-- Respostas do questionário: uma linha por ano, com histórico de versões
CREATE TABLE ir_profiles (
    id          BIGSERIAL PRIMARY KEY,
    year        INTEGER NOT NULL,
    label       TEXT,                      -- "2026 real", "2027 com filho"
    scenario    BOOLEAN NOT NULL DEFAULT false,
    answers     JSONB NOT NULL,
    step        SMALLINT NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ir_profiles_year_idx ON ir_profiles (year, updated_at DESC);

-- Cada simulação fica inteira, como plan_runs
CREATE TABLE ir_simulations (
    id            BIGSERIAL PRIMARY KEY,
    profile_id    BIGINT REFERENCES ir_profiles (id) ON DELETE CASCADE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    answers_hash  TEXT NOT NULL,
    rules_version TEXT NOT NULL,           -- hash das ir_rules usadas
    best_model    TEXT NOT NULL,           -- simplificada | completa
    result        JSONB NOT NULL,          -- os dois modelos, estratégias, riscos, checklist
    explanation   JSONB,                   -- parecer da IA com citações
    UNIQUE (profile_id, answers_hash, rules_version)
);

-- Artigos e vídeos ligados a regras (para "Novidades" e para a conferência)
CREATE TABLE ir_rule_mentions (
    article_id BIGINT NOT NULL REFERENCES articles (id) ON DELETE CASCADE,
    rule_key   TEXT NOT NULL,
    trust      SMALLINT NOT NULL,
    PRIMARY KEY (article_id, rule_key)
);
```

Privacidade: não pedir nem guardar CPF, nome de terceiros ou número de documento. O backup (`backup.py`) passa a incluir essas tabelas, com um aviso na tela de que o arquivo exportado contém dados financeiros pessoais.

## 7. Motor de cálculo (funções puras e testadas)

`engine.simulate(answers, rules) -> Result`:
1. Monta as fichas: tributáveis (PJ, PF/carnê-leão, MEI tributável), isentos (MEI isento, poupança, dividendos até o limite, LCI/LCA antigas), exclusivos (13º, aplicações, JCP), renda variável (do `ir_bolsa`).
2. **Simplificada:** base = tributáveis − min(20%, teto). **Completa:** base = tributáveis − (INSS + dependentes + saúde + educação limitada + PGBL limitado a 12% + pensão + livro-caixa).
3. Imposto pela tabela anual, com o redutor da Lei 15.270; na completa, abatimento de doações incentivadas; menos o IRRF e o carnê-leão pagos → **a pagar ou a restituir** nos dois modelos.
4. IRPFM, se a renda total passar do limite.
5. Saída: os dois modelos lado a lado, a diferença, a **alíquota efetiva** e a **marginal**, e cada linha com a regra e a fonte usadas (rastreável).

`strategies.py`:
- **PGBL ótimo:** aporte de empate (o valor em que a completa passa a valer a pena), economia marginal por real acima dele, economia no teto de 12%, gráfico "aporte × economia". Mostra também o outro lado: IR no resgate (regressiva 35% → 10% sobre o total; progressiva) e o custo de taxa de administração e carregamento, com valor presente da economia em horizontes de 2, 10 e 20 anos.
- **Dependentes:** quando os dois têm renda, testa as combinações (filho com um, com o outro, cônjuge como dependente ou declarações separadas) e mostra a de menor imposto **do casal**.
- **Saúde no CPF × CNPJ:** quanto a dedução valeria se o plano estivesse no CPF. Sempre com o aviso "decisão para validar com o contador" (envolve a contabilidade do MEI).
- **MEI:** parcela isenta, parcela tributável com e sem escrituração, alerta de ocupação, DASN-SIMEI.
- **Cenários:** duplicar o perfil ("2027 com filho", "2027 com PGBL no teto") e comparar.

Tudo devolve **explicação estruturada** (passos da conta e regra usada), não só o número.

## 8. Parecer por IA ("como um contador explicaria")

`explain.py`, tarefa `ir_explain` no `provider_for`:
- Entrada: o `Result` (números já calculados pelo motor, a IA **não** calcula), as regras usadas com fonte e até 10 trechos de nível 1–3 relevantes.
- Saída (schema Pydantic): resumo em 5 linhas, "o que pesa a seu favor", "o que pesa contra e riscos", "perguntas para levar ao contador", e citações (cada frase com número aponta para uma regra ou URL do banco).
- Validação: frase com número sem citação é descartada. Se a IA citar uma URL fora do banco, a resposta é rejeitada e gerada de novo (ou cai para o texto padrão).
- Guarda-corpos no prompt: não indicar produto ou instituição, não dizer "você deve investir", diferenciar adiamento de isenção, sempre lembrar o prazo de 31/12 para PGBL e a liquidez.

## 9. Telas (menu novo "IR" no topo)

1. **Início do IR:** status do ano (questionário x% completo, melhor modelo, a pagar ou restituir estimado, próximos prazos) e alertas (regra pendente, MEI acima do teto, falta de recibos).
2. **Questionário:** assistente da seção 5.
3. **Simulação:** simplificada × completa lado a lado, conta passo a passo expansível e a fonte de cada linha.
4. **Estratégias:** PGBL (gráfico de aporte × economia, empate, teto, resgate), dependentes, saúde, MEI e cenários.
5. **Calendário:** prazos do ano com contagem regressiva (PGBL 31/12, DIRPF, DASN-SIMEI, carnê-leão, DARF da bolsa).
6. **Documentos:** checklist gerado das respostas (informes, recibos de saúde com CNPJ/CPF, comprovantes de educação, extrato do PGBL, DASN, livro-caixa) com marcar como "já tenho".
7. **Para o contador:** resumo exportável (PDF e Markdown via `exportPage.ts`), com números, suposições e perguntas abertas.
8. **Regras e fontes:** tabela `ir_rules` com selo de conferência, histórico de mudanças e botão "conferir agora".
9. **Novidades:** notícias e vídeos de IR filtrados por confiança, ligados às regras que mencionam.

Rodapé fixo: "Simulação educacional com regras conferidas em dd/mm/aaaa. Não substitui contador nem o programa da Receita."

## 10. API

```
GET    /ir/rules?year=           regras + status + última conferência
POST   /ir/rules/refresh         conferir agora (job)
GET    /ir/rules/changes
GET    /ir/profiles?year=        | POST /ir/profiles | PATCH /ir/profiles/{id} | DELETE ...
POST   /ir/profiles/{id}/duplicate   cria cenário
POST   /ir/simulate              {profile_id} -> Result (usa cache por hash)
POST   /ir/simulate/{id}/explain parecer por IA
GET    /ir/simulations?profile_id= | GET /ir/simulations/{id}.json
GET    /ir/calendar?year=
GET    /ir/checklist/{profile_id}
GET    /ir/news?trust_max=3&rule=
GET    /ir/mei/occupations?q=    ocupações permitidas (da fonte oficial, em cache)
```

Jobs no `scheduler.py`: `ir_rules_refresh` (semanal, diário de fevereiro a maio) e coleta das fontes `imposto` dentro do `collect_all` já existente.

## 11. Testes (o que faz o módulo ser confiável)

- **Casos de ouro:** 15 a 20 perfis com resultado conferido à mão contra o exemplo das "Perguntas e Respostas" e o simulador oficial da Receita (CLT simples, CLT + MEI serviços, casal com filho, autônomo com carnê-leão, aposentado acima de 65 anos, alta renda com IRPFM, dividendos acima de R$ 50 mil por mês). Um deles reproduz o caso desta conversa: CLT de ~R$ 16 mil/mês, MEI de serviços com ~R$ 5 mil/mês, plano de saúde pelo CNPJ, sem dependentes, cenário com filho no ano seguinte.
- **Fronteiras:** cada faixa da tabela, teto do simplificado, empate do PGBL, limite de educação, faixa do redutor da Lei 15.270.
- **Propriedades:** imposto nunca negativo; mais dedução nunca aumenta o imposto; a completa com zero deduções nunca é melhor que a simplificada.
- **Conferência de regras:** trecho sem o número não muda o valor; URL de nível 3+ deixa a regra pendente (mocks como em `test_planner.py`).
- **Parecer:** número sem citação é removido; URL inventada é rejeitada.
- **Front:** rascunho salvo e restaurado; aviso de "regras mudaram".

## 12. Entregas em fases

| Fase | Entrega | Critério de pronto |
|---|---|---|
| 1. Base de regras | `V11__ir.sql`, `ir/rules.py` com seed do ano 2026 conferido (níveis 1–2), tela "Regras e fontes" | Toda regra com fonte e trecho; testes de conferência passando |
| 2. Motor + questionário mínimo | Etapas 0–3 (CLT, dependentes, saúde, educação, PGBL), simulação simplificada × completa, rascunho + Postgres | Casos de ouro de CLT batendo com o simulador da Receita |
| 3. Estratégias | PGBL ótimo, dependentes do casal, saúde CPF × CNPJ, cenários | Gráfico de aporte × economia; caso da conversa reproduzido |
| 4. Renda extra | MEI (com lista de ocupações), carnê-leão, aluguel, integração com "IR da bolsa" e Carteira | Casos de ouro de MEI e autônomo |
| 5. Pesquisa contínua | Fontes `imposto` com `trust`, `ir_rule_mentions`, tela "Novidades", job de conferência | Uma mudança simulada no DOU vira "pendente" e depois "confirmado" com evidência |
| 6. Parecer e saída | `ir_explain`, "Para o contador" (PDF/MD), calendário e checklist | Parecer sem número sem citação; export funcionando |
| 7. Refinos | IRPFM, dividendos, exterior, obrigatoriedade completa | Casos de alta renda |

Começar pelas fases 1 e 2: sem regras conferidas, o resto não tem onde se apoiar.

## 13. Riscos e cuidados

- **Leis mudam no meio do ano** (2025–2026 tiveram várias): por isso, regra versionada por ano, status "pendente" e aviso de regras velhas.
- **Interpretação:** MEI tributável sem escrituração, plano de saúde pelo CNPJ, dependente compartilhado. O módulo mostra as opções e manda para o contador, sem decidir.
- **Falsa precisão:** sempre mostrar as suposições ("INSS estimado pelo teto", "13º não informado").
- **Dados pessoais:** sem CPF; backup avisa; nada sai da máquina, exceto as consultas de conferência de regras (que não levam dados do usuário).
- **Recomendação:** o texto nunca diz "faça" ou "compre". Mostra a conta, os riscos e as perguntas.

## 14. Decisões em aberto

1. "IR" vira um item próprio no menu do topo ou entra em "Planejar"? (Sugestão: item próprio, porque o módulo tem 9 telas.)
2. Ler o PDF do informe de rendimentos na fase 2 ou deixar para depois? (Sugestão: depois. Digitação primeiro.)
3. Perfil do casal: um perfil com as duas pessoas ou dois perfis ligados? (Sugestão: um perfil "domicílio" com N pessoas, o que facilita a otimização de dependentes.)
4. Quais canais de contadores no YouTube entram como nível 5? (A escolher pelo usuário. O plano não indica nenhum.)
