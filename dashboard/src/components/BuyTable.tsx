import { brl, num, pct } from "../api";
import { incomeFor } from "../income";
import { FIXED_INCOME_CLASSES } from "./FixedIncomeOptions";
import { EvaluateButton } from "./EvaluateModal";

export interface Item { asset_class: string; name: string; amount: number; price: number | null; quantity: number | null; risk: string; note: string }

// Cenários ilustrativos, ao ano. Não são previsão.
const HIGH = 0.1;
const DEFLATION = -0.01;

/** Ganho anual acima da inflação, já com custódia de 0,2% e IR de 15% (mais de 2 anos). Aproximação ano a ano. */
const netReal = (nominal: number, inflation: number) => (1 + (nominal - 0.002) * 0.85) / (1 + inflation) - 1;
// a taxa vem do texto montado em analyzer/planner/action_plan.py (shopping_list)
const bondRate = (i: Item | undefined) => {
  const m = i?.note.match(/([\d]+,\d+)% a\.a\./);
  return m ? Number(m[1].replace(",", ".")) / 100 : null;
};
const isEtf = (i: Item) => /^(BOVA11|IVVB11|WRLD11)/.test(i.name);
const isFiiEtf = (i: Item) => /^XFIX11/.test(i.name);

type Tone = "positivo" | "running" | "negativo";
interface Analysis { tax: string; up: string; down: string; tone: Tone; verdict: string; why: string }

function analyze(i: Item, items: Item[]): Analysis {
  const ipca = bondRate(items.find((x) => x.asset_class === "ipca"));
  const rate = bondRate(i);
  if (i.asset_class === "ipca" && rate !== null) {
    const real = (inf: number) => `${pct(netReal((1 + rate) * (1 + inf) - 1, inf))} ao ano acima da inflação`;
    return { tax: "22,5% a 15%, inclusive sobre a parte da inflação", up: `Protege: ${real(HIGH)}`, down: `Rende menos em reais: ${real(DEFLATION)}`,
      tone: "positivo", verdict: "Bom no longo prazo", why: "Só se puder levar até o vencimento; vendendo antes, pode perder." };
  }
  if (i.asset_class === "pre" && rate !== null) {
    const even = ipca === null ? null : (1 + rate) / (1 + ipca) - 1;
    return { tax: "22,5% a 15% sobre o rendimento", up: `Prejudica: ${pct(netReal(rate, HIGH))} ao ano acima da inflação`,
      down: `Favorece: ${pct(netReal(rate, DEFLATION))} ao ano acima da inflação`, tone: "running", verdict: "Depende da inflação",
      why: even === null ? "Ganha com inflação baixa e juros em queda." : `Rende mais que o IPCA+ só se a inflação média ficar abaixo de ${pct(even)} ao ano (comparação aproximada: os vencimentos são diferentes).` };
  }
  switch (i.asset_class) {
    case "reserva":
    case "selic":
      return { tax: "22,5% a 15% sobre o rendimento", up: "Tende a acompanhar: o Banco Central costuma subir a Selic", down: "Rende menos: a Selic tende a cair",
        tone: "positivo", verdict: "Bom para reserva", why: "Pode resgatar a qualquer momento, com pouca oscilação." };
    case "fiis":
      if (isFiiEtf(i)) return { tax: "20% sobre o lucro na venda; sem a isenção de rendimentos do FII comprado direto", up: "Varia: juros altos derrubam as cotas; aluguéis e papéis atrelados à inflação ajudam",
        down: "Rendimentos podem cair; juros menores ajudam as cotas", tone: "positivo", verdict: "Bom no longo prazo", why: "Vários FIIs de uma vez: um problema num fundo pesa pouco." };
      return { tax: "20% no lucro da venda; rendimento isento, com condições", up: "Varia: juros altos derrubam a cota; aluguéis e papéis atrelados à inflação ajudam",
        down: "Rendimento pode cair; juros menores ajudam a cota", tone: "running", verdict: "Com cautela", why: "Um único fundo concentra o risco. Confira o relatório dele." };
    case "pgbl":
      return { tax: "10% a 35% sobre o valor todo no resgate (tabela regressiva)", up: "Tende a acompanhar, se for de renda fixa pós-fixada", down: "Rende menos em reais",
        tone: "positivo", verdict: "Bom para quem declara completo", why: "Abate do IR hoje; só compensa ficando muitos anos." };
    case "cripto":
      return { tax: "Isento até R$ 35 mil vendidos no mês (no Brasil)", up: "Sem relação confiável", down: "Sem relação confiável",
        tone: "negativo", verdict: "Especulativo", why: "Só o que aceita perder." };
    case "exterior":
      return { tax: isEtf(i) ? "15% sobre o lucro, sem isenção" : "15% ao ano sobre ganhos", up: "O dólar pode amortecer, sem garantia",
        down: "Depende do dólar e da economia de fora", tone: "running", verdict: "Diversifica", why: "Reduz a dependência do Brasil; o câmbio oscila." };
    default:
      return { tax: isEtf(i) ? "15% sobre o lucro, sem isenção" : "15% sobre o lucro; isento se vender até R$ 20 mil no mês",
        up: "Varia: juros altos costumam pesar; quem repassa preços sofre menos", down: "Costuma ser ruim: vendas e lucros encolhem",
        tone: "running", verdict: isEtf(i) ? "Bom no longo prazo" : "Arriscado", why: isEtf(i) ? "Várias empresas de uma vez, com quedas fortes no caminho." : "Uma só empresa. O sinal de preço não garante alta." };
  }
}

export default function BuyTable({ items, onPick }: { items: Item[]; onPick?: (item: Item) => void }) {
  return (
    <table><thead><tr><th>O que comprar</th><th>Valor</th><th>Rendimento</th><th>Imposto</th><th>Se a inflação subir</th><th>Se houver deflação</th><th>É bom?</th><th>Risco</th></tr></thead>
      <tbody>{items.map((i) => {
        const a = analyze(i, items);
        const inc = incomeFor(i.asset_class, i.name);
        return (
          <tr key={i.asset_class + i.name}>
            <td>{onPick && FIXED_INCOME_CLASSES.has(i.asset_class)
              ? <button type="button" className="linklike" onClick={() => onPick(i)} title="Ver CDB, LCI, LCA e Tesouro para esse valor"><b>{i.name}</b> <span className="small">ver opções de compra →</span></button>
              : <><b>{i.name}</b><EvaluateButton symbol={i.name} /></>}{i.note && <div className="muted">{i.note}</div>}</td>
            <td style={{ whiteSpace: "nowrap" }}><b>{brl(i.amount)}</b>
              <div className="muted">{i.quantity === null ? "pelo valor" : i.quantity === 0 ? "não compra 1 cota: acumule" : `${num(i.quantity, Number.isInteger(i.quantity) ? 0 : 6)}${i.price ? ` × ${brl(i.price, 2)}` : ""}`}</div></td>
            <td><span className={`pill ${inc.pays ? "positivo" : "neutro"}`}>{inc.pays ? "paga" : "reinveste sozinho"}</span>
              <div className="muted">{inc.frequency}. {inc.tax}.</div></td>
            <td>{a.tax}</td>
            <td>{a.up}</td>
            <td>{a.down}</td>
            <td><span className={`pill ${a.tone}`}>{a.verdict}</span><div className="muted">{a.why}</div></td>
            <td><span className={`pill ${i.risk === "baixo" ? "positivo" : i.risk === "médio" ? "running" : "negativo"}`}>{i.risk}</span></td>
          </tr>
        );
      })}</tbody></table>
  );
}
