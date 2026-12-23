import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, brl, pct } from "../api";
import { SkCards, SkChart, SkTable } from "../components/Skeleton";
import { useChartColors } from "../theme";
import { Busy } from "../components/Download";

export default function Portfolio() {
  const c = useChartColors();
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["portfolio"], queryFn: () => api<any>("/portfolio") });
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData(); fd.append("file", file);
      const r = await fetch("/api/portfolio/import", { method: "POST", body: fd });
      if (!r.ok) throw new Error(await r.text());
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["portfolio"] }),
  });
  const chart = (data?.allocation ?? []).map((a: any) => ({ classe: a.asset_class, Atual: +(a.actual * 100).toFixed(1), Alvo: +(a.target * 100).toFixed(1) }));
  return (
    <>
      <h2>Carteira</h2>
      <p className="sub">Importe a posição da Área do Investidor da B3 (Extratos &gt; Posição &gt; Excel) ou um CSV com as colunas product,symbol,asset_class,value. O arquivo fica só no seu computador.</p>
      <div className="row"><input type="file" accept=".xlsx,.xls,.csv" disabled={upload.isPending} onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
        {upload.isPending && <span className="syncing" role="status"><Busy>Importando…</Busy></span>}{upload.isError && <span className="err">{(upload.error as Error).message}</span>}</div>
      {isLoading ? <><SkCards n={1} label="Carregando carteira…" /><SkChart h={300} /><SkTable head={["Classe", "Valor", "Atual", "Alvo", "Desvio"]} rows={4} /></> : data?.positions.length > 0 ? (<>
        <div className="card" style={{ marginBottom: 16 }}><div className="k">Patrimônio importado</div><div className="v">{brl(data.total)}</div></div>
        <div className="chartbox" style={{ height: 300 }}><ResponsiveContainer><BarChart data={chart}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="classe" /><YAxis unit="%" /><Tooltip /><Legend /><Bar dataKey="Atual" fill={c.main} /><Bar dataKey="Alvo" fill={c.ref} /></BarChart></ResponsiveContainer></div>
        <table><thead><tr><th>Classe</th><th>Valor</th><th>Atual</th><th>Alvo</th><th>Desvio</th></tr></thead>
          <tbody>{data.allocation.map((a: any) => <tr key={a.asset_class}><td>{a.asset_class}</td><td>{brl(a.value)}</td><td>{pct(a.actual)}</td><td>{pct(a.target)}</td><td className={a.out_of_band ? "negativo" : ""}>{a.diff > 0 ? "+" : ""}{pct(a.diff)}{a.out_of_band ? " ⚠" : ""}</td></tr>)}</tbody></table>
        <p className="muted">A alvo vem de config/app.yaml (valores de exemplo, não recomendação). Alerta quando o desvio passa de 5 pontos.</p>
      </>) : <p className="muted">Nenhuma posição importada.</p>}
    </>
  );
}
