import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { errorText, KeyField, Section, useConfig, useSave, useSecrets } from "../components/settings";
import { Sk, SkText } from "../components/Skeleton";

type Provider = "ollama" | "claude" | "openai" | "openrouter";
type Task = "news" | "digest" | "plan";
type Company = { id: Provider; name: string; company: string; local?: boolean; recommended?: boolean; key?: string; site?: string };
const COMPANIES: Company[] = [
  { id: "claude", name: "Claude", company: "Anthropic", recommended: true, key: "ANTHROPIC_API_KEY", site: "https://console.anthropic.com" },
  { id: "openai", name: "ChatGPT", company: "OpenAI", key: "OPENAI_API_KEY", site: "https://platform.openai.com/api-keys" },
  { id: "openrouter", name: "OpenRouter", company: "Vários modelos", key: "OPENROUTER_API_KEY", site: "https://openrouter.ai/keys" },
  { id: "ollama", name: "Ollama", company: "No seu computador", local: true },
];
const byId = (id: Provider) => COMPANIES.find((c) => c.id === id)!;
const TASKS: [Task, string, string][] = [
  ["news", "Notícias", "Muitas chamadas curtas: prefira um modelo local ou barato."],
  ["digest", "Resumo diário e vídeos longos", "Poucas chamadas grandes: vale um modelo mais forte."],
  ["plan", "Plano de Ação", "Leitura do cenário e conferência das regras: o modelo pesa na qualidade da análise."],
];

type Status = Partial<Record<Provider, { available: boolean; model?: string; error?: string }>>;

/** Modelo salvo do provedor: o da tela, senão o padrão que o serviço está usando. */
function useModel(id: Provider, status?: Status): string {
  return useConfig().data?.[`llm_model_${id}`] || status?.[id]?.model || "";
}

/** Lista os modelos do provedor (com a chave já salva) e salva o escolhido. */
function ModelPicker({ provider, status, needsKey }: { provider: Provider; status?: Status; needsKey?: boolean }) {
  const saved = useModel(provider, status);
  const [draft, setDraft] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const save = useSave("/config", () => setDraft(null));
  const models = useQuery({
    queryKey: ["models", provider], staleTime: 300_000, enabled: !needsKey,
    queryFn: () => api<{ models: string[]; error: string | null }>(`/llm/models?provider=${provider}`),
  });
  const list = models.data?.models ?? [];
  const value = draft ?? saved;
  const shown = list.filter((m) => m === value || m.toLowerCase().includes(filter.toLowerCase()));
  return (
    <form className="model-picker" onSubmit={(e) => { e.preventDefault(); save.mutate({ [`llm_model_${provider}`]: draft }); }}>
      {needsKey && <p className="muted small">Salve a chave para ver a lista de modelos.</p>}
      {models.isLoading && !needsKey && <p className="muted small">Buscando modelos…</p>}
      {list.length > 8 && <input type="search" aria-label="Filtrar modelos" placeholder="Filtrar modelos…" value={filter} onChange={(e) => setFilter(e.target.value)} />}
      {list.length > 0 ? (
        <label className="f">Modelo ({list.length})
          <select value={value} onChange={(e) => setDraft(e.target.value)}>
            {!value && <option value="">Escolha um modelo</option>}
            {value && !list.includes(value) && <option value={value}>{value}</option>}
            {shown.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
      ) : (needsKey || !models.isLoading) && (
        <label className="f">Modelo
          <input value={value} placeholder="nome do modelo" onChange={(e) => setDraft(e.target.value)} />
        </label>
      )}
      {models.data?.error && <p className="err small">{models.data.error}</p>}
      {provider === "ollama" && <p className="muted small">Modelo novo? Rode antes no terminal: <code>ollama pull nome-do-modelo</code>.</p>}
      <div className="row">
        <button disabled={draft === null || draft === saved || !draft || save.isPending}>Salvar modelo</button>
        {save.isSuccess && draft === null && <span className="positivo small">Salvo</span>}
        {save.isError && errorText(save.error)}
      </div>
    </form>
  );
}

/** Chave e modelo de um provedor, aberto ao adicionar ou editar. */
/** `onClose` só no editor de um provedor novo; na lista, o nome e o Fechar já estão na linha. */
function ProviderEditor({ company, status, onClose }: { company: Company; status?: Status; onClose?: () => void }) {
  const secrets = useSecrets().data;
  const needsKey = !!company.key && !!secrets && !secrets[company.key]?.configured;
  return (
    <div className="provider-editor">
      {onClose && <div className="card-head">
        <div><b>{company.name}</b> <span className="muted small">{company.local ? "local" : "nuvem"}</span></div>
        <button type="button" className="sec" onClick={onClose}>Fechar</button>
      </div>}
      {company.local && <p className="muted small">Roda no seu computador, sem chave. Modelos grandes precisam de uma máquina forte.</p>}
      {company.key && <KeyField name={company.key} label="Chave da API" site={company.site} />}
      <ModelPicker provider={company.id} status={status} needsKey={needsKey} />
    </div>
  );
}

function Providers({ status }: { status?: Status }) {
  const secrets = useSecrets().data;
  const config = useConfig().data;
  const remove = useSave("/secrets", () => undefined);
  const [open, setOpen] = useState<Provider | null>(null);
  const [adding, setAdding] = useState(false);
  // Na lista ficam os que têm chave (ou, no Ollama, que estão rodando); os demais podem ser adicionados.
  const added = (c: Company) => (c.key ? !!secrets?.[c.key]?.configured : !!status?.[c.id]?.available);
  const listed = COMPANIES.filter(added);
  const rest = COMPANIES.filter((c) => !added(c));

  return (
    <Section title="Provedores" hint="Assinaturas como ChatGPT Plus ou Claude Pro não incluem acesso à API: a chave é cobrada à parte. Com IA na nuvem, o texto enviado sai do seu computador.">
      {!secrets || !status ? <SkText lines={2} label="Carregando provedores…" /> : (
        <ul className="provider-list">
          {listed.length === 0 && <li className="muted">Nenhum provedor ainda. Adicione um abaixo.</li>}
          {listed.map((c) => {
            const s = status[c.id];
            const key = c.key ? secrets[c.key] : undefined;
            const model = config?.[`llm_model_${c.id}`] || s?.model;
            return (
              <li key={c.id}>
                <div className="provider-row">
                  <span className={`dot ${s?.available ? "on" : ""}`} title={s?.available ? "disponível" : "indisponível"} aria-hidden="true" />
                  <span className="provider-name">
                    <b>{c.name}</b>
                    <span className="muted small">{model ? <code>{model}</code> : "sem modelo"}{key?.hint && <> · chave <code>…{key.hint}</code></>}{!s?.available && " · indisponível"}</span>
                  </span>
                  <button type="button" className="sec" aria-expanded={open === c.id} onClick={() => { setOpen(open === c.id ? null : c.id); setAdding(false); }}>{open === c.id ? "Fechar" : "Editar"}</button>
                  {c.key && key?.source === "tela" && <button type="button" className="link danger" disabled={remove.isPending} onClick={() => remove.mutate({ [c.key!]: null })}>Remover</button>}
                </div>
                {open === c.id && <ProviderEditor company={c} status={status} />}
              </li>
            );
          })}
        </ul>
      )}
      {remove.isError && errorText(remove.error)}
      {rest.length > 0 && (adding ? (
        <div className="preset-grid">
          {rest.map((c) => (
            <button type="button" key={c.id} className={open === c.id ? "on" : ""} aria-pressed={open === c.id} onClick={() => setOpen(c.id)}>
              <b>{c.name}{c.recommended && <span className="small"> ★ recomendado</span>}</b>
              <span>{c.local ? "local" : "nuvem"} · {c.company}</span>
            </button>
          ))}
        </div>
      ) : (
        <button type="button" className="sec" onClick={() => { setAdding(true); setOpen(null); }}>+ Adicionar provedor</button>
      ))}
      {adding && open && rest.some((c) => c.id === open) && <ProviderEditor company={byId(open)} status={status} onClose={() => { setOpen(null); setAdding(false); }} />}
    </Section>
  );
}

/** Uma fila por tarefa: a posição 0 é a principal, as demais são reservas, na ordem. */
function Priority({ status }: { status?: Status }) {
  const config = useConfig().data;
  const raw: Partial<Record<Task, Provider[]>> | undefined = config?.llm_priority;
  // Serviço antigo não devolve a fila do Plano: ela segue a do resumo até ser salva.
  const saved: Record<Task, Provider[]> | undefined = raw && { news: raw.news ?? [], digest: raw.digest ?? [], plan: raw.plan ?? raw.digest ?? [] };
  const [draft, setDraft] = useState<Record<Task, Provider[]> | null>(null);
  const save = useSave("/config", () => setDraft(null));
  const order = draft ?? saved;
  const hint = "Para cada uso, a principal responde. Se ela falhar ou estiver sem chave, a reserva assume, na ordem.";
  if (!order) return <Section title="Qual IA usar" hint={hint}><SkText lines={2} label="Carregando a prioridade… Se não aparecer, reinicie o serviço de análise." /><div className="row" style={{ marginTop: 12 }}><Sk w={200} h={34} r={10} /><Sk w={200} h={34} r={10} /></div></Section>;

  // Escolher numa posição tira a IA das outras; "nenhuma" sobe as reservas seguintes.
  const pick = (task: Task, i: number, id: Provider | "") => {
    const list: (Provider | "")[] = [...order[task]];
    const from = id ? list.indexOf(id) : -1;
    if (from >= 0) list[from] = list[i] ?? "";
    list[i] = id;
    setDraft({ ...order, [task]: list.filter((p): p is Provider => !!p) });
  };
  const option = (c: Company) => {
    const model = config?.[`llm_model_${c.id}`] || status?.[c.id]?.model;
    return `${c.name}${model ? ` · ${model}` : ""}${status && !status[c.id]?.available ? " (indisponível)" : ""}`;
  };

  return (
    <Section title="Qual IA usar" hint={hint}>
      <div className="groups">
        {TASKS.map(([task, title, help]) => {
          const list = order[task];
          const slots = Math.min(list.length + 1, COMPANIES.length);
          return (
            <div className="group" role="group" key={task} aria-label={title}>
              <b>{title}</b>
              <p className="muted small">{help}</p>
              <div className="form">{Array.from({ length: slots }, (_, i) => (
                <label className="f" key={i}>{i === 0 ? "Principal" : i === 1 ? "Reserva" : `Reserva ${i}`}
                  <select value={list[i] ?? ""} onChange={(e) => pick(task, i, e.target.value as Provider | "")}>
                    {i > 0 && <option value="">Nenhuma</option>}
                    {COMPANIES.map((c) => <option key={c.id} value={c.id}>{option(c)}</option>)}
                  </select>
                </label>
              ))}</div>
              {status && !list.some((p) => status[p]?.available) && <p className="err small">Nenhuma IA desta fila está disponível agora.</p>}
              {list.length === 1 && <p className="muted small">Sem reserva: se a principal falhar, a tarefa falha.</p>}
            </div>
          );
        })}
      </div>
      <div className="row">
        <button disabled={!draft || save.isPending} onClick={() => save.mutate({ llm_priority: draft })}>Salvar prioridade</button>
        {draft && <button type="button" className="sec" onClick={() => setDraft(null)}>Descartar</button>}
        {save.isSuccess && !draft && <span className="positivo">Salvo</span>}{save.isError && errorText(save.error)}
      </div>
    </Section>
  );
}

export default function Ai() {
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<Status>("/llm/status") });
  return (
    <div className="sections">
      <Providers status={llm.data} />
      <Priority status={llm.data} />
    </div>
  );
}
