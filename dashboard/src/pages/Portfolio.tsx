import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, brl, num, pct } from "../api";
import { Busy } from "../components/Download";
import { SkCards, SkChart } from "../components/Skeleton";
import { classColor, classLabel, Gauge, LedgerImport, type Position, type Summary } from "../components/portfolio";
import { useChartColors } from "../theme";
import { EvaluateButton } from "../components/EvaluateModal";
import { OpenFinanceSync } from "../components/OpenFinance";

interface History { points: { date: string; value: number; invested: number }[]; missing: string[] }
const PERIODS: [string, number][] = [["1 mês", 31], ["3 meses", 92], ["6 meses", 183], ["1 ano", 366], ["Tudo", 0]];

/** Reais com os centavos menores. */
function Money({ v, className }: { v: number; className?: string }) {
  const [int, cents] = brl(v, 2).split(",");
  return <span className={`money-big ${className ?? ""}`}>{int}<small>,{cents}</small></span>;
}

const signed = (v: number | null | undefined, f: (x: number) => string) => v == null ? "—" : `${v > 0 ? "+" : ""}${f(v)}`;
const tone = (v: number | null | undefined) => v == null ? "" : v > 0 ? "positivo" : v < 0 ? "negativo" : "";
const valueOf = (p: Position) => p.value ?? p.cost;

function EquityChart() {
  const c = useChartColors();
  const [days, setDays] = useState(366);
  const { data } = useQuery({ queryKey: ["portfolio-history"], queryFn: () => api<History>("/portfolio/history") });
  const points = useMemo(() => {
    const pts = data?.points ?? [];
    if (!days) return pts;
    const since = new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
    return pts.filter((p) => p.date >= since);
  }, [data, days]);
  if (!data) return <section className="panel span-2"><SkChart h={240} /></section>;
  if (!points.length) return null;
  const first = points[0], last = points[points.length - 1];
  const change = first.value ? last.value / first.value - 1 : 0;
  return (
    <section className="panel span-2">
      <div className="panel-head">
        <div><span className="k">Patrimônio em bolsa</span> <b className={tone(change)}>{signed(change, (x) => pct(x, 2))}</b> <span className="muted small">no período, com aportes</span></div>
        <div className="pills">{PERIODS.map(([label, d]) => <button key={label} type="button" className={d === days ? "on" : ""} onClick={() => setDays(d)}>{label}</button>)}</div>
      </div>
      <div style={{ height: 240 }}>
        <ResponsiveContainer>
          <AreaChart data={points} margin={{ left: 0, right: 8, top: 8 }}>
            <defs><linearGradient id="eq" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={c.main} stopOpacity={0.35} /><stop offset="100%" stopColor={c.main} stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" tickFormatter={(d: string) => `${d.slice(8, 10)}/${d.slice(5, 7)}`} minTickGap={40} />
            <YAxis width={64} tickFormatter={(v: number) => v >= 1000 ? `${num(v / 1000, 1)}k` : num(v, 0)} domain={["auto", "auto"]} />
            <Tooltip formatter={(v, n) => [brl(Number(v), 2), n === "value" ? "Patrimônio" : "Aplicado"]} labelFormatter={(d) => String(d).split("-").reverse().join("/")} />
            <Area type="monotone" dataKey="value" stroke={c.main} strokeWidth={2} fill="url(#eq)" />
            <Line type="stepAfter" dataKey="invested" stroke={c.ref} strokeDasharray="4 4" dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="small muted legend-line"><span className="dot-l" style={{ background: c.main }} /> patrimônio (quantidade × fechamento)
        <span className="dot-l dashed" /> aplicado (custo das posições abertas)
        {data.missing.length > 0 && <> · sem cotação ainda: {data.missing.join(", ")}</>}</p>
    </section>
  );
}

function ClassRows({ cls, items, total, target }: { cls: string; items: Position[]; total: number; target?: number }) {
  const [open, setOpen] = useState(false);
  const value = items.reduce((a, p) => a + valueOf(p), 0);
  const cost = items.reduce((a, p) => a + p.cost, 0);
  return (
    <Fragment>
      <tr className="class-row" onClick={() => setOpen(!open)}>
        <td><button type="button" className="linklike" aria-expanded={open}><span className="dot-l" style={{ background: classColor(cls) }} /><b>{classLabel(cls)}</b></button></td>
        <td>{items.length}</td>
        <td>{brl(value, 2)}</td>
        <td className={tone(value - cost)}>{cost ? signed(value / cost - 1, (x) => pct(x, 2)) : "—"}</td>
        <td>{pct(total ? value / total : 0)} / {target != null ? pct(target) : "—"}</td>
        <td className="chev" aria-hidden="true">{open ? "▴" : "▾"}</td>
      </tr>
      {open && [...items].sort((a, b) => valueOf(b) - valueOf(a)).map((p) => (
        <tr key={p.symbol} className="asset-row">
          <td><span className="mono">{p.symbol}</span><EvaluateButton symbol={p.symbol} />{p.brokers.length > 0 && <span className="small muted"> · {p.brokers.map((b) => b.split(" ")[0]).join(", ")}</span>}</td>
          <td>{num(p.quantity, p.quantity % 1 ? 2 : 0)}</td>
          <td>{p.value != null ? brl(p.value, 2) : <span className="muted">sem cotação</span>}
            <div className="small muted">PM {brl(p.average_price, 2)} · cotação {p.price != null ? brl(p.price, 2) : "—"}</div></td>
          <td className={tone(p.gain)}>{signed(p.gain_pct, (x) => pct(x, 2))}<div className="small">{signed(p.gain, (x) => brl(x, 2))}</div></td>
          <td>{pct(total && p.value ? p.value / total : 0)}<div className={`small ${tone(p.day_change)}`}>{p.day_change != null ? `dia ${signed(p.day_change, (x) => pct(x, 2))}` : ""}</div></td>
          <td />
        </tr>
      ))}
    </Fragment>
  );
}

export default function Portfolio() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["portfolio-summary"], queryFn: () => api<Summary>("/portfolio/summary") });
  const snapshot = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData(); fd.append("file", file);
      const r = await fetch("/api/portfolio/import", { method: "POST", body: fd });
      if (!r.ok) throw new Error(await r.text());
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["portfolio-summary"] }),
  });
  if (isLoading || !data) return <><SkCards n={3} label="Carregando carteira…" /><SkChart h={260} /></>;

  const total = data.total;
  const groups = new Map<string, Position[]>();
  for (const p of data.positions) groups.set(p.asset_class, [...(groups.get(p.asset_class) ?? []), p]);
  const sortedGroups = [...groups.entries()].sort((a, b) => b[1].reduce((s, p) => s + valueOf(p), 0) - a[1].reduce((s, p) => s + valueOf(p), 0));
  const allocation = data.allocation.filter((a) => a.value > 0).sort((a, b) => b.value - a.value);
  const below = data.allocation.filter((a) => a.target > 0 && a.diff < 0).sort((a, b) => a.diff - b.diff)[0];
  const empty = !data.has_ledger && data.others.length === 0;

  return (
    <>
      {empty && (
        <div className="alert"><span className="alert-icon" aria-hidden="true">📒</span><div><b>Monte a carteira pelo extrato da B3</b>
          A posição muda só por compra, venda ou evento lançado, e o histórico fica guardado: preço médio, resultado e o patrimônio
          ao longo do tempo saem dele. Os arquivos ficam só no seu computador. Importe os extratos no fim da página.</div></div>
      )}
      {data.warnings.length > 0 && (
        <div className="card warn"><b>Confira o livro</b><ul>{data.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
          <Link to="/carteira/lancamentos">Abrir compras e vendas</Link></div>
      )}

      <div className="dash">
        <section className="panel">
          <span className="k">Patrimônio</span>
          <Money v={total} />
          <span className="small muted">em bolsa, aplicado {brl(data.stocks.cost, 2)}</span>
        </section>
        <section className="panel span-2 alloc">
          <div className="panel-head"><span className="k up">Alocação por classe</span><span className="tag">{data.positions.length + data.others.length} itens</span></div>
          <div className="alloc-body">
            <Gauge items={allocation.map((a) => ({ key: a.asset_class, share: a.actual }))}>
              <span className="small muted">Patrimônio</span><b>{brl(total, 2)}</b>
            </Gauge>
            <ul className="legend">{allocation.map((a) => (
              <li key={a.asset_class}><span className="dot-l" style={{ background: classColor(a.asset_class) }} />{classLabel(a.asset_class)}
                <b>{pct(a.actual)}</b></li>))}
              {allocation.length === 0 && <li className="muted">Nada importado ainda.</li>}
            </ul>
          </div>
        </section>
        <section className="panel">
          <span className="k">Proventos em 12 meses</span>
          <Money v={data.income_12m} />
          <span className="small muted">{brl(data.income_12m / 12, 2)} por mês · <Link to="/carteira/proventos">ver proventos</Link></span>
        </section>

        <section className="panel">
          <span className="k">Ganho de capital (em aberto)</span>
          <Money v={data.stocks.gain} className={tone(data.stocks.gain)} />
          <span className="small"><b className={tone(data.stocks.gain_pct)}>{signed(data.stocks.gain_pct, (x) => pct(x, 2))}</b> <span className="muted">sobre o aplicado</span></span>
        </section>
        <section className="panel">
          <span className="k">Resultado das vendas</span>
          <Money v={data.stocks.realized} className={tone(data.stocks.realized)} />
          <span className="small muted">venda − preço médio, com taxas</span>
        </section>
        <section className="panel">
          <span className="k">Melhor posição</span>
          {data.best ? <><b className={`big-ticker ${tone(data.best.gain_pct)}`}>{data.best.symbol} {signed(data.best.gain_pct, (x) => pct(x, 2))}</b>
            {data.worst && data.worst.symbol !== data.best.symbol && <span className="small">pior: <b className={tone(data.worst.gain_pct)}>{data.worst.symbol} {signed(data.worst.gain_pct, (x) => pct(x, 2))}</b></span>}</>
            : <b className="big-ticker">—</b>}
        </section>
        <section className="panel">
          <span className="k">Posições no lucro</span>
          <b className="big-ticker">{data.stocks.in_profit} de {data.stocks.count}</b>
          <div className="bar ratio"><div style={{ width: `${data.stocks.count ? (100 * data.stocks.in_profit) / data.stocks.count : 0}%` }} /></div>
        </section>

        <EquityChart />
        <section className="panel">
          <span className="k">Comprar para chegar no ideal</span>
          {below ? <><b className="big-ticker">{classLabel(below.asset_class)}</b>
            <span className="small">faltam <b>{brl(-below.diff * total, 0)}</b> ({pct(below.actual)} hoje, ideal {pct(below.target)})</span>
            <span className="small muted">Ideal de config/app.yaml (exemplo, não recomendação). O <Link to="/plano">Plano de Ação</Link> divide o aporte.</span></>
            : <span className="small muted">Defina a carteira ideal em config/app.yaml (portfolio_target).</span>}
        </section>
      </div>

      <div className="h3-row"><h3>Suas posições</h3><span className="small muted">Clique na classe para abrir. A posição muda por compra ou venda lançada; o histórico fica guardado.</span></div>
      {data.positions.length > 0 ? (
        <table className="positions">
          <thead><tr><th>Classe / papel</th><th>Ativos / qtd.</th><th>Valor</th><th>Resultado</th><th>% carteira / ideal</th><th /></tr></thead>
          <tbody>{sortedGroups.map(([cls, items]) => <ClassRows key={cls} cls={cls} items={items} total={total} target={data.target[cls]} />)}</tbody>
        </table>
      ) : <p className="muted">Nenhuma ação, FII, ETF ou BDR no livro ainda.</p>}

      {data.others.length > 0 && (<>
        <div className="h3-row"><h3>Renda fixa e o que o livro não acompanha</h3><span className="small muted">da última foto da Posição B3 ({data.others[0].imported_at.slice(0, 10).split("-").reverse().join("/")})</span></div>
        <table><thead><tr><th>Produto</th><th>Classe</th><th>Instituição</th><th>Valor</th></tr></thead>
          <tbody>{data.others.map((o, i) => <tr key={i}><td>{o.product}</td><td>{classLabel(o.asset_class)}</td><td className="small">{o.institution ?? "—"}</td><td>{brl(o.value, 2)}</td></tr>)}</tbody></table>
      </>)}

      <div className="imports">
        <LedgerImport />
        <div className="import-box">
          <div><b>Foto da Posição (renda fixa, Tesouro, previdência)</b>
            <p className="small muted">Extratos › Posição › Excel. Serve para o que o livro não acompanha; ações, FIIs e ETFs com código
              vêm do livro e são ignorados aqui quando ele tem lançamentos.</p></div>
          <label className="file-btn sec">
            <input type="file" accept=".xlsx,.xls,.csv" disabled={snapshot.isPending} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) snapshot.mutate(f); }} />
            {snapshot.isPending ? <Busy>Importando…</Busy> : "Importar posição"}
          </label>
          {snapshot.isError && <p className="err">{(snapshot.error as Error).message}</p>}
        </div>
        <OpenFinanceSync />
      </div>
    </>
  );
}
