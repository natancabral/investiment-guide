import { useMutation } from "@tanstack/react-query";
import { brl, num } from "../api";
import { Busy } from "../components/Download";
import { EvaluateButton } from "../components/EvaluateModal";

export default function IrBolsa() {
  const calc = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData(); fd.append("file", file);
      const r = await fetch("/api/ir/calculate", { method: "POST", body: fd });
      if (!r.ok) throw new Error(await r.text());
      return r.json();
    },
  });
  const d = calc.data;
  return (
    <>
      <h2>IR da bolsa</h2>
      <p className="sub">Importe o Excel de Negociação da Área do Investidor B3, com o histórico completo, ou um CSV com date,symbol,side,qty,price (data AAAA-MM-DD, side C ou V). O arquivo não é guardado.</p>
      <div className="row"><input type="file" accept=".xlsx,.xls,.csv" disabled={calc.isPending} onChange={(e) => e.target.files?.[0] && calc.mutate(e.target.files[0])} />
        {calc.isPending && <span className="syncing" role="status"><Busy>Calculando…</Busy></span>}{calc.isError && <span className="err">{(calc.error as Error).message}</span>}</div>
      {d && (<>
        {d.avisos.map((a: string) => <p className="err" key={a}>{a}</p>)}
        <table><thead><tr><th>Mês</th><th>Vendas de ações</th><th>Ganho isento</th><th>Comum</th><th>Day trade</th><th>FII</th><th>Imposto</th><th>DARF</th></tr></thead>
          <tbody>{d.meses.map((m: any) => <tr key={m.mes}><td>{m.mes}</td><td>{brl(m.vendas_acoes, 2)}</td><td>{brl(m.ganho_isento, 2)}</td><td>{brl(m.resultado_comum, 2)}</td><td>{brl(m.resultado_daytrade, 2)}</td><td>{brl(m.resultado_fii, 2)}</td><td>{brl(m.imposto, 2)}</td><td><b>{brl(m.darf, 2)}</b></td></tr>)}</tbody></table>
        <p className="muted">Prejuízo a compensar: comum {brl(d.prejuizo_acumulado.comum, 2)}, day trade {brl(d.prejuizo_acumulado.daytrade, 2)}, FII {brl(d.prejuizo_acumulado.fii, 2)}.</p>
        {d.posicao.length > 0 && (<><h3>Posição e preço médio</h3><table><thead><tr><th>Ativo</th><th>Quantidade</th><th>Preço médio</th></tr></thead><tbody>{d.posicao.map((p: any) => <tr key={p.symbol}><td>{p.symbol}<EvaluateButton symbol={p.symbol} /></td><td>{num(p.quantidade, 0)}</td><td>{brl(p.preco_medio, 2)}</td></tr>)}</tbody></table></>)}
        <p className="muted">Estimativa para conferência. Não cobre opções, futuros, venda a descoberto, desdobramentos nem bonificações. Confirme com um contador.</p>
      </>)}
    </>
  );
}
