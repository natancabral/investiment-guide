import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, brl, num } from "../api";
import { SkChart, SkTable } from "../components/Skeleton";
import { LedgerImport } from "../components/portfolio";
import { useChartColors } from "../theme";
import { EvaluateButton } from "../components/EvaluateModal";

interface IncomeRow { id: number; date: string; symbol: string; kind: string; quantity: number | null; unit_value: number | null; value: number; broker: string | null }
const KIND: Record<string, string> = { dividendo: "Dividendo", jcp: "JCP", rendimento: "Rendimento" };

export default function Income() {
  const c = useChartColors();
  const { data, isLoading } = useQuery({ queryKey: ["ledger-income"], queryFn: () => api<IncomeRow[]>("/ledger/income") });
  const rows = useMemo(() => data ?? [], [data]);
  const months = useMemo(() => {
    const out: { month: string; dividendo: number; jcp: number; rendimento: number }[] = [];
    const start = new Date(); start.setDate(1); start.setMonth(start.getMonth() - 23);
    for (let i = 0; i < 24; i++) {
      const d = new Date(start); d.setMonth(start.getMonth() + i);
      out.push({ month: d.toISOString().slice(0, 7), dividendo: 0, jcp: 0, rendimento: 0 });
    }
    const idx = new Map(out.map((m, i) => [m.month, i]));
    for (const r of rows) {
      const i = idx.get(r.date.slice(0, 7));
      if (i != null) out[i][r.kind as "dividendo"] = (out[i][r.kind as "dividendo"] ?? 0) + r.value;
    }
    return out;
  }, [rows]);
  const yearAgo = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);
  const last12 = rows.filter((r) => r.date >= yearAgo).reduce((a, r) => a + r.value, 0);
  const bySymbol = Object.entries(rows.filter((r) => r.date >= yearAgo).reduce<Record<string, number>>((a, r) => ({ ...a, [r.symbol]: (a[r.symbol] ?? 0) + r.value }), {}))
    .sort((a, b) => b[1] - a[1]);

  if (isLoading) return <><SkChart h={220} /><SkTable head={["Data", "Papel", "Tipo", "Valor"]} rows={5} /></>;
  return (
    <>
      <p className="sub">O que de fato caiu na conta, pelo extrato de Movimentação da B3 (valores líquidos: o JCP já vem com o IR retido).
        A agenda dos próximos pagamentos e a data com entram na próxima fase.</p>
      {rows.length === 0 ? (
        <div className="card"><LedgerImport compact /><p className="small muted">Nenhum provento ainda. Importe o extrato de <b>Movimentação</b> da
          Área do Investidor B3: dividendos, JCP e rendimentos de FII vêm dele.</p></div>
      ) : (<>
        <div className="grid">
          <div className="card"><div className="k">Últimos 12 meses</div><div className="v">{brl(last12, 2)}</div><div className="d">{brl(last12 / 12, 2)} por mês</div></div>
          <div className="card"><div className="k">Desde o início do extrato</div><div className="v">{brl(rows.reduce((a, r) => a + r.value, 0), 2)}</div><div className="d">{rows.length} pagamentos</div></div>
          {bySymbol[0] && <div className="card"><div className="k">Quem mais pagou (12 meses)</div><div className="v mono">{bySymbol[0][0]}</div><div className="d">{brl(bySymbol[0][1], 2)}</div></div>}
        </div>
        <div className="chartbox" style={{ height: 240 }}>
          <ResponsiveContainer>
            <BarChart data={months}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="month" tickFormatter={(m: string) => `${m.slice(5)}/${m.slice(2, 4)}`} minTickGap={16} />
              <YAxis width={56} tickFormatter={(v: number) => num(v, 0)} />
              <Tooltip formatter={(v, n) => [brl(Number(v), 2), KIND[String(n)] ?? n]} />
              <Bar dataKey="rendimento" stackId="a" fill={c.second} />
              <Bar dataKey="dividendo" stackId="a" fill={c.main} />
              <Bar dataKey="jcp" stackId="a" fill={c.ref} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <table>
          <thead><tr><th>Data</th><th>Papel</th><th>Tipo</th><th>Quantidade</th><th>Por cota</th><th>Valor</th><th>Corretora</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}><td className="nowrap">{r.date.split("-").reverse().join("/")}</td><td><span className="mono">{r.symbol}</span><EvaluateButton symbol={r.symbol} /></td>
              <td>{KIND[r.kind] ?? r.kind}</td><td>{r.quantity != null ? num(r.quantity, 0) : "—"}</td>
              <td>{r.unit_value ? brl(r.unit_value, 4) : "—"}</td><td>{brl(r.value, 2)}</td><td className="small">{r.broker ?? "—"}</td></tr>
          ))}</tbody>
        </table>
      </>)}
    </>
  );
}
