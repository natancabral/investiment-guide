import { useQuery } from "@tanstack/react-query";
import { useState, type ComponentType } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type RunRow } from "../api";
import { errorText, Section, useConfig, useSave } from "../components/settings";
import Trace from "../components/Trace";
import YoutubeList from "../components/YoutubeList";
import Backup from "../components/Backup";
import Ai from "./Ai";
import Email from "./Email";
import ExecutionSettings from "../components/ExecutionSettings";
import Integrations from "../components/Integrations";
import { SkTable } from "../components/Skeleton";

function Data() {
  const cfg = useConfig();
  const [draft, setDraft] = useState<Record<string, number>>({});
  const save = useSave("/config", () => setDraft({}));
  const value = (k: string) => draft[k] ?? cfg.data?.[k] ?? "";
  const field = (k: string, label: string) => (
    <label className="f">{label}<input type="number" min={1} max={1440} required value={value(k)} onChange={(e) => setDraft({ ...draft, [k]: +e.target.value })} /></label>
  );
  return (
    <div className="sections">
      <Section title="Frequência" hint="Os serviços releem estes valores a cada minuto. Mudar o intervalo reagenda o próximo ciclo.">
        <form className="row" onSubmit={(e) => { e.preventDefault(); save.mutate(draft); }}>
          {field("analysis_interval_minutes", "Análise (minutos)")}
          {field("collect_interval_minutes", "Coleta de notícias (minutos)")}
          <button disabled={!Object.keys(draft).length || save.isPending}>Salvar</button>
          {save.isError && errorText(save.error)}
        </form>
        {cfg.data?.scheduler && <p className="muted small">Próximas execuções: {Object.entries(cfg.data.scheduler.next_runs).map(([k, v]) => `${k} ${v ? new Date(v as string).toLocaleTimeString("pt-BR") : "—"}`).join(" · ")}</p>}
      </Section>
    </div>
  );
}

function Runs() {
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api<RunRow[]>("/runs?limit=30"), refetchInterval: 15_000 });
  return (
    <>
      <h3>Execuções recentes</h3>
      {runs.data?.some((r) => r.status === "error") && <p className="err">Há jobs com erro. Veja a coluna Mensagem.</p>}
      {runs.isLoading ? <SkTable head={["Serviço", "Job", "Início", "Status", "Itens", "Mensagem"]} rows={8} label="Carregando execuções…" /> :
      <table><thead><tr><th>Serviço</th><th>Job</th><th>Início</th><th>Status</th><th>Itens</th><th>Mensagem</th></tr></thead>
        <tbody>{runs.data?.map((r) => <tr key={r.id}><td>{r.service}</td><td>{r.job}</td><td>{new Date(r.started_at).toLocaleString("pt-BR")}</td><td className={r.status}>{r.status}</td><td>{r.items}</td><td className="muted">{r.message}</td></tr>)}</tbody></table>}
    </>
  );
}

type Tab = { id: string; label: string; icon: string; what: string; Panel: ComponentType };
const TABS: Tab[] = [
  { id: "dados", label: "Dados e coleta", icon: "⏱", what: "De quanto em quanto tempo o app busca cotações e notícias.", Panel: Data },
  { id: "email", label: "E-mail", icon: "✉", what: "Quais remetentes ler, notas de corretagem para importar na carteira e envio do resumo diário.", Panel: Email },
  { id: "ia", label: "IA", icon: "✦", what: "Qual IA escreve os resumos e analisa as notícias: local (Ollama) ou na nuvem, com as chaves.", Panel: Ai },
  { id: "conexoes", label: "Conexões", icon: "⛓", what: "Cotações (brapi), corretoras para enviar ordens (Binance, Mercado Bitcoin, MetaTrader 5, IBKR) e Open Finance (Pluggy), cada um com o passo a passo.", Panel: Integrations },
  { id: "ordens", label: "Ordens", icon: "⇄", what: "Envio real por corretora, tetos por ordem e por dia, ativos permitidos e Pix de depósito.", Panel: ExecutionSettings },
  { id: "youtube", label: "Canais e vídeos", icon: "▶", what: "Canais do YouTube acompanhados e os vídeos transcritos para a análise.", Panel: YoutubeList },
  { id: "backup", label: "Backup", icon: "⇅", what: "Exportar e importar todos os dados (JSON ou SQL): transcrições, análises, regras, taxas, compras e configurações.", Panel: Backup },
  { id: "execucoes", label: "Execuções", icon: "↻", what: "Histórico dos jobs: o que rodou, quando, quantos itens e se deu erro.", Panel: Runs },
  { id: "trace", label: "Trace", icon: "⌕", what: "Registro detalhado de cada chamada, para investigar quando algo não funciona.", Panel: Trace },
];

// abas antigas que viraram parte de Conexões: os links salvos continuam abrindo
const MOVED: Record<string, string> = { corretoras: "conexoes", openfinance: "conexoes" };

export default function Config() {
  // A aba fica na URL (?aba=ia) para dar para linkar direto, como o antigo /ia. Sem aba, mostra a home.
  const [params, setParams] = useSearchParams();
  const current = TABS.find((t) => t.id === (MOVED[params.get("aba") ?? ""] ?? params.get("aba")));
  const open = (id: string | null) => setParams(id ? { aba: id } : {});
  if (!current) return (
    <>
      <h2>Configurações</h2>
      <p className="sub">Escolha o que você quer ajustar.</p>
      <div className="setting-grid">
        {TABS.map((t) => (
          <Link key={t.id} className="setting-box" to={`/config?aba=${t.id}`}>
            <span className="setting-icon" aria-hidden="true">{t.icon}</span>
            <b>{t.label}</b>
            <span className="muted">{t.what}</span>
            <span className="setting-go">Abrir →</span>
          </Link>
        ))}
      </div>
    </>
  );
  const { Panel } = current;
  return (
    <>
      <nav className="crumbs" aria-label="Você está em"><button type="button" className="link" onClick={() => open(null)}>Configurações</button><span aria-hidden="true">/</span><b aria-current="page">{current.label}</b></nav>
      <div className="tabs" role="group" aria-label="Seções">
        {TABS.map((t) => <button type="button" key={t.id} className={t.id === current.id ? "on" : ""} aria-pressed={t.id === current.id} onClick={() => open(t.id)}>{t.label}</button>)}
      </div>
      <Panel />
    </>
  );
}
