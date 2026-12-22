// Quais investimentos pagam rendimento em dinheiro (que você recebe e decide onde reinvestir)
// e quais reinvestem sozinhos. Regras para pessoa física, conferidas em 21/12/2026.
// Ao mudar a tributação, revise também components/TaxInfo.tsx e pages/Taxes.tsx.

export interface Income {
  /** true: o dinheiro cai na conta da corretora; false: rende dentro do próprio ativo. */
  pays: boolean;
  /** Como e quando paga (ou "não paga"). */
  frequency: string;
  /** Imposto sobre o que é pago. */
  tax: string;
}

export interface IncomeRow extends Income { what: string; example: string }

/** Tabela de referência para o manual. A ordem vai de quem mais paga a quem reinveste sozinho. */
export const INCOME_TABLE: IncomeRow[] = [
  { what: "Fundos imobiliários (FIIs)", example: "imóveis (tijolo) ou papéis imobiliários", pays: true, frequency: "Mensal",
    tax: "Isento, se o fundo e o cotista cumprirem as condições da lei (como fundo com 100 cotistas ou mais). FIIs de papel recebem menos a partir de 2027: o fundo paga 5% sobre LCI, LCA, CRI e CRA novos." },
  { what: "Fiagro", example: "fundos do agronegócio", pays: true, frequency: "Mensal",
    tax: "Isento, com condições parecidas com as dos FIIs." },
  { what: "FI-Infra", example: "fundos de debêntures de infraestrutura", pays: true, frequency: "Mensal",
    tax: "Isento." },
  { what: "Ações: dividendos", example: "empresas maduras costumam distribuir mais", pays: true, frequency: "Depende da empresa: mensal, trimestral, semestral ou anual",
    tax: "Isentos, salvo o que passar de R$ 50 mil por mês de uma mesma empresa (10% retidos)." },
  { what: "Ações: JCP (juros sobre capital próprio)", example: "bancos e grandes empresas", pays: true, frequency: "Depende da empresa",
    tax: "15% retidos na fonte." },
  { what: "Tesouro IPCA+ e Prefixado com Juros Semestrais", example: "Tesouro IPCA+ com Juros Semestrais 2035", pays: true, frequency: "Semestral",
    tax: "Tabela regressiva (22,5% a 15%), descontada a cada pagamento." },
  { what: "Tesouro RendA+ e Educa+", example: "renda para aposentadoria ou faculdade", pays: true, frequency: "Mensal, só depois da fase de acumulação",
    tax: "Tabela regressiva." },
  { what: "Debêntures incentivadas, CRI e CRA com cupom", example: "títulos de infraestrutura e do setor imobiliário e agro", pays: true, frequency: "Mensal ou semestral",
    tax: "Debêntures incentivadas: isentas. CRI e CRA: isentos se emitidos até 31/12/2026; os emitidos a partir de 2027 pagam 5%." },
  { what: "Debêntures comuns com cupom", example: "títulos de empresas", pays: true, frequency: "Mensal ou semestral",
    tax: "Tabela regressiva." },
  { what: "BDRs e ações no exterior", example: "AAPL34, VT", pays: true, frequency: "Depende do ativo",
    tax: "Tributados; no exterior, os EUA retêm 30% e há 15% ao ano na declaração." },
  { what: "Tesouro Selic, IPCA+ e Prefixado sem juros semestrais, CDB, LCI, LCA", example: "Tesouro Selic, Tesouro IPCA+ 2035", pays: false, frequency: "Não paga: rende dentro do título até o resgate",
    tax: "IR só no resgate, pela tabela regressiva (LCI e LCA novas: 5%)." },
  { what: "ETFs brasileiros", example: "BOVA11, IVVB11, WRLD11", pays: false, frequency: "Em geral não paga: reinveste os dividendos dentro do fundo",
    tax: "15% sobre o lucro, só na venda." },
  { what: "Cripto", example: "BTC, ETH", pays: false, frequency: "Não paga",
    tax: "IR sobre o ganho na venda." },
];

const STOCK_ETFS = /^(BOVA11|IVVB11|WRLD11)/;

/** Rendimento de um item da lista de compras do Plano de Ação. */
export function incomeFor(asset_class: string, name: string): Income {
  const accumulates = (frequency: string, tax: string): Income => ({ pays: false, frequency, tax });
  switch (asset_class) {
    case "reserva":
    case "selic":
      return accumulates("Não paga: o rendimento fica no título", "IR só no resgate");
    case "ipca":
    case "pre":
      return /Semestrais/.test(name)
        ? { pays: true, frequency: "Juros a cada 6 meses", tax: "IR descontado a cada pagamento" }
        : accumulates("Não paga: o rendimento fica no título até o vencimento", "IR só no resgate");
    case "fiis":
      return /^XFIX11/.test(name)
        ? accumulates("Não paga: o ETF reinveste os rendimentos dos FIIs", "IR de 20% só na venda")
        : { pays: true, frequency: "Todo mês", tax: "Isento, com condições" };
    case "pgbl":
      return accumulates("Não paga: o rendimento fica no plano", "IR sobre o valor todo no resgate");
    case "acoes":
      return STOCK_ETFS.test(name)
        ? accumulates("Não paga: o ETF reinveste os dividendos", "IR só na venda")
        : { pays: true, frequency: "Dividendos e JCP quando a empresa distribui", tax: "Dividendos isentos (até R$ 50 mil/mês); JCP 15%" };
    case "exterior":
      if (name.startsWith("VT")) return { pays: true, frequency: "Dividendos a cada 3 meses, em dólar", tax: "EUA retêm 30%; mais 15% ao ano na declaração" };
      if (name.startsWith("BND")) return { pays: true, frequency: "Juros todo mês, em dólar", tax: "EUA podem reter até 30%; mais 15% ao ano na declaração" };
      return accumulates("Não paga: o ETF reinveste os dividendos", "IR só na venda");
    default:
      return accumulates("Não paga", "IR só na venda");
  }
}
