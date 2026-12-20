import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Signal } from "../api";
import PriceChart from "../components/PriceChart";
import SignalRow from "../components/SignalRow";

export default function Markets() {
  const sig = useQuery({ queryKey: ["signals"], queryFn: () => api<Signal[]>("/signals") });
  const [symbol, setSymbol] = useState("BOVA11");
  const quotes = useQuery({ queryKey: ["quotes", symbol], queryFn: () => api<any[]>(`/quotes/${symbol}?days=900`) });
  const [search, setSearch] = useState("");
  const [zone, setZone] = useState("");
  const all = (sig.data ?? []).filter((s) => s.asset_class !== "cripto").sort((a, b) => b.score - a.score);
  const rows = all.filter((s) => s.symbol.includes(search.trim().toUpperCase()) && (!zone || s.zone === zone));
  return (
    <>
      <h2>Ações, FIIs e ETFs</h2>
      <p className="sub">Zona = posição do preço em relação ao próprio histórico (média de 200 dias, RSI, queda desde a máxima, faixa de 5 anos). Não avalia a empresa. Clique na linha para ver a explicação e o backtest.</p>
      <div className="chartbox"><b>{symbol}</b> <span className="muted">velas diárias e média de 200 dias</span>{quotes.data && <PriceChart data={quotes.data} />}</div>
      <div className="row">
        <input style={{ flex: 1, minWidth: 220 }} type="search" placeholder="Pesquisar ativo" aria-label="Pesquisar ativo" value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="pills">{[["", "Todos"], ["barato", "Baratos"], ["neutro", "Neutros"], ["caro", "Caros"]].map(([v, t]) => <button key={v} type="button" className={zone === v ? "on" : ""} onClick={() => setZone(v)}>{t}</button>)}</div>
      </div>
      <table>
        <thead><tr><th>Ativo</th><th>Preço / cota</th><th>Zona</th><th>RSI(14)</th><th>vs MM200</th><th>Queda da máx. 12m</th></tr></thead>
        <tbody>{rows.map((s) => <SignalRow key={s.symbol} s={s} onSelect={setSymbol} />)}</tbody>
      </table>
      {all.length === 0 && <p className="muted">Sem sinais ainda. Rode um ciclo no Início.</p>}
      {all.length > 0 && rows.length === 0 && <p className="muted">Nenhum ativo com esse filtro.</p>}
    </>
  );
}
