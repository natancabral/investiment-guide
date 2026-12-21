// Regras conferidas em 21/12/2026. Leis mudam: ao atualizar, revise também analyzer/planner/tax.py e action_plan.py.
const PLANALTO = "https://www.planalto.gov.br/ccivil_03/";
const BORA = "https://borainvestir.b3.com.br/";

const SOURCES = {
  l11033: ["Lei 11.033/2004", `${PLANALTO}_ato2004-2006/2004/lei/l11033.htm`],
  iof: ["Decreto 6.306/2007 (IOF)", `${PLANALTO}_ato2007-2010/2007/decreto/d6306.htm`],
  l8668: ["Lei 8.668/1993", `${PLANALTO}leis/l8668.htm`],
  l14754: ["Lei 14.754/2023", `${PLANALTO}_ato2023-2026/2023/lei/L14754.htm`],
  l15270: ["Lei 15.270/2025", `${PLANALTO}_ato2023-2026/2025/lei/l15270.htm`],
  l15588: ["Lei 15.588/2026", `${PLANALTO}_ato2023-2026/2026/lei/l15588.htm`],
  etf: ["B3 Bora Investir: ETFs e BDRs", `${BORA}tipos-de-investimentos/renda-variavel/etfs/tributacao-etf-e-bdr/`],
  cripto: ["B3 Bora Investir: criptomoedas", `${BORA}noticias/imposto-de-renda/como-declarar-criptomoedas-no-imposto-de-renda/`],
} as const;

interface Rule { classes: string[]; what: string; charge: string; how: string; sources: (keyof typeof SOURCES)[] }

const RULES: Rule[] = [
  { classes: ["reserva", "selic", "ipca", "pre"], what: "Tesouro Direto e CDB",
    charge: "IR só sobre o rendimento: 22,5% até 180 dias; 20% de 181 a 360; 17,5% de 361 a 720; 15% acima de 720 dias. No IPCA+, a parte da inflação também é tributada. Resgate antes de 30 dias paga IOF sobre o rendimento (96% no 1º dia, zero no 30º).",
    how: "Descontado na fonte.", sources: ["l11033", "iof"] },
  { classes: ["acoes"], what: "Ações",
    charge: "15% sobre o lucro na venda (20% em day trade). Isento se o total vendido em ações no mês for de até R$ 20 mil (não vale para day trade). Dividendos são isentos, salvo se passarem de R$ 50 mil por mês de uma mesma empresa (10%).",
    how: "Você calcula e paga por DARF até o fim do mês seguinte.", sources: ["l11033", "l15270"] },
  { classes: ["acoes", "exterior"], what: "ETFs na B3 (BOVA11, IVVB11, WRLD11)",
    charge: "15% sobre o lucro de ETF de ações. Não há isenção de R$ 20 mil.",
    how: "Você calcula e paga por DARF.", sources: ["etf"] },
  { classes: ["fiis"], what: "Fundos imobiliários",
    charge: "20% sobre o lucro na venda das cotas, sem isenção por valor. Os rendimentos mensais são isentos se o fundo e o cotista cumprirem as condições da lei (como fundo com 100 cotistas ou mais). A partir de 2027, o próprio fundo paga 5% sobre o que ganha com LCI, LCA, CRI, CRA e LIG emitidos desde então, o que reduz o rendimento dos FIIs de papel.",
    how: "DARF sobre o lucro da venda.", sources: ["l8668", "l11033", "l15588"] },
  { classes: ["exterior"], what: "Conta em corretora no exterior",
    charge: "15% ao ano sobre rendimentos e lucros. Remessas pagam IOF de câmbio.",
    how: "Na declaração anual do IR.", sources: ["l14754"] },
  { classes: ["cripto"], what: "Cripto",
    charge: "No Brasil: isento se as vendas no mês forem de até R$ 35 mil; acima disso há IR sobre o ganho (15% ou mais). Mantida no exterior: 15% ao ano, sem essa isenção.",
    how: "DARF (Brasil) ou declaração anual (exterior).", sources: ["cripto", "l14754"] },
];

export default function TaxInfo({ classes }: { classes: string[] }) {
  return (
    <>
      <h3>Impostos sobre os ganhos do seu plano</h3>
      <table><thead><tr><th>Onde</th><th>O que é cobrado</th><th>Como pagar</th><th>Fonte</th></tr></thead>
        <tbody>{RULES.filter((r) => r.classes.some((c) => classes.includes(c))).map((r) => (
          <tr key={r.what}><td><b>{r.what}</b></td><td>{r.charge}</td><td className="muted">{r.how}</td>
            <td>{r.sources.map((s) => <div key={s}><a href={SOURCES[s][1]} target="_blank" rel="noreferrer">{SOURCES[s][0]}</a></div>)}</td></tr>
        ))}</tbody></table>
      <p className="muted">LCI, LCA, CRI, CRA e LIG emitidos a partir de 2027 pagam 5% de IR; os emitidos e integralizados até 31/12/2026 seguem isentos (<a href={SOURCES.l15588[1]} target="_blank" rel="noreferrer">{SOURCES.l15588[0]}</a>). Regras para pessoa física, conferidas em 21/12/2026. Mudam com frequência: confirme antes de investir ou declarar.</p>
    </>
  );
}
