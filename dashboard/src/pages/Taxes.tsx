import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, pct } from "../api";
import { Sk, SkTable } from "../components/Skeleton";

export default function Taxes() {
  const [days, setDays] = useState(730);
  const { data, isPlaceholderData } = useQuery({ queryKey: ["tax", days], queryFn: () => api<any>(`/tax/compare?days=${days}`), placeholderData: keepPreviousData });
  const head = ["Aplicação", "Bruto a.a.", "Líquido a.a.", "Líquido em % do CDI"];
  return (
    <>
      <h2>Impostos 2027</h2>
      <p className="sub">Rendimento anual líquido de IR e IOF, por prazo. Taxas de referência (percentual do CDI) são exemplos, não ofertas.</p>
      <div className="row"><label className="f">Prazo (dias corridos)<input type="number" min={1} value={days} onChange={(e) => setDays(+e.target.value || 1)} /></label>
        {[180, 365, 730, 1460].map((d) => <button key={d} className="sec" onClick={() => setDays(d)}>{d} dias</button>)}</div>
      {!data && <><Sk w={320} h={11} style={{ margin: "0 0 12px" }} /><SkTable head={head} rows={8} label="Calculando impostos…" /></>}
      {data && (<div className={isPlaceholderData ? "refreshing" : undefined}>
        <p className="muted">CDI de referência: {pct(data.cdi, 2)} a.a. · PL 6.155/2026: {data.status_pl_6155}</p>
        <table><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{data.rows.map((r: any) => <tr key={r.label}><td>{r.label}</td><td>{pct(r.gross, 2)}</td><td><b>{pct(r.net, 2)}</b></td><td>{pct(r.net_pct_cdi, 1)}</td></tr>)}</tbody></table>
        <p className="muted">LCI, LCA, CRI, CRA e LIG emitidas e integralizadas até 31/12/2026 seguem isentas até o vencimento, inclusive se vendidas depois. As emitidas a partir de 01/01/2027 pagam 5% na fonte, em qualquer prazo. Letra hipotecária, CDCA, CDA/WA, debêntures incentivadas e poupança seguem isentas. CDB e Tesouro não mudam. Sem garantia do FGC além do teto por CPF e instituição.</p>
        <p className="muted">Renovação automática: a lei não trata do assunto. Se o banco reaplicar em um título novo em 2027, ele entra na regra de 5%; confira a data de emissão no extrato. Como os 5% não caem com o prazo, a vantagem da LCI/LCA nova sobre o CDB diminui mais nos prazos curtos.</p>
      </div>)}
    </>
  );
}
