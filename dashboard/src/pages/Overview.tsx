import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, num, pct, post } from "../api";
import IndexChart from "../components/IndexChart";
import LatestNews from "../components/LatestNews";
import MacroChart from "../components/MacroChart";
import Movers from "../components/Movers";
import { useRunning } from "../components/Activity";
import { Sk, SkCards, SkChart, SkChips, SkPage, SkText } from "../components/Skeleton";

const MARKET_NAMES: Record<string, string> = { IBOV: "Ibovespa", USDBRL: "Dólar", SP500: "S&P 500", BTCUSDT: "Bitcoin (US$)", ETHUSDT: "Ethereum (US$)" };
const INDEXES = ["IBOV", "SP500", "USDBRL", "BTCUSDT"];
const BEGINNER_KEY = "alerta-iniciantes-fechado";

function PriceAlerts() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["alert-events"], queryFn: () => api<{ id: number; message: string; fired_at: string }[]>("/alerts/events?unseen=true"), refetchInterval: 120_000 });
  const seen = useMutation({ mutationFn: (id?: number) => post(id ? `/alerts/events/${id}/seen` : "/alerts/events/seen"), onSuccess: () => qc.invalidateQueries({ queryKey: ["alert-events"] }) });
  if (!data?.length) return null;
  return (
    <div className="alert" role="status">
      <span className="alert-icon" aria-hidden="true">🔔</span>
      <div><b>Alertas de preço ({data.length})</b>
        <ul>{data.slice(0, 5).map((e) => <li key={e.id}>{e.message} <span className="muted small">{new Date(e.fired_at).toLocaleString("pt-BR")}</span> <button type="button" className="link" onClick={() => seen.mutate(e.id)}>ok, vi</button></li>)}</ul>
        Critérios que você definiu; não é recomendação de compra.</div>
      <Link className="btn" to="/compras">Ver compras e alertas</Link>
      <button type="button" className="x" onClick={() => seen.mutate(undefined)} aria-label="Marcar todos os alertas como vistos">×</button>
    </div>
  );
}

const DCA_STATUS: Record<string, string> = { sem_saldo: "sem saldo", bloqueada: "bloqueada", erro: "erro", enviada: "aguardando confirmação" };

/** Compras recorrentes que não aconteceram nos últimos 7 dias (sem saldo, bloqueio, erro). */
function DcaProblems() {
  const { data } = useQuery({ queryKey: ["dca-problems"], queryFn: () => api<{ id: number; symbol: string; status: string; message: string | null; scheduled_for: string; mode: string }[]>("/dca/problems"), refetchInterval: 300_000 });
  const real = data?.filter((e) => e.mode === "real") ?? [];
  if (!real.length) return null;
  return (
    <div className="alert" role="status">
      <span className="alert-icon" aria-hidden="true">₿</span>
      <div><b>Compra recorrente com problema ({real.length})</b>
        <ul>{real.slice(0, 4).map((e) => <li key={e.id}>{e.symbol} em {new Date(e.scheduled_for).toLocaleString("pt-BR")}: {DCA_STATUS[e.status] ?? e.status}{e.message ? ` (${e.message})` : ""}</li>)}</ul></div>
      <Link className="btn" to="/cripto/recorrente">Ver compras recorrentes</Link>
    </div>
  );
}

function BeginnerAlert() {
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(BEGINNER_KEY) === "1"; } catch { return false; } });
  if (hidden) return null;
  const close = () => { try { localStorage.setItem(BEGINNER_KEY, "1"); } catch { /* sem armazenamento */ } setHidden(true); };
  return (
    <div className="alert" role="note">
      <span className="alert-icon" aria-hidden="true">🎓</span>
      <div><b>Começando agora?</b>Antes de olhar cotações, leia o guia <i>Para iniciantes</i>: reserva de emergência, como a bolsa funciona e como montar a primeira carteira, em poucos minutos.</div>
      <Link className="btn" to="/aprender">Abrir o guia para iniciantes</Link>
      <button type="button" className="x" onClick={close} aria-label="Fechar aviso">×</button>
    </div>
  );
}

export default function Overview() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["overview"], queryFn: () => api<any>("/overview"), refetchInterval: 60_000 });
  const digest = useQuery({ queryKey: ["digest"], queryFn: () => api<any>("/digest/latest") });
  const run = useMutation({ mutationFn: () => post("/run/cycle"), onSuccess: () => setTimeout(() => qc.invalidateQueries(), 3000) });
  const busy = useRunning().length > 0;
  const [index, setIndex] = useState("IBOV");
  if (!data) return (
    <SkPage>
      <SkChips />
      <h3>Cotações do dia</h3><SkCards n={4} />
      <h3>Ibovespa</h3><SkChart h={240} />
      <h3>Juros, inflação e câmbio</h3><SkCards n={7} />
    </SkPage>
  );
  const m = data.macro ?? {};
  const bond = (name: string) => data.bonds.find((b: any) => b.bond === name);
  const cards: [string, string, string?][] = [
    ["Selic meta", m.selic_meta ? `${num(m.selic_meta.value)}% a.a.` : "—", m.selic_meta?.date],
    ["CDI", m.cdi_anual ? `${num(m.cdi_anual.value)}% a.a.` : "—", m.cdi_anual?.date],
    ["IPCA 12 meses", m.ipca_12m ? `${num(m.ipca_12m.value)}%` : "—", m.ipca_12m?.date],
    ["IPCA+ 2045", bond("Tesouro IPCA+ 2045") ? `IPCA + ${num(bond("Tesouro IPCA+ 2045").buy_rate)}%` : "—", bond("Tesouro IPCA+ 2045")?.date],
    ["IPCA+ 2050", bond("Tesouro IPCA+ 2050") ? `IPCA + ${num(bond("Tesouro IPCA+ 2050").buy_rate)}%` : "—", bond("Tesouro IPCA+ 2050")?.date],
    ["Dólar (PTAX)", m.usdbrl_ptax ? `R$ ${num(m.usdbrl_ptax.value)}` : "—", m.usdbrl_ptax?.date],
    ["Fear & Greed (cripto)", data.fear_greed ? `${data.fear_greed.value}/100` : "—", data.fear_greed?.date],
  ];
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Início</h2>
          {data.last_run && <span className="muted">Último job: {data.last_run.job} ({data.last_run.status}) em {new Date(data.last_run.started_at).toLocaleString("pt-BR")}</span>}
        </div>
        <button onClick={() => run.mutate()} disabled={run.isPending || busy}>{run.isPending ? "Iniciando…" : busy ? <><span className="spin" aria-hidden="true" /> Atualizando…</> : "Atualizar agora"}</button>
      </div>
      <PriceAlerts />
      <DcaProblems />
      <BeginnerAlert />
      <div className="chips">
        {data.markets.map((x: any) => (
          <div className="chip" key={x.symbol} title={`Fechamento de ${x.date}`}>
            <div><b>{MARKET_NAMES[x.symbol] ?? x.symbol}</b><span>{num(x.close)}</span></div>
            <em className={`badge ${x.change < 0 ? "down" : ""}`}>{x.change >= 0 ? "+" : ""}{pct(x.change, 2)}</em>
          </div>
        ))}
      </div>
      <h3>Quem subiu e quem caiu</h3>
      <Movers />
      <h3>Resumo diário</h3>
      {digest.isLoading ? <div className="card"><SkText lines={4} label="Carregando resumo…" /><Sk w={160} h={9} style={{ marginTop: 10 }} /></div> : digest.data ? <div className="card" style={{ whiteSpace: "pre-wrap" }}>{digest.data.content}<div className="d muted">{digest.data.provider} · {digest.data.model} · {new Date(digest.data.created_at).toLocaleString("pt-BR")}</div></div> : <p className="muted">Ainda não gerado. O resumo é criado 4x ao dia: 07:00, 12:00, 17:00 e 22:00.</p>}
      <LatestNews />
      <div className="h3-row">
        <h3>{MARKET_NAMES[index]}</h3>
        <div className="pills" role="group" aria-label="Índice">{INDEXES.map((x) => <button key={x} type="button" className={x === index ? "on" : ""} aria-pressed={x === index} onClick={() => setIndex(x)}>{MARKET_NAMES[x]}</button>)}</div>
      </div>
      <IndexChart key={index} symbol={index} />
      <h3>Juros, inflação e câmbio</h3>
      <div className="grid">
        {cards.map(([k, v, d]) => <div className="card" key={k}><div className="k">{k}</div><div className="v">{v}</div><div className="d">{d}</div></div>)}
      </div>
      <h3>Selic contra inflação</h3>
      <MacroChart />
      {data.bonds.length > 0 && (<><h3>Tesouro Direto hoje</h3>
        <table><thead><tr><th>Título</th><th>Taxa de compra</th><th>Data</th></tr></thead>
          <tbody>{data.bonds.map((b: any) => <tr key={b.bond}><td>{b.bond}</td><td><b>{b.buy_rate == null ? "—" : b.bond.includes("IPCA") || b.bond.includes("Renda+") ? `IPCA + ${num(b.buy_rate)}%` : b.bond.includes("Selic") ? `Selic + ${num(b.buy_rate, 4)}%` : `${num(b.buy_rate)}% a.a.`}</b></td><td className="muted">{b.date}</td></tr>)}</tbody></table></>)}
      {data.focus?.length > 0 && (<><h3>Expectativas do mercado (Focus)</h3><div className="grid">{data.focus.map((f: any) => <div className="card" key={f.indicador + f.ano}><div className="k">{f.indicador} {f.ano}</div><div className="v">{num(f.mediana)}%</div><div className="d">mediana em {f.data}</div></div>)}</div></>)}
      {data.copom?.length > 0 && (<><h3>Últimos comunicados do Copom</h3><ul>{data.copom.map((c: any) => <li key={c.nro_reuniao}>{c.dataReferencia}: {c.titulo}</li>)}</ul></>)}
    </>
  );
}
