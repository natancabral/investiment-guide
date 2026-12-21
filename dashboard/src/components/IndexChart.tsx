import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, num, pct } from "../api";
import AreaChart from "./AreaChart";
import { SkChart } from "./Skeleton";

const PERIODS = ["5 dias", "1 mês", "No ano", "1 ano", "5 anos"] as const;
const DAYS: Record<string, number> = { "1 mês": 31, "1 ano": 365, "5 anos": 1830 };

export default function IndexChart({ symbol }: { symbol: string }) {
  const [period, setPeriod] = useState<(typeof PERIODS)[number]>("1 ano");
  const q = useQuery({ queryKey: ["quotes", symbol, 1830], queryFn: () => api<{ time: string; close: number | null }[]>(`/quotes/${symbol}?days=1830`) });
  const all = useMemo(() => (q.data ?? []).flatMap((d) => (d.close ? [{ time: d.time, value: d.close }] : [])), [q.data]);
  const last = all.at(-1);
  const data = useMemo(() => {
    if (!last) return [];
    if (period === "5 dias") return all.slice(-6);
    const from = period === "No ano" ? `${last.time.slice(0, 4)}-01-01`
      : new Date(Date.parse(last.time) - DAYS[period] * 86_400_000).toISOString().slice(0, 10);
    return all.filter((d) => d.time >= from);
  }, [all, last, period]);

  if (q.isLoading) return <SkChart h={240} />;
  if (!last || data.length < 2) return <p className="muted">Sem histórico de {symbol} ainda.</p>;

  const change = last.value / data[0].value - 1;
  const yearAgo = new Date(Date.parse(last.time) - 365 * 86_400_000).toISOString().slice(0, 10);
  const year = all.filter((d) => d.time >= yearAgo).map((d) => d.value);
  return (
    <div className="chartbox">
      <div className="chart-head">
        <div><span className="v">{num(last.value)}</span><em className={`badge ${change < 0 ? "down" : ""}`}>{change >= 0 ? "+" : ""}{pct(change, 2)} no período</em></div>
        <div className="pills">{PERIODS.map((p) => <button key={p} type="button" className={p === period ? "on" : ""} onClick={() => setPeriod(p)}>{p}</button>)}</div>
      </div>
      <AreaChart data={data} />
      <div className="stats">
        <div><span>Mínima em 52 semanas</span><b>{num(Math.min(...year))}</b></div>
        <div><span>Máxima em 52 semanas</span><b>{num(Math.max(...year))}</b></div>
        <div><span>Fechamento de</span><b>{new Date(`${last.time}T12:00`).toLocaleDateString("pt-BR")}</b></div>
      </div>
    </div>
  );
}
