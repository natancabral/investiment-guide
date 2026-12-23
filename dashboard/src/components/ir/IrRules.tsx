import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, brl, pct, post } from "../../api";
import type { IrRule } from "./types";

interface Rules { rules: IrRule[]; changes: { year: number; key: string; old_value: unknown; new_value: unknown; source_url: string | null; changed_at: string }[]; years: number[]; stale_days: number }

const TRUST: Record<number, string> = { 1: "norma", 2: "Receita/governo", 3: "contabilidade", 4: "imprensa", 5: "vídeo" };
const day = (iso: string) => new Date(iso).toLocaleDateString("pt-BR");
const BY: Record<string, string> = { inicial: "conferência manual em 23/12/2026", "claude-web": "Claude, na web", "ia-paginas": "IA, nas páginas oficiais" };

function show(r: IrRule) {
  const v = r.value as any;
  if (r.unit === "brl") return brl(v, 2);
  if (r.unit === "pct") return pct(v, 1);
  if (Array.isArray(v) && v[0]?.deduzir !== undefined)
    return <>{v.map((x: any, i: number) => <div key={i} className="small">{x.ate == null ? "acima" : `até ${brl(x.ate, 2)}`}: {pct(x.aliquota, 1)}{x.deduzir ? ` − ${brl(x.deduzir, 2)}` : ""}</div>)}</>;
  if (Array.isArray(v)) return <>{v.map((x: any, i: number) => <div key={i} className="small">até {brl(x.ate, 2)}: {pct(x.aliquota, 1)}</div>)}</>;
  if (v && typeof v === "object" && "maximo" in v)
    return <div className="small">até {brl(v.ate)}: zera (até {brl(v.maximo, 2)}); até {brl(v.limite)}: {brl(v.a, 2)} − {String(v.b).replace(".", ",")} × renda</div>;
  if (v && typeof v === "object") return <>{Object.entries(v).map(([k, x]) => <div key={k} className="small">{k.replace(/_/g, " ")}: {pct(x as number, 0)}</div>)}</>;
  return String(v);
}

/** Regras do IR com norma, fonte oficial, trecho conferido e status. */
export default function IrRules({ year }: { year: number }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["ir-rules"], queryFn: () => api<Rules>("/ir/rules") });
  const refresh = useMutation({ mutationFn: () => post<Rules & { changed: number }>("/ir/rules/refresh"), onSuccess: (d) => qc.setQueryData(["ir-rules"], d) });
  if (q.isError) return <p className="err">{q.error.message}</p>;
  if (!q.data) return <p className="muted">Carregando regras…</p>;
  const shown = q.data.rules.filter((r) => r.year === year);
  const ruleYear = shown.length ? year : Math.max(...q.data.years.filter((y) => y <= year), q.data.years[0]);
  const rows = shown.length ? shown : q.data.rules.filter((r) => r.year === ruleYear);
  const pending = rows.filter((r) => r.status !== "confirmado");
  return (
    <>
      <p className="sub">Número só entra na conta se vier de norma ou da Receita. Notícias, contabilidade e vídeos servem para descobrir mudanças: se apontarem um valor novo sem fonte oficial, a regra fica <b>pendente</b> e o valor não muda. A conferência roda toda semana (todo dia de fevereiro a maio).</p>
      {ruleYear !== year && <div className="card warn">As regras de {year} ainda não estão no app. Mostrando as de {ruleYear}, usadas na simulação.</div>}
      {pending.length > 0 && <div className="card warn"><b>{pending.length} regra(s) pendente(s)</b>: entram na conta, mas o valor ainda não foi confirmado no texto literal da fonte oficial.<ul>{pending.map((r) => <li key={r.key}>{r.label}{r.note ? `: ${r.note}` : ""}</li>)}</ul></div>}
      <div className="row" data-export="skip">
        <button disabled={refresh.isPending} onClick={() => refresh.mutate()}>{refresh.isPending ? "Conferindo nas fontes oficiais…" : "Conferir agora"}</button>
        {refresh.data && <span className="muted">{refresh.data.changed === 0 ? "Nenhum valor mudou." : `${refresh.data.changed} valor(es) mudaram.`}</span>}
        {refresh.isError && <span className="err">{refresh.error.message}</span>}
      </div>
      <table><thead><tr><th>Regra ({ruleYear})</th><th>Valor</th><th>Base legal</th><th>Status</th><th>Fonte</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key}><td>{r.label}{r.note && <div className="muted small">{r.note}</div>}</td><td>{show(r)}</td>
            <td className="muted small">{r.legal_basis}</td>
            <td className="small"><span className={`pill ${r.status === "confirmado" ? "positivo" : "running"}`}>{r.status}</span>
              <div className="muted">{r.auto ? `${day(r.checked_at)} · ${BY[r.checked_by] ?? r.checked_by}` : "tabela: conferida à mão"}</div></td>
            <td className="muted small">{r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer">{TRUST[r.source_trust] ?? "fonte"}</a> : "—"}
              {r.evidence && <div title={r.evidence}>“{r.evidence.length > 70 ? `${r.evidence.slice(0, 70)}…` : r.evidence}”</div>}</td></tr>
        ))}</tbody></table>
      {q.data.changes.length > 0 && <><h3>Mudanças encontradas</h3>
        <ul className="muted">{q.data.changes.map((c) => <li key={c.key + c.changed_at}>{day(c.changed_at)} · {c.year} · {c.key}: {String(c.old_value)} → {String(c.new_value)}{c.source_url && <> (<a href={c.source_url} target="_blank" rel="noreferrer">fonte</a>)</>}</li>)}</ul></>}
    </>
  );
}
