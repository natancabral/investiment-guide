import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, num, pct } from "../api";

interface Strip {
  selic: number | null;
  markets: { symbol: string; close: number; change: number }[];
  assets: { symbol: string; close: number; change: number }[];
}

const NAMES: Record<string, string> = { IBOV: "Ibovespa", USDBRL: "Dólar" };

function Change({ v }: { v: number }) {
  const cls = v > 0.00005 ? "positivo" : v < -0.00005 ? "negativo" : "neutro";
  return <i className={cls}>{v > 0 ? "▲" : v < 0 ? "▼" : "•"} {pct(Math.abs(v), 2)}</i>;
}

/** Faixa do topo: juros, dólar, Ibovespa e os papéis da carteira com a variação do último pregão. */
export default function TickerStrip() {
  const { data } = useQuery({ queryKey: ["ticker-strip"], queryFn: () => api<Strip>("/ticker-strip"), refetchInterval: 300_000 });
  if (!data) return <div className="strip" aria-hidden="true" />;
  return (
    <div className="strip" aria-label="Cotações (fechamento do último pregão)">
      <div className="strip-macro">
        {data.selic != null && <span><b>Selic</b> {num(data.selic, 2)}%</span>}
        {data.markets.map((m) => (
          <span key={m.symbol}><b>{NAMES[m.symbol] ?? m.symbol}</b> {m.symbol === "USDBRL" ? `R$ ${num(m.close, 2)}` : num(m.close, 0)} <Change v={m.change} /></span>
        ))}
      </div>
      {data.assets.length > 0 && (
        <div className="strip-assets">
          {data.assets.map((a) => (
            <Link key={a.symbol} to="/carteira"><b>{a.symbol}</b> {num(a.close, 2)} <Change v={a.change} /></Link>
          ))}
        </div>
      )}
    </div>
  );
}
