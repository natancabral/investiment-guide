import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, type RunRow } from "../api";
import { errorText, KeyField, useConfig, useSave } from "../components/settings";
import Trace from "../components/Trace";
import YoutubeList from "../components/YoutubeList";
import Ai from "./Ai";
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
    <>
      <h3>Frequência</h3>
      <p className="sub">Os serviços releem estes valores a cada minuto. Mudar o intervalo reagenda o próximo ciclo.</p>
      <form className="row" onSubmit={(e) => { e.preventDefault(); save.mutate(draft); }}>
        {field("analysis_interval_minutes", "Análise (minutos)")}
        {field("collect_interval_minutes", "Coleta de notícias (minutos)")}
        <button disabled={!Object.keys(draft).length || save.isPending}>Salvar</button>
        {save.isError && errorText(save.error)}
      </form>
      {cfg.data?.scheduler && <p className="muted">Próximas execuções: {Object.entries(cfg.data.scheduler.next_runs).map(([k, v]) => `${k} ${v ? new Date(v as string).toLocaleTimeString("pt-BR") : "—"}`).join(" · ")}</p>}
      <h3>Cotações da B3</h3>
      <div className="two"><section className="card" aria-label="brapi.dev"><b>brapi.dev</b><KeyField name="BRAPI_TOKEN" label="Token" site="https://brapi.dev/dashboard" /></section></div>
    </>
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

const TABS = [["dados", "Dados e coleta", Data], ["youtube", "Canais e vídeos", YoutubeList], ["ia", "IA", Ai],
  ["execucoes", "Execuções", Runs], ["trace", "Trace", Trace]] as const;

export default function Config() {
  // A aba fica na URL (?aba=ia) para dar para linkar direto, como o antigo /ia.
  const [params, setParams] = useSearchParams();
  const tab = TABS.some(([id]) => id === params.get("aba")) ? params.get("aba")! : "dados";
  const setTab = (id: string) => setParams(id === "dados" ? {} : { aba: id }, { replace: true });
  const Panel = TABS.find(([id]) => id === tab)![2];
  return (
    <>
      <h2>Configurações</h2>
      <div className="pills" role="group" aria-label="Seções">
        {TABS.map(([id, label]) => <button type="button" key={id} className={tab === id ? "on" : ""} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>)}
      </div>
      <Panel />
    </>
  );
}
