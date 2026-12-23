# Plano: novo visual do dashboard (inspirado no ai-for-alexa)

## O que queremos

Trazer a **organização e a tipografia** do ai-for-alexa, mantendo do investiment-guide:

- o **roxo** como cor da marca (o ai-for-alexa usa vermelho `#c81e3a`; aqui o roxo fica);
- o **modo atual** de tema (botão claro/escuro salvo no `localStorage`, `theme.ts` sem mudança);
- **fonte menor**: o ai-for-alexa foi feito para poucas informações por tela; o dashboard mostra tabelas e números, então ele fica um degrau abaixo.

## O que caracteriza o visual do ai-for-alexa

| Aspecto | ai-for-alexa | investiment-guide hoje |
|---|---|---|
| Fonte | Inter (servida localmente) + JetBrains Mono | Avenir Next / Segoe UI (muda de sistema para sistema) |
| Fundo e superfícies | cinzas neutros (`#fafafa` / `#fff`; escuro `#0e0e0e` / `#171717`) | cinza-azulado e roxo escuro (`#110f1a`) |
| Cor da marca | usada pouco: ícone, links no hover | roxo em botões, menu ativo, bordas de `h3`, barras |
| Ação principal | botão preto (`ink`), formato pílula | botão roxo, cantos 9px |
| Sombras | nenhuma, só bordas de 1px | sombra em todo cartão e tabela |
| Títulos | página 22–26px semibold, `tracking -0.025em`; seção 16px semibold | `h2` 18px; `h3` com barra roxa à esquerda |
| Rótulos | `.label`: 12px, maiúsculas, `tracking .08em`, cor apagada | rótulos em negrito, cor apagada |
| Seções | linhas finas entre seções, título + dica à esquerda e conteúdo à direita | cartões soltos com sombra |
| Abas | texto com sublinhado de 2px | pílulas |
| Hierarquia de texto | 4 tons: `ink`, `ink-2`, `muted`, `faint` | 2 tons: `ink`, `mute` |

## Escala tipográfica proposta (menor que a do ai-for-alexa)

| Uso | ai-for-alexa | Proposta |
|---|---|---|
| Corpo / tabela | 14–15px | **13px** (linha 1.5) |
| Título da página | 22–26px / 600 | **20px** / 600, `tracking -0.02em` |
| Título de seção (`h3`) | 16px / 600 | **14px** / 600, sem a barra roxa |
| Rótulo (`.label`, `th`) | 12px maiúsculas | **11px** maiúsculas, `tracking .06em` |
| Valor de cartão (`.card .v`) | — | **18px** / 600, `tabular-nums` |
| Texto auxiliar (`.sub`, `.d`) | 14px muted | **12px** muted |
| Números | — | Inter com `tabular-nums`; JetBrains Mono só para códigos/tickers no Trace |

## Paleta proposta

Mesma estrutura de tokens do ai-for-alexa, mas com o roxo como marca. A troca é feita só nas variáveis do `:root`, então as telas não precisam mudar.

```css
:root {
  --bg:#fafafa; --card:#fff; --soft:#f2f2f2; --line:#ebebeb; --line-input:#e3e3e3;
  --ink:#0a0a0a; --ink-2:#4a4a4a; --mute:#6b6b6b; --faint:#8a8a8a;
  --accent:#6d3bd1; --accent-ink:#5b2bbd; --accent-soft:#f1ecfc;
  --good:#16a34a; --bad:#b91c35; --warn:#d97706; --shadow:none;
}
:root[data-theme="dark"] {
  --bg:#0e0e0e; --card:#171717; --soft:#242424; --line:#2a2a2a; --line-input:#333;
  --ink:#f5f5f5; --ink-2:#c9c9c9; --mute:#9b9b9b; --faint:#7d7d7d;
  --accent:#8b5cf6; --accent-ink:#b99cff; --accent-soft:#241d36;
  --good:#4ade80; --bad:#f2677d; --warn:#f5c542;
}
```

Decisão sobre o botão principal: no ai-for-alexa ele é preto. **Proposta: manter roxo** no botão principal (é a cor que você gosta) e usar o roxo só aí, no item ativo do menu e em links. Barras de `h3`, bordas de `.hint` e outros enfeites saem.

## Etapas

1. **Fontes**: copiar `inter-latin.woff2` e `jetbrains-mono-latin.woff2` (licença OFL) para `dashboard/src/fonts/` e declarar `@font-face` no `styles.css`. Funciona offline no app desktop.
2. **Tokens**: trocar as variáveis do `:root` e do `[data-theme="dark"]` pela paleta acima e adicionar `--ink-2`, `--faint` e `--line-input`. Tirar as sombras (`--shadow:none`, `.drop` só com borda).
3. **Tipografia base**: `body` 13px Inter; aplicar a nova escala em `h2`, `h3`, `.sub`, `.card .k/.v/.d`, `th`; criar a classe `.label`.
4. **Componentes globais** (só em `styles.css`):
   - botões: pílula (`border-radius:99px`), altura ~32px, `.sec` com borda `line-input` e borda `ink` no hover;
   - campos: cantos de 10px, borda `line-input`, foco com borda `ink`; `:focus-visible` com contorno `ink` em vez do ciano;
   - tabelas: sem sombra, `th` em `.label` sobre fundo transparente, linha de hover em `soft`;
   - cartões: cantos de 14px, só borda;
   - `.pills` e abas: estilo sublinhado do ai-for-alexa onde for troca de aba, pílulas só para filtros.
5. **Topo e navegação**: barra mais limpa, logo com ícone quadrado roxo (como o `AppIcon`), item ativo em `accent-soft`/`accent-ink`. A estrutura de menus (`menu.ts`) fica como está.
6. **Seções com linha fina**: criar `.sections` e um componente `Section` (título + dica à esquerda, conteúdo à direita) e aplicar primeiro em **Config** e **settings.tsx**, onde o ganho é maior. Telas de dados (Visão geral, Carteira) continuam em cartões, agora sem sombra.
7. **Cores fixas no código**: passar para variáveis CSS os hex de `PriceChart.tsx` (9), `Avatar.tsx` (8), `ActionPlan.tsx` (7), `Projection.tsx` (5), `Portfolio.tsx`, `MacroChart.tsx` e `.badge` no CSS, para o gráfico acompanhar o tema (como o `AreaChart` já faz). Revisar os `style={{}}` inline que mais aparecem (`Institutions.tsx`, `ActionPlan.tsx`).
8. **Exportação**: checar se `exportPage.ts` (PDF) continua legível com a fonte nova.
9. **Verificação**: abrir cada página nos dois temas, conferir contraste (AA) dos tons `mute`/`faint` em 12–13px e rodar `pnpm test`.

## Fora do escopo

- Trocar o CSS puro por Tailwind (o ai-for-alexa usa Tailwind 4, mas os tokens podem ser copiados sem migrar).
- Mudar a estrutura de navegação ou o conteúdo das páginas.
