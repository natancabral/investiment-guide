import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, brl, num, type Signal } from "../api";
import ChartAnalysis from "../components/ChartAnalysis";
import PriceChart from "../components/PriceChart";
import Zone from "../components/Zone";
import { Sk, SkChart, SkText } from "../components/Skeleton";

const MULT: Record<string, number> = { barato: 1.5, neutro: 1, caro: 0.5 };
const RANGES: [string, number | undefined][] = [["3M", 90], ["6M", 180], ["1A", 365], ["2A", 730], ["5A", 1826], ["Máx", undefined]];

export default function Crypto() {
  const sig = useQuery({ queryKey: ["signals"], queryFn: () => api<Signal[]>("/signals") });
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [base, setBase] = useState(300);
  const [range, setRange] = useState("1A");
  const quotes = useQuery({ queryKey: ["quotes", symbol], queryFn: () => api<any[]>(`/quotes/${symbol}?days=3000`) });
  const rows = (sig.data ?? []).filter((s) => s.asset_class === "cripto");
  const cur = rows.find((s) => s.symbol === symbol);
  return (
    <>
      <h2>Cripto</h2>
      <p className="sub">Réguas de preço do BTC e do ETH (média de 200 semanas, Mayer Multiple, RSI semanal, Fear & Greed). Não é previsão: a calculadora só mostra a regra de DCA da plataforma.</p>
      <div className="row toolbar">
        <div className="pills" role="group" aria-label="Moeda">{["BTCUSDT", "ETHUSDT"].map((s) => <button key={s} className={s === symbol ? "on" : ""} aria-pressed={s === symbol} onClick={() => setSymbol(s)}>{s}</button>)}</div>
        <div className="pills" role="group" aria-label="Período">{RANGES.map(([label]) => <button key={label} className={label === range ? "on" : ""} aria-pressed={label === range} onClick={() => setRange(label)}>{label}</button>)}</div>
      </div>
      <div className="chartbox"><span className="muted small">Velas diárias e média de 200 dias</span>{quotes.isLoading ? <SkChart h={260} bare /> : quotes.data && <PriceChart data={quotes.data} height={260} days={RANGES.find(([l]) => l === range)?.[1]} />}</div>
      <ChartAnalysis key={symbol} symbol={symbol} />
      {sig.isLoading ? <div className="card"><SkText lines={2} label="Carregando sinal…" /><Sk w={220} h={34} style={{ marginTop: 12 }} /></div> : cur ? (
        <div className="card">
          <p><Zone zone={cur.zone} score={cur.score} /> {cur.explanation}</p>
          <div className="row"><label className="f">Aporte padrão mensal (R$)<input type="number" min={0} value={base} onChange={(e) => setBase(+e.target.value)} /></label>
            <div><div className="k muted">Pela regra da plataforma neste mês</div><div className="v">{brl(base * MULT[cur.zone])} <span className="muted">({num(MULT[cur.zone], 1)}× o padrão)</span></div></div>
            <Link className="btn" to={`/cripto/recorrente?novo=1&par=${symbol.slice(0, 3)}&base=${base}`}>Automatizar este aporte</Link></div>
          {cur.backtest && <p className="muted">Backtest de {cur.backtest.meses} meses: custo médio {cur.backtest.melhora_custo_medio >= 0 ? "melhorou" : "piorou"} {num(Math.abs(cur.backtest.melhora_custo_medio) * 100, 1)}% frente ao DCA fixo. Se a regra não ajuda no histórico, o aporte fixo é a alternativa mais simples.</p>}
        </div>
      ) : <p className="muted">Sem sinal para {symbol} ainda.</p>}
    </>
  );
}
