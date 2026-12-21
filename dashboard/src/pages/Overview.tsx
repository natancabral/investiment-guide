import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, num, pct, post } from "../api";
import IndexChart from "../components/IndexChart";
import Institutions from "../components/Institutions";
import Movers from "../components/Movers";
import { useRunning } from "../components/Activity";
import { Sk, SkCards, SkChart, SkChips, SkPage, SkText } from "../components/Skeleton";

const MARKET_NAMES: Record<string, string> = { IBOV: "Ibovespa", USDBRL: "Dólar", SP500: "S&P 500", BTCUSDT: "Bitcoin (US$)", ETHUSDT: "Ethereum (US$)" };
export default function Overview() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["overview"], queryFn: () => api<any>("/overview"), refetchInterval: 60_000 });
  const digest = useQuery({ queryKey: ["digest"], queryFn: () => api<any>("/digest/latest") });
  const run = useMutation({ mutationFn: () => post("/run/cycle"), onSuccess: () => setTimeout(() => qc.invalidateQueries(), 3000) });
  const busy = useRunning().length > 0;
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
      <div className="chips">
        {data.markets.map((x: any) => (
          <div className="chip" key={x.symbol} title={`Fechamento de ${x.date}`}>
            <div><b>{MARKET_NAMES[x.symbol] ?? x.symbol}</b><span>{num(x.close)}</span></div>
            <em className={`badge ${x.change < 0 ? "down" : ""}`}>{x.change >= 0 ? "+" : ""}{pct(x.change, 2)}</em>
          </div>
        ))}
      </div>
      <h3>Cotações do dia</h3>
      <Movers />
      <h3>Ibovespa</h3>
      <IndexChart symbol="IBOV" />
      <h3>Juros, inflação e câmbio</h3>
      <div className="grid">
        {cards.map(([k, v, d]) => <div className="card" key={k}><div className="k">{k}</div><div className="v">{v}</div><div className="d">{d}</div></div>)}
      </div>
      {data.focus?.length > 0 && (<><h3>Expectativas do mercado (Focus)</h3><div className="grid">{data.focus.map((f: any) => <div className="card" key={f.indicador + f.ano}><div className="k">{f.indicador} {f.ano}</div><div className="v">{num(f.mediana)}%</div><div className="d">mediana em {f.data}</div></div>)}</div></>)}
      {data.copom?.length > 0 && (<><h3>Últimos comunicados do Copom</h3><ul>{data.copom.map((c: any) => <li key={c.nro_reuniao}>{c.dataReferencia}: {c.titulo}</li>)}</ul></>)}
      <h3>Resumo diário</h3>
      {digest.isLoading ? <div className="card"><SkText lines={4} label="Carregando resumo…" /><Sk w={160} h={9} style={{ marginTop: 10 }} /></div> : digest.data ? <div className="card" style={{ whiteSpace: "pre-wrap" }}>{digest.data.content}<div className="d muted">{digest.data.provider} · {digest.data.model} · {new Date(digest.data.created_at).toLocaleString("pt-BR")}</div></div> : <p className="muted">Ainda não gerado. O resumo é criado todo dia às 07:00.</p>}
      <h3>Bancos, corretoras e gestoras: taxas e porte</h3>
      <Institutions />
    </>
  );
}
