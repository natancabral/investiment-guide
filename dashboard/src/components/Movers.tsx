import { useQueries, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, CLASS_NAMES, num, pct, type Signal } from "../api";
import Avatar from "./Avatar";
import { SkMovers } from "./Skeleton";

interface Mover { symbol: string; kind: string; close: number; change: number }

// Quantos pregões voltar para cada período (o último fechamento contra o de N pregões antes).
const PERIODS: [string, number][] = [["Dia", 1], ["Semana", 5], ["Mês", 21], ["3 meses", 63]];
const KINDS: [string, string][] = [["todos", "Todos"], ["acao", "Ações"], ["fii", "FIIs"], ["etf", "ETFs"]];

export default function Movers() {
  const [period, setPeriod] = useState(1);
  const [kind, setKind] = useState("todos");
  const [limit, setLimit] = useState(5);
  const sig = useQuery({ queryKey: ["signals"], queryFn: () => api<Signal[]>("/signals") });
  const list = (sig.data ?? []).filter((s) => s.asset_class !== "cripto");
  const quotes = useQueries({
    queries: list.map((s) => ({ queryKey: ["quotes-recent", s.symbol, 100], queryFn: () => api<{ close: number | null }[]>(`/quotes/${s.symbol}?days=100`) })),
  });
  if (sig.isLoading || quotes.some((q) => q.isLoading)) return <SkMovers />;

  const all: Mover[] = list.flatMap((s, i) => {
    const closes = (quotes[i]?.data ?? []).flatMap((q) => (q.close ? [q.close] : []));
    if (closes.length < period + 1) return [];
    const close = closes.at(-1)!;
    return [{ symbol: s.symbol, kind: s.asset_class, close, change: close / closes.at(-1 - period)! - 1 }];
  });
  if (all.length === 0) return <p className="muted">Sem cotações ainda. Use “Atualizar agora”.</p>;

  const movers = all.filter((m) => kind === "todos" || m.kind === kind);
  const sorted = [...movers].sort((a, b) => b.change - a.change);
  const ups = sorted.filter((m) => m.change > 0);
  const downs = sorted.filter((m) => m.change < 0).reverse();
  const boxes: [string, string, Mover[], number][] = [
    ["↑ Maiores altas", "positivo", ups.slice(0, limit), ups.length],
    ["↓ Maiores baixas", "negativo", downs.slice(0, limit), downs.length],
  ];
  const avg = movers.length ? movers.reduce((t, m) => t + m.change, 0) / movers.length : 0;
  const label = PERIODS.find(([, n]) => n === period)![0].toLowerCase();
  return (
    <>
      <div className="row toolbar">
        <div className="pills" role="group" aria-label="Período">{PERIODS.map(([t, n]) => <button key={t} type="button" className={n === period ? "on" : ""} aria-pressed={n === period} onClick={() => setPeriod(n)}>{t}</button>)}</div>
        <div className="pills" role="group" aria-label="Tipo">{KINDS.map(([k, t]) => <button key={k} type="button" className={k === kind ? "on" : ""} aria-pressed={k === kind} onClick={() => setKind(k)}>{t}</button>)}</div>
      </div>
      <div className="grid">
        <div className="card"><div className="k">Subiram</div><div className="v positivo">{ups.length}</div><div className="d">de {movers.length} ativos ({label})</div></div>
        <div className="card"><div className="k">Caíram</div><div className="v negativo">{downs.length}</div><div className="d">de {movers.length} ativos ({label})</div></div>
        <div className="card"><div className="k">Variação média</div><div className={`v ${avg < 0 ? "negativo" : "positivo"}`}>{avg >= 0 ? "+" : ""}{pct(avg, 2)}</div><div className="d">média simples da lista</div></div>
        <div className="card"><div className="k">Maior alta</div><div className="v">{ups[0]?.symbol ?? "—"}</div><div className="d">{ups[0] ? `+${pct(ups[0].change, 2)}` : "nenhuma"}</div></div>
        <div className="card"><div className="k">Maior baixa</div><div className="v">{downs[0]?.symbol ?? "—"}</div><div className="d">{downs[0] ? pct(downs[0].change, 2) : "nenhuma"}</div></div>
      </div>
      <div className="two">
        {boxes.map(([title, tone, rows, total]) => (
          <section className="card movers" key={title}>
            <h4 className={tone}>{title}</h4>
            {rows.map((m) => (
              <Link className="mover" to="/mercado" key={m.symbol}>
                <Avatar symbol={m.symbol} />
                <div><b>{m.symbol}</b><div className="muted">{CLASS_NAMES[m.kind] ?? m.kind}</div></div>
                <i />
                <div className="num"><small className="sr">Valor (R$) </small>{num(m.close)}</div>
                <div className={`num ${tone}`}><small className="sr">Variação </small>{m.change > 0 ? "+" : ""}{pct(m.change, 2)}</div>
              </Link>
            ))}
            {rows.length === 0 && <p className="muted">Nenhum ativo neste lado no período.</p>}
            {total > 5 && <button type="button" className="sec more" onClick={() => setLimit(limit > 5 ? 5 : 15)}>{limit > 5 ? "Mostrar menos" : `Ver mais (${Math.min(total, 15)})`}</button>}
          </section>
        ))}
      </div>
      {sorted.length > 1 && <>
        <h4 className="chart-title">Variação de cada ativo ({label})</h4>
        <div className="chartbox" style={{ height: Math.max(180, sorted.length * 22 + 40) }}>
          <ResponsiveContainer>
            <BarChart data={sorted} layout="vertical" margin={{ left: 8, right: 16 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" tickFormatter={(v) => pct(Number(v), 0)} />
              <YAxis type="category" dataKey="symbol" width={64} interval={0} tick={{ fontSize: 12 }} />
              <Tooltip formatter={(v) => pct(Number(v), 2)} labelFormatter={(s) => s} cursor={{ fillOpacity: 0.1 }} />
              <Bar dataKey="change" name="Variação" isAnimationActive={false}>
                {sorted.map((m) => <Cell key={m.symbol} fill={m.change >= 0 ? "var(--good)" : "var(--bad)"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </>}
      <p className="muted">Último fechamento contra o de {period === 1 ? "um pregão" : `${period} pregões`} antes, só entre os ativos da sua lista. <Link to="/mercado">Ver todos</Link></p>
    </>
  );
}
