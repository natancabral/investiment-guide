import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { errorText, KeyField, useConfig, useSave } from "../components/settings";
import { Sk, SkText } from "../components/Skeleton";

type Provider = "ollama" | "claude" | "openai" | "openrouter";
type Task = "news" | "digest" | "plan";
const COMPANIES: { id: Provider; name: string; company: string; key?: string; site?: string }[] = [
  { id: "ollama", name: "Ollama", company: "Local, no seu computador" },
  { id: "claude", name: "Claude", company: "Anthropic", key: "ANTHROPIC_API_KEY", site: "https://console.anthropic.com" },
  { id: "openai", name: "ChatGPT", company: "OpenAI", key: "OPENAI_API_KEY", site: "https://platform.openai.com/api-keys" },
  { id: "openrouter", name: "OpenRouter", company: "OpenRouter", key: "OPENROUTER_API_KEY", site: "https://openrouter.ai/keys" },
];
const TASKS: [Task, string, string][] = [
  ["news", "Notícias", "Muitas chamadas curtas: prefira um modelo local ou barato."],
  ["digest", "Resumo diário e vídeos longos", "Poucas chamadas grandes: vale um modelo mais forte."],
  ["plan", "Plano de Ação", "Leitura do cenário e conferência das regras: o modelo pesa na qualidade da análise."],
];

type Status = Partial<Record<Provider, { available: boolean }>>;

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

/** Uma fila por tarefa: a posição 0 é a principal, as demais são reservas, na ordem. */
function Priority({ status }: { status?: Status }) {
  const raw: Partial<Record<Task, Provider[]>> | undefined = useConfig().data?.llm_priority;
  // Serviço antigo não devolve a fila do Plano: ela segue a do resumo até ser salva.
  const saved: Record<Task, Provider[]> | undefined = raw && { news: raw.news ?? [], digest: raw.digest ?? [], plan: raw.plan ?? raw.digest ?? [] };
  const [draft, setDraft] = useState<Record<Task, Provider[]> | null>(null);
  const save = useSave("/config", () => setDraft(null));
  const order = draft ?? saved;
  if (!order) return <div className="card"><SkText lines={3} label="Carregando a prioridade… Se não aparecer, reinicie o serviço de análise." /><div className="row" style={{ marginTop: 12 }}><Sk w={160} h={30} r={9} /><Sk w={160} h={30} r={9} /><Sk w={160} h={30} r={9} /></div></div>;

  // Escolher numa posição tira a IA das outras; "nenhuma" sobe as reservas seguintes.
  const pick = (task: Task, i: number, id: Provider | "") => {
    const list: (Provider | "")[] = [...order[task]];
    const from = id ? list.indexOf(id) : -1;
    if (from >= 0) list[from] = list[i] ?? "";
    list[i] = id;
    setDraft({ ...order, [task]: list.filter((p): p is Provider => !!p) });
  };
  const state = (p: Provider) => (!status ? "" : status[p]?.available ? "" : " (indisponível)");

  return (
    <>
      <h3>Qual IA usar</h3>
      <p className="sub">A principal é usada. Se ela falhar ou estiver sem chave, a reserva assume, na ordem.</p>
      <div className="two">
        {TASKS.map(([task, title, hint]) => {
          const list = order[task];
          const slots = Math.min(list.length + 1, COMPANIES.length);
          return (
            <section className="card" key={task} aria-label={title}>
              <b>{title}</b>
              <p className="muted small">{hint}</p>
              {Array.from({ length: slots }, (_, i) => (
                <label className="f" key={i}>{i === 0 ? "Principal" : i === 1 ? "Se falhar, usar" : `Depois, usar (reserva ${i})`}
                  <select value={list[i] ?? ""} onChange={(e) => pick(task, i, e.target.value as Provider | "")}>
                    {i > 0 && <option value="">Nenhuma</option>}
                    {COMPANIES.map((c) => <option key={c.id} value={c.id}>{c.name}{state(c.id)}</option>)}
                  </select>
                </label>
              ))}
              {status && !list.some((p) => status[p]?.available) && <p className="err small">Nenhuma IA desta fila está disponível agora.</p>}
              {list.length === 1 && <p className="muted small">Sem reserva: se a principal falhar, a tarefa falha.</p>}
            </section>
          );
        })}
      </div>
      <p className="muted small">O texto enviado a IAs na nuvem sai do seu computador, inclusive o de newsletters por e-mail.</p>
      <div className="row">
        <button disabled={!draft || save.isPending} onClick={() => save.mutate({ llm_priority: draft })}>Salvar prioridade</button>
        {draft && <button type="button" className="sec" onClick={() => setDraft(null)}>Descartar</button>}
        {save.isSuccess && !draft && <span className="positivo">Salvo</span>}{save.isError && errorText(save.error)}
      </div>
    </>
  );
}

export default function Ai() {
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<Status>("/llm/status") });
  return (
    <>
      <Priority status={llm.data} />
      <h3>Empresas, chaves e modelos</h3>
      <div className="two">
        {COMPANIES.map((c) => (
          <section className="card" key={c.id} aria-label={c.name}>
            <div className="card-head">
              <div><b>{c.name}</b><div className="muted small">{c.company}</div></div>
              <span className={`pill ${llm.data?.[c.id]?.available ? "ok" : "neutro"}`}>{!llm.data ? <><span className="spin" aria-hidden="true" style={{ display: "inline-block", marginRight: 6, verticalAlign: -1 }} />verificando</> : llm.data[c.id]?.available ? "disponível" : "indisponível"}</span>
            </div>
            {c.key && <KeyField name={c.key} label="Chave da API" site={c.site} />}
            <ModelField provider={c.id} />
          </section>
        ))}
      </div>
    </>
  );
}
