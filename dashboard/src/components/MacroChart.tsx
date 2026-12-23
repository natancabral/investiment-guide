import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, num } from "../api";
import { SkChart } from "./Skeleton";
import { useChartColors } from "../theme";

type Point = { date: string; value: number };
const SERIES: [code: string, name: string, color: "main" | "second"][] = [["selic_meta", "Selic meta", "main"], ["ipca_12m", "IPCA 12 meses", "second"]];
const RANGES: [string, number][] = [["1 ano", 365], ["2 anos", 730], ["5 anos", 1830]];

/** Selic e inflação no mesmo gráfico: a distância entre as linhas é o juro real aproximado. */
export default function MacroChart() {
  const c = useChartColors();
  const [days, setDays] = useState(730);
  const q = useQuery({
    queryKey: ["macro-chart"],
    queryFn: () => Promise.all(SERIES.map(([code]) => api<Point[]>(`/macro/${code}?days=1830`))),
  });
  const data = useMemo(() => {
    if (!q.data) return [];
    const from = new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);
    // Uma linha por mês: último valor de cada série naquele mês.
    const byMonth = new Map<string, Record<string, number | string>>();
    q.data.forEach((points, i) => points.filter((p) => p.date >= from).forEach((p) => {
      const m = p.date.slice(0, 7);
      byMonth.set(m, { ...(byMonth.get(m) ?? { mes: m }), [SERIES[i][0]]: p.value });
    }));
    return [...byMonth.values()].sort((a, b) => String(a.mes).localeCompare(String(b.mes)));
  }, [q.data, days]);
  if (q.isLoading) return <SkChart h={260} />;
  if (data.length < 2) return <p className="muted">Sem histórico de juros e inflação ainda.</p>;
  const last = data.at(-1)!;
  const real = typeof last.selic_meta === "number" && typeof last.ipca_12m === "number" ? (1 + last.selic_meta / 100) / (1 + last.ipca_12m / 100) - 1 : null;
  const fmtMonth = (m: string) => `${m.slice(5)}/${m.slice(2, 4)}`;
  return (
    <div className="chartbox">
      <div className="chart-head">
        <div>{real !== null && <><span className="v">{num(real * 100, 1)}%</span><span className="muted">juro real aproximado (Selic acima da inflação)</span></>}</div>
        <div className="pills">{RANGES.map(([t, d]) => <button key={t} type="button" className={d === days ? "on" : ""} onClick={() => setDays(d)}>{t}</button>)}</div>
      </div>
      <div style={{ height: 240 }}>
        <ResponsiveContainer>
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="mes" tickFormatter={fmtMonth} minTickGap={24} />
            <YAxis width={44} tickFormatter={(v) => `${v}%`} />
            <Tooltip formatter={(v) => `${num(Number(v))}%`} labelFormatter={(m) => fmtMonth(String(m))} />
            <Legend />
            {SERIES.map(([code, name, color]) => <Line key={code} dataKey={code} name={name} stroke={c[color]} strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
