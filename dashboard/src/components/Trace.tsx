import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { api, put } from "../api";
import { errorText } from "./settings";

type Level = "info" | "warn" | "error";
interface TraceEvent {
  id: number; ts: string; kind: string; level: Level; summary: string;
  method?: string; url?: string; path?: string; host?: string; status?: number; ms?: number;
  logger?: string; job?: string; key?: string; items?: number; run_id?: number;
  detail?: Record<string, unknown>;
}
interface TraceState {
  enabled: boolean; bodies: boolean; total: number; capacity: number; errors: number;
  by_kind: Record<string, number>; last_id: number; events?: TraceEvent[];
}

const FILTERS = [
  ["", "Tudo"], ["entrada", "Pedidos da tela"], ["saida", "Chamadas externas"], ["falhas", "Falhas"],
  ["job", "Jobs"], ["config", "Configuração"], ["log", "Logs"],
] as const;
const KIND_LABEL: Record<string, string> = { entrada: "entrada", saida: "saída", job: "job", config: "config", log: "log" };
const DETAIL_LABEL: Record<string, string> = {
  request_headers: "Cabeçalhos do pedido", request_body: "Corpo do pedido",
  response_headers: "Cabeçalhos da resposta", response_body: "Corpo da resposta", error: "Erro",
};

const time = (ts: string) => {
  const d = new Date(ts);
  return `${d.toLocaleTimeString("pt-BR")}.${String(d.getMilliseconds()).padStart(3, "0")}`;
};
const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v, null, 2));

function Detail({ e }: { e: TraceEvent }) {
  const meta = [["URL", e.url], ["Caminho", e.path], ["Logger", e.logger], ["Job", e.job], ["Execução", e.run_id],
    ["Itens", e.items], ["Chave", e.key]].filter(([, v]) => v !== undefined && v !== null);
  return (
    <div className="trace-detail">
      {meta.map(([k, v]) => <div className="kv" key={k as string}><span>{k}</span><code>{String(v)}</code></div>)}
      {Object.entries(e.detail ?? {}).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => (
        <div key={k}><h5>{DETAIL_LABEL[k] ?? k}</h5><pre>{show(v)}</pre></div>
      ))}
    </div>
  );
}

export default function Trace() {
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [paused, setPaused] = useState(false);
  const [open, setOpen] = useState<number | null>(null);

  const params = new URLSearchParams({ limit: "400", ...(kind && { kind }), ...(q.trim() && { q: q.trim() }) });
  const trace = useQuery({
    queryKey: ["trace", kind, q],
    queryFn: () => api<TraceState>(`/trace?${params}`),
    refetchInterval: (query) => (query.state.data?.enabled && !paused ? 2000 : false),
    placeholderData: (prev) => prev,
  });
  const done = (s: TraceState) => { qc.setQueryData(["trace", kind, q], (old: TraceState | undefined) => ({ ...old, ...s })); qc.invalidateQueries({ queryKey: ["trace"] }); };
  const toggle = useMutation({ mutationFn: (body: Partial<TraceState>) => put<TraceState>("/trace", body), onSuccess: done });
  const clear = useMutation({ mutationFn: () => api<TraceState>("/trace", { method: "DELETE" }), onSuccess: done });

  const s = trace.data;
  const events = s?.events ?? [];
  const exportJson = () => {
    const blob = new Blob([JSON.stringify(events, null, 2)], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `trace-${new Date().toISOString().slice(0, 19)}.json` });
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <>
      <h3>Trace</h3>
      <p className="sub">
        Liga um registro detalhado do que o serviço faz: os pedidos desta tela à API, as chamadas às fontes externas e às IAs,
        o início e o fim de cada job, as mudanças de configuração e os avisos e erros. Chaves, tokens e senhas aparecem
        como <code>***</code>. Fica só na memória (últimos {s?.capacity ?? 3000} eventos) e some ao reiniciar.
      </p>
      <div className="row">
        <label className="switch">
          <input type="checkbox" checked={!!s?.enabled} disabled={!s || toggle.isPending} onChange={(e) => toggle.mutate({ enabled: e.target.checked })} />
          <b>{s?.enabled ? "Trace ligado" : "Trace desligado"}</b>
        </label>
        <label className="switch">
          <input type="checkbox" checked={!!s?.bodies} disabled={!s || toggle.isPending} onChange={(e) => toggle.mutate({ bodies: e.target.checked })} />
          Guardar corpo dos pedidos e respostas
        </label>
        {toggle.isError && errorText(toggle.error)}
        {trace.isError && errorText(trace.error)}
      </div>

      {s && (
        <div className="chips trace-stats">
          <div className="chip"><b>Eventos</b><span>{s.total}</span></div>
          <div className="chip"><b>Pedidos da tela</b><span>{s.by_kind.entrada ?? 0}</span></div>
          <div className="chip"><b>Chamadas externas</b><span>{s.by_kind.saida ?? 0}</span></div>
          <div className="chip"><b>Jobs</b><span>{s.by_kind.job ?? 0}</span></div>
          <div className="chip"><b>Erros</b><span className={s.errors ? "err" : ""}>{s.errors}</span></div>
        </div>
      )}

      <div className="row trace-tools">
        <div className="pills" role="group" aria-label="Filtrar por tipo">
          {FILTERS.map(([id, label]) => <button type="button" key={id} className={kind === id ? "on" : ""} aria-pressed={kind === id} onClick={() => setKind(id)}>{label}</button>)}
        </div>
        <input type="search" placeholder="Buscar (caminho, host, job, mensagem…)" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar no trace" />
        <button type="button" className="sec" disabled={!s?.enabled} onClick={() => setPaused(!paused)}>{paused ? "Retomar" : "Pausar"}</button>
        <button type="button" className="sec" disabled={!events.length} onClick={exportJson}>Exportar JSON</button>
        <button type="button" className="sec" disabled={!s?.total || clear.isPending} onClick={() => clear.mutate()}>Limpar</button>
      </div>

      {!s?.enabled && !s?.total ? (
        <p className="muted">Ligue o trace e use o app: os eventos aparecem aqui a cada 2 segundos.</p>
      ) : !events.length ? (
        <p className="muted">Nenhum evento {kind || q ? "com este filtro" : "ainda"}.</p>
      ) : (
        <table className="trace">
          <thead><tr><th>Hora</th><th>Tipo</th><th>Status</th><th>O que aconteceu</th><th className="num">Tempo</th></tr></thead>
          <tbody>
            {events.map((e) => (
              <Fragment key={e.id}>
                <tr className={`lvl-${e.level}${open === e.id ? " open" : ""}`} onClick={() => setOpen(open === e.id ? null : e.id)}
                  tabIndex={0} onKeyDown={(k) => k.key === "Enter" && setOpen(open === e.id ? null : e.id)} aria-expanded={open === e.id}>
                  <td className="mono">{time(e.ts)}</td>
                  <td><span className={`tag kind-${e.kind}`}>{KIND_LABEL[e.kind] ?? e.kind}</span></td>
                  <td className={e.level === "error" ? "error" : e.level === "warn" ? "running" : "muted"}>{e.status ?? (e.level === "info" ? "—" : e.level === "warn" ? "aviso" : "erro")}</td>
                  <td className="trace-sum">{e.summary}</td>
                  <td className="num muted">{e.ms !== undefined ? `${e.ms.toLocaleString("pt-BR")} ms` : ""}</td>
                </tr>
                {open === e.id && <tr className="trace-open"><td colSpan={5}><Detail e={e} /></td></tr>}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
