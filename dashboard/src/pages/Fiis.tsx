import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, brl, num, pct } from "../api";
import { SkTable } from "../components/Skeleton";
import { EvaluateButton } from "../components/EvaluateModal";

export default function Fiis() {
  const [tipo, setTipo] = useState("");
  const [ticker, setTicker] = useState("");
  const q = useQuery({ queryKey: ["fiis"], queryFn: () => api<any[]>("/fiis/screener"), staleTime: 3_600_000 });
  const rows = (q.data ?? []).filter((r) => (!tipo || r.tipo === tipo) && r.ticker.includes(ticker.toUpperCase()));
  return (
    <>
      <h2>Nota de FIIs</h2>
      <p className="sub">FIIs com mais de R$ 500 mil negociados por dia, comparados com os do mesmo tipo (preço, renda, liquidez e gestão). Nota acima de 0 = melhor que a mediana dos pares. Método adaptado do Jabuti; dados da CVM e da B3. Não é recomendação.</p>
      <p className="muted">FIIs pagam rendimento todo mês, em geral isento de IR para pessoa física (com condições). O dinheiro cai na conta da corretora e não é reinvestido sozinho: você decide onde aplicar. DY alto pode vir com queda da cota.</p>
      <div className="row">
        <select value={tipo} onChange={(e) => setTipo(e.target.value)}><option value="">Todos os tipos</option><option>tijolo</option><option>papel</option><option>fundo de fundos</option><option>híbrido</option></select>
        <input placeholder="Ticker" value={ticker} onChange={(e) => setTicker(e.target.value)} style={{ width: 120 }} />
        {q.data && <span className="muted">{rows.length} fundos</span>}
      </div>
      {q.isLoading && <><p className="muted"><span className="syncing"><span className="spin" aria-hidden="true" />Calculando</span> a primeira vez baixa os arquivos da CVM e da B3 e pode levar alguns minutos.</p>
        <SkTable head={["Fundo", "Tipo", "Nota", "Preço", "P/VP", "DY 12m", "Volume/dia", "Alertas"]} rows={10} label="Calculando notas dos FIIs…" /></>}
      {q.isError && <p className="err">{(q.error as Error).message}</p>}
      {rows.length > 0 && (
        <table>
          <thead><tr><th>Fundo</th><th>Tipo</th><th>Nota</th><th>Preço</th><th>P/VP</th><th>DY 12m</th><th>Volume/dia</th><th>Alertas</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.ticker}>
              <td><b>{r.ticker}</b><EvaluateButton symbol={r.ticker} /></td><td>{r.tipo}</td>
              <td className={r.nota > 0 ? "positivo" : r.nota < 0 ? "negativo" : "neutro"}>{r.nota != null ? num(r.nota) : "sem histórico"}</td>
              <td>{brl(r.preco, 2)}</td><td>{num(r.pvp)}</td><td>{r.dy_12m != null ? pct(r.dy_12m) : "—"}</td>
              <td>{num(r.volume_dia / 1e6, 1)} mi</td><td className="muted">{r.alertas.join("; ")}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}
