import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, put, type RunRow } from "../api";

type Provider = "ollama" | "claude" | "openai" | "openrouter";
type Task = "news" | "digest";
type SecretStatus = { configured: boolean; source: "tela" | "ambiente" | null; hint: string | null };

const COMPANIES: { id: Provider; name: string; company: string; key?: string; site?: string }[] = [
  { id: "ollama", name: "Ollama", company: "Local, no seu computador" },
  { id: "claude", name: "Claude", company: "Anthropic", key: "ANTHROPIC_API_KEY", site: "https://console.anthropic.com" },
  { id: "openai", name: "ChatGPT", company: "OpenAI", key: "OPENAI_API_KEY", site: "https://platform.openai.com/api-keys" },
  { id: "openrouter", name: "OpenRouter", company: "OpenRouter", key: "OPENROUTER_API_KEY", site: "https://openrouter.ai/keys" },
];
const NAME = Object.fromEntries(COMPANIES.map((c) => [c.id, c.name])) as Record<Provider, string>;
const TASKS: [Task, string, string][] = [
  ["news", "Notícias", "Muitas chamadas curtas: prefira um modelo local ou barato."],
  ["digest", "Resumo diário e vídeos longos", "Poucas chamadas grandes: vale um modelo mais forte."],
];

const errorText = (e: unknown) => <span className="err" role="alert">{(e as Error).message}</span>;
const useConfig = () => useQuery({ queryKey: ["config"], queryFn: () => api<any>("/config") });
const useSecrets = () => useQuery({ queryKey: ["secrets"], queryFn: () => api<Record<string, SecretStatus>>("/secrets") });

/** Salva em /config ou /secrets e relê o que depende da mudança. */
function useSave(path: "/config" | "/secrets", done: () => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: unknown) => put(path, body),
    onSuccess: async () => {
      await Promise.all(["config", "secrets", "llm", "models"].map((k) => qc.invalidateQueries({ queryKey: [k] })));
      done();
    },
  });
}

function KeyField({ name, label, site }: { name: string; label: string; site?: string }) {
  const [value, setValue] = useState("");
  const status = useSecrets().data?.[name];
  const save = useSave("/secrets", () => setValue(""));
  const saved = status?.configured
    ? `${status.hint ? `termina em ${status.hint}, ` : ""}${status.source === "tela" ? "salva nesta tela" : "vinda do ambiente (.env ou app)"}`
    : "não informada";
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (value.trim()) save.mutate({ [name]: value }); }}>
      <label className="f">{label}
        <input type="password" autoComplete="off" value={value} placeholder={status?.configured ? "digite para trocar" : "cole a chave"} onChange={(e) => setValue(e.target.value)} />
      </label>
      <p className="muted small">Chave {saved}. {site && <a href={site} target="_blank" rel="noreferrer">Onde pegar</a>}</p>
      <div className="row">
        <button disabled={!value.trim() || save.isPending}>Salvar chave</button>
        {status?.source === "tela" && <button type="button" className="sec" disabled={save.isPending} onClick={() => save.mutate({ [name]: null })}>Remover</button>}
        {save.isError && errorText(save.error)}
      </div>
    </form>
  );
}

function ModelField({ provider }: { provider: Provider }) {
  const saved: string = useConfig().data?.[`llm_model_${provider}`] ?? "";
  const [draft, setDraft] = useState<string | null>(null);
  const save = useSave("/config", () => setDraft(null));
  const { data } = useQuery({ queryKey: ["models", provider], queryFn: () => api<{ models: string[]; error: string | null }>(`/llm/models?provider=${provider}`) });
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate({ [`llm_model_${provider}`]: draft }); }}>
      <label className="f">Modelo
        <input list={`models-${provider}`} value={draft ?? saved} placeholder="clique para escolher" onChange={(e) => setDraft(e.target.value)} />
        <datalist id={`models-${provider}`}>{data?.models.map((m) => <option key={m} value={m} />)}</datalist>
      </label>
      {data?.error && <p className="err small">{data.error}</p>}
      {provider === "ollama" && <p className="muted small">Modelo novo? Rode antes: ollama pull nome-do-modelo.</p>}
      <div className="row">
        <button disabled={draft === null || draft === saved || save.isPending}>Salvar modelo</button>
        {save.isError && errorText(save.error)}
      </div>
    </form>
  );
}

function Priority() {
  const saved: Record<Task, Provider[]> | undefined = useConfig().data?.llm_priority;
  const [draft, setDraft] = useState<Record<Task, Provider[]> | null>(null);
  const save = useSave("/config", () => setDraft(null));
  const order = draft ?? saved;
  if (!order) return null;
  const set = (task: Task, list: Provider[]) => setDraft({ ...order, [task]: list });
  const move = (task: Task, i: number, by: number) => {
    const list = [...order[task]];
    [list[i], list[i + by]] = [list[i + by], list[i]];
    set(task, list);
  };
  return (
    <>
      <h3>Prioridade das IAs</h3>
      <p className="sub">A primeira da lista é usada. Se ela falhar ou estiver sem chave, a próxima assume. O texto enviado a IAs na nuvem sai do seu computador, inclusive o de newsletters por e-mail.</p>
      <div className="two">
        {TASKS.map(([task, title, hint]) => (
          <section className="card" key={task} aria-label={title}>
            <b>{title}</b>
            <p className="muted small">{hint}</p>
            <ol className="order">
              {order[task].map((p, i) => (
                <li key={p}>
                  <span><b>{i + 1}.</b> {NAME[p]}</span>
                  <button type="button" className="sec" aria-label={`Subir ${NAME[p]}`} disabled={i === 0} onClick={() => move(task, i, -1)}>↑</button>
                  <button type="button" className="sec" aria-label={`Descer ${NAME[p]}`} disabled={i === order[task].length - 1} onClick={() => move(task, i, 1)}>↓</button>
                  <button type="button" className="sec" aria-label={`Tirar ${NAME[p]}`} disabled={order[task].length === 1} onClick={() => set(task, order[task].filter((x) => x !== p))}>✕</button>
                </li>
              ))}
            </ol>
            <div className="pills">
              {COMPANIES.filter((c) => !order[task].includes(c.id)).map((c) => <button type="button" key={c.id} onClick={() => set(task, [...order[task], c.id])}>+ {c.name}</button>)}
            </div>
          </section>
        ))}
      </div>
      <div className="row">
        <button disabled={!draft || save.isPending} onClick={() => save.mutate({ llm_priority: draft })}>Salvar prioridade</button>
        {draft && <button type="button" className="sec" onClick={() => setDraft(null)}>Descartar</button>}
        {save.isSuccess && !draft && <span className="positivo">Salvo</span>}{save.isError && errorText(save.error)}
      </div>
    </>
  );
}

function Ai() {
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<any>("/llm/status") });
  return (
    <>
      <Priority />
      <h3>Empresas, chaves e modelos</h3>
      <div className="two">
        {COMPANIES.map((c) => (
          <section className="card" key={c.id} aria-label={c.name}>
            <div className="card-head">
              <div><b>{c.name}</b><div className="muted small">{c.company}</div></div>
              <span className={`pill ${llm.data?.[c.id]?.available ? "ok" : "neutro"}`}>{!llm.data ? "verificando" : llm.data[c.id]?.available ? "disponível" : "indisponível"}</span>
            </div>
            {c.key && <KeyField name={c.key} label="Chave da API" site={c.site} />}
            <ModelField provider={c.id} />
          </section>
        ))}
      </div>
    </>
  );
}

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
      <table><thead><tr><th>Serviço</th><th>Job</th><th>Início</th><th>Status</th><th>Itens</th><th>Mensagem</th></tr></thead>
        <tbody>{runs.data?.map((r) => <tr key={r.id}><td>{r.service}</td><td>{r.job}</td><td>{new Date(r.started_at).toLocaleString("pt-BR")}</td><td className={r.status}>{r.status}</td><td>{r.items}</td><td className="muted">{r.message}</td></tr>)}</tbody></table>
    </>
  );
}

const TABS = [["ia", "Inteligência artificial", Ai], ["dados", "Dados e coleta", Data], ["execucoes", "Execuções", Runs]] as const;

export default function Config() {
  const [tab, setTab] = useState<string>("ia");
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
