import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, brl } from "../api";
import Download from "./Download";

const PROFILE: Record<string, string> = { conservador: "Conservador", moderado: "Intermediário", arrojado: "Arrojado" };

export interface PlanRunRow {
  id: number; created_at: string; profile: string; horizon_years: number; initial: number; monthly: number; ai: boolean;
  final_base: number | null; label: string | null; note: string | null; is_month_plan: boolean;
}
export interface PlanRun extends Omit<PlanRunRow, "is_month_plan"> {
  answers: Record<string, any>; result: Record<string, any>;
  market: { price_date?: string | null; selic_now?: number | null; cdi_now?: number | null; usdbrl?: number | null } | null;
}

const json = (method: string, body?: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });

/** Lista dos planos montados: abrir de novo (sem recalcular), dar nome, baixar o JSON ou apagar. */
export default function PlanHistory({ current, onOpen, onDeleted }: {
  current: number | null; onOpen: (run: PlanRun) => void; onDeleted: (id: number) => void;
}) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const runs = useQuery({ queryKey: ["plan-runs"], queryFn: () => api<PlanRunRow[]>("/plan/runs") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["plan-runs"] });
  const fail = (e: Error) => setError(e.message);
  const open = useMutation({ mutationFn: (id: number) => api<PlanRun>(`/plan/runs/${id}`), onSuccess: onOpen, onError: fail });
  const rename = useMutation({ mutationFn: ({ id, label }: { id: number; label: string }) => api(`/plan/runs/${id}`, json("PATCH", { label: label || null })),
    onSuccess: refresh, onError: fail });
  const remove = useMutation({ mutationFn: (id: number) => api(`/plan/runs/${id}`, json("DELETE")),
    onSuccess: (_, id) => { onDeleted(id); refresh(); }, onError: fail });
  const rows = runs.data ?? [];

  return (
    <details className="card">
      <summary><b>Histórico de planos</b> <span className="muted small">{runs.data ? `${rows.length} guardado(s)` : "…"} · cada plano montado fica salvo com as respostas, o resultado e o cenário do dia</span></summary>
      {error && <p className="err">{error}</p>}
      {runs.isError && <p className="err">Não foi possível carregar o histórico: {(runs.error as Error).message}</p>}
      {runs.data && rows.length === 0 && <p className="muted">Nenhum plano ainda. Monte um plano acima e ele aparece aqui.</p>}
      {rows.length > 0 && <table>
        <thead><tr><th>Quando</th><th>Nome</th><th>Perfil</th><th>Prazo</th><th>Inicial</th><th>Por mês</th><th>Valor final (base)</th><th></th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id} style={r.id === current ? { background: "var(--accent-soft)" } : undefined}>
          <td>{new Date(r.created_at).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}
            {r.is_month_plan && <div><span className="pill positivo small">plano do mês</span></div>}</td>
          <td>{r.label ?? <span className="muted">—</span>}{r.ai && <div className="muted small">com IA</div>}</td>
          <td>{PROFILE[r.profile] ?? r.profile}</td>
          <td>{r.horizon_years} {r.horizon_years === 1 ? "ano" : "anos"}</td>
          <td className="num">{brl(r.initial)}</td>
          <td className="num">{brl(r.monthly)}</td>
          <td className="num">{r.final_base == null ? "—" : brl(r.final_base)}</td>
          <td><div className="row" style={{ marginBottom: 0, gap: 8 }}>
            <button type="button" className="link small" disabled={open.isPending} onClick={() => open.mutate(r.id)}>{r.id === current ? "aberto" : "abrir"}</button>
            <button type="button" className="link small" onClick={() => { const v = window.prompt("Nome do plano", r.label ?? ""); if (v !== null) rename.mutate({ id: r.id, label: v.trim() }); }}>nomear</button>
            <Download className="link small" href={`/api/plan/runs/${r.id}/json`} fallbackName="plano.json">JSON</Download>
            <button type="button" className="link small" onClick={() => { if (window.confirm("Apagar este plano do histórico? Não dá para desfazer.")) remove.mutate(r.id); }}>apagar</button>
          </div></td>
        </tr>)}</tbody>
      </table>}
    </details>
  );
}
