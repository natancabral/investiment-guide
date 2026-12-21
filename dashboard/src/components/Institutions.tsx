import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../api";

interface Fee {
  id: number; product: string; fee_type: string; value_text: string; is_free: boolean;
  pending_text: string | null; source_url: string; checked_at: string;
}
interface Institution {
  slug: string; name: string; kind: string; site: string; fees_url: string | null; origin: "curada" | "sugerida";
  checked_at: string | null; last_error: string | null; fees: Fee[]; free_count: number; paid_count: number;
}
interface Suggestion { id: number; name: string; kind: string; site: string; fees_url: string | null; reason: string; sources: string[] }
interface Data { institutions: Institution[]; suggestions: Suggestion[]; last_run: { finished_at: string; status: string } | null }

const KINDS: [string, string][] = [["", "Todos"], ["banco", "Bancos"], ["corretora", "Corretoras e apps"], ["gestora", "Gestoras"], ["plataforma", "Plataformas"]];
const KIND_NAME: Record<string, string> = { banco: "Banco", corretora: "Corretora", gestora: "Gestora", plataforma: "Plataforma" };
const PRODUCT: Record<string, string> = {
  acoes: "Ações", fiis: "FIIs", etfs: "ETFs", bdrs: "BDRs", opcoes: "Opções", tesouro: "Tesouro Direto", renda_fixa: "Renda fixa",
  fundos: "Fundos", previdencia: "Previdência", cripto: "Cripto", exterior: "Exterior", conta: "Conta", outros: "Outros",
};
const FEE: Record<string, string> = {
  corretagem: "corretagem", custodia: "custódia", administracao: "administração", performance: "performance",
  mensalidade: "mensalidade", saque: "saque", spread: "spread", outra: "outra taxa",
};
const date = (s: string | null) => (s ? new Date(s).toLocaleDateString("pt-BR") : "—");

export default function Institutions() {
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const { data, error } = useQuery({ queryKey: ["institutions"], queryFn: () => api<Data>("/institutions") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["institutions"] });
  const run = useMutation({ mutationFn: (job: string) => post(`/run/${job}`) });
  const reviewFee = useMutation({ mutationFn: ({ id, accept }: { id: number; accept: boolean }) => post(`/institutions/fees/${id}/review`, { accept }), onSuccess: refresh });
  const reviewSug = useMutation({ mutationFn: ({ id, accept }: { id: number; accept: boolean }) => post(`/institutions/suggestions/${id}/review`, { accept }), onSuccess: refresh });

  if (error) return <p className="err">Não foi possível carregar as instituições.</p>;
  if (!data) return <p className="muted">Carregando…</p>;
  const shown = data.institutions.filter((i) => !kind || i.kind === kind);
  const rows = shown.filter((i) => i.fees.length > 0);
  const pending = shown.filter((i) => i.fees.length === 0);
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="pills">{KINDS.map(([k, label]) => <button key={k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{label}</button>)}</div>
        <div className="row" style={{ margin: 0 }}>
          <span className="muted small">Taxas lidas das páginas oficiais pela IA · última leitura: {date(data.last_run?.finished_at ?? null)}</span>
          <button className="sec" onClick={() => run.mutate("fees")} disabled={run.isPending}>Atualizar taxas</button>
          <button className="sec" onClick={() => run.mutate("institution_suggestions")} disabled={run.isPending}>Buscar instituições novas</button>
        </div>
      </div>
      {run.isSuccess && <p className="muted small">Atualização iniciada; a tabela recarrega quando terminar.</p>}
      <table>
        <thead><tr><th>Instituição</th><th>Taxas (cobradas primeiro)</th><th>Verificado</th></tr></thead>
        <tbody>
          {rows.map((i) => (
            <tr key={i.slug}>
              <td style={{ minWidth: 170 }}>
                <a href={`https://${i.site}`} target="_blank" rel="noreferrer"><b>{i.name}</b></a>
                <div className="muted small">{KIND_NAME[i.kind]}{i.origin === "sugerida" && " · sugerida pela IA"}</div>
              </td>
              <td>
                <div className="pills">
                  {[...i.fees].sort((a, b) => Number(a.is_free) - Number(b.is_free)).map((f) => (
                    <span key={f.id} className={`tag ${f.is_free ? "ok" : ""}`} title={`Fonte: ${f.source_url}`}>
                      {PRODUCT[f.product] ?? f.product} · {FEE[f.fee_type] ?? f.fee_type}: {f.value_text}
                      {f.pending_text && (
                        <span className="running"> → nova leitura: {f.pending_text}{" "}
                          <a href="#" onClick={(e) => { e.preventDefault(); reviewFee.mutate({ id: f.id, accept: true }); }}>aceitar</a> ·{" "}
                          <a href="#" onClick={(e) => { e.preventDefault(); reviewFee.mutate({ id: f.id, accept: false }); }}>ignorar</a>
                        </span>
                      )}
                    </span>
                  ))}
                </div>
              </td>
              <td className="small" style={{ whiteSpace: "nowrap" }}>
                {date(i.checked_at)}
                {i.fees_url && <div><a href={i.fees_url} target="_blank" rel="noreferrer">fonte</a></div>}
              </td>
            </tr>
          ))}
          {pending.length > 0 && (
            <tr>
              <td colSpan={3} className="small muted">
                Ainda sem taxas lidas:{" "}
                {pending.map((i, n) => (
                  <span key={i.slug} title={i.last_error ?? "aguardando a primeira leitura"}>
                    {n > 0 && ", "}<a href={`https://${i.site}`} target="_blank" rel="noreferrer">{i.name}</a>
                  </span>
                ))}
                {pending.some((i) => i.last_error?.includes("configure a Claude")) && ". Sem página de tarifas cadastrada: configure a Claude em Configurações para ela achar a página no site oficial, ou informe fees_url em config/institutions.yaml."}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      {data.suggestions.length > 0 && (
        <>
          <h4>Sugestões da IA para acompanhar</h4>
          <div className="two">
            {data.suggestions.map((s) => (
              <div className="card" key={s.id}>
                <div className="card-head">
                  <div><b>{s.name}</b> <span className="muted small">{KIND_NAME[s.kind] ?? s.kind} · {s.site}</span></div>
                  <div className="row" style={{ margin: 0 }}>
                    <button onClick={() => reviewSug.mutate({ id: s.id, accept: true })}>Aprovar</button>
                    <button className="sec" onClick={() => reviewSug.mutate({ id: s.id, accept: false })}>Rejeitar</button>
                  </div>
                </div>
                <div className="small">{s.reason}</div>
                {s.sources.length > 0 && <div className="small muted">Fontes: {s.sources.slice(0, 3).map((u, n) => <a key={u} href={u} target="_blank" rel="noreferrer">[{n + 1}] </a>)}</div>}
              </div>
            ))}
          </div>
        </>
      )}
      <p className="muted small">Ordem: menos taxas cobradas primeiro. Valores como cada instituição publica, sem impostos nem taxas da B3 que ela não cite. Comparativo educacional, não é recomendação; confira na fonte antes de decidir.</p>
    </>
  );
}
