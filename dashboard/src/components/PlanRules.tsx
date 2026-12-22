import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, brl, pct, post } from "../api";

interface Rule { key: string; value: number; unit: string; category: string; label: string; auto: boolean; source_url: string | null; evidence: string | null; updated_at: string; checked_at: string; checked_by: string }
interface Change { key: string; old_value: number; new_value: number; source_url: string | null; changed_at: string }
interface Rules { rules: Rule[]; changes: Change[]; stale_days: number }

const CATEGORY: Record<string, string> = { imposto: "Imposto", custo: "Custo", hipotese: "Hipótese do projeto" };
const fmt = (r: { unit: string }, v: number) => (r.unit === "brl" ? brl(v) : pct(v, v < 0.01 ? 2 : 1));
const day = (iso: string) => new Date(iso).toLocaleDateString("pt-BR");
const BY = { inicial: "valor inicial", "claude-web": "Claude, na web", "ia-noticias": "IA, com notícias e RSS" } as Record<string, string>;

/** Regras, impostos e custos usados no plano, com a data da última conferência semanal. */
export default function PlanRules() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["plan-rules"], queryFn: () => api<Rules>("/plan/rules") });
  const refresh = useMutation({
    mutationFn: () => post<Rules & { changed: number }>("/plan/rules/refresh"),
    onSuccess: (d) => qc.setQueryData(["plan-rules"], d),
  });
  if (!q.data) return null;
  const { rules, changes, stale_days } = q.data;
  const label = Object.fromEntries(rules.map((r) => [r.key, r]));
  const auto = rules.filter((r) => r.auto);
  const unchecked = auto.filter((r) => r.checked_by === "inicial").length;
  const oldest = auto.filter((r) => r.checked_by !== "inicial").map((r) => r.checked_at).sort()[0];
  return (
    <>
      <h3>Regras, impostos e custos usados</h3>
      <p className="muted">Ficam numa tabela e são conferidos sozinhos quando passam de {stale_days} dias: com Claude, na web (fontes oficiais primeiro); sem Claude, a IA lê as notícias e RSS coletados e a página de origem. Um valor só muda se o trecho da fonte trouxer o número novo. {unchecked === auto.length ? " Nenhuma regra foi conferida ainda: todas estão com o valor inicial do projeto."
        : <> Conferência mais antiga: {oldest ? day(oldest) : "—"}.{unchecked > 0 && ` ${unchecked} regra${unchecked > 1 ? "s ainda estão" : " ainda está"} com o valor inicial, sem conferência.`}</>}</p>
      <div style={{ marginBottom: 8 }} data-export="skip">
        <button disabled={refresh.isPending} onClick={() => refresh.mutate()}>{refresh.isPending ? "Conferindo… (pode levar alguns minutos)" : "Conferir agora"}</button>
        {refresh.data && <span className="muted"> {refresh.data.changed === 0 ? "Nenhum valor mudou." : `${refresh.data.changed} valor(es) mudaram.`}</span>}
        {refresh.isError && <span className="err"> {refresh.error.message}</span>}
      </div>
      <table><thead><tr><th>Regra</th><th>Valor</th><th>Tipo</th><th>Conferida em</th><th>Fonte</th></tr></thead>
        <tbody>{rules.map((r) => (
          <tr key={r.key}><td>{r.label}</td><td className="num"><b>{fmt(r, r.value)}</b></td><td className="muted small">{CATEGORY[r.category] ?? r.category}</td>
            <td className="muted small">{!r.auto ? "não é buscada" : r.checked_by === "inicial" ? "ainda não conferida (valor inicial)" : `${day(r.checked_at)} · ${BY[r.checked_by] ?? r.checked_by}${r.evidence ? "" : " (sem fonte nova: mantido)"}`}</td>
            <td className="muted small" title={r.evidence ?? ""}>{r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer">abrir</a> : "—"}</td></tr>
        ))}</tbody></table>
      {changes.length > 0 && <>
        <p className="muted"><b>Mudanças encontradas:</b></p>
        <ul className="muted">{changes.map((c) => { const r = label[c.key]; return <li key={c.key + c.changed_at}>{day(c.changed_at)}: {r?.label ?? c.key} de {r ? fmt(r, c.old_value) : c.old_value} para {r ? fmt(r, c.new_value) : c.new_value}{c.source_url && <> (<a href={c.source_url} target="_blank" rel="noreferrer">fonte</a>)</>}</li>; })}</ul>
      </>}
    </>
  );
}
