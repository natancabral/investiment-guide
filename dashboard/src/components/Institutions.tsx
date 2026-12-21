import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../api";
import { useRunning } from "./Activity";
import { SkTable } from "./Skeleton";

interface Fee {
  id: number; product: string; fee_type: string; value_text: string; is_free: boolean;
  pending_text: string | null; source_url: string; checked_at: string;
}
interface Institution {
  slug: string; name: string; kind: string; site: string; fees_url: string | null; origin: "curada" | "sugerida";
  checked_at: string | null; last_error: string | null; fees: Fee[]; free_count: number; paid_count: number;
  bc_name: string | null; bc_group: string | null; bc_since: string | null; bc_ref: string | null;
  total_assets: number | string | null; equity: number | string | null; credit_clients: number | null;
}
interface Suggestion { id: number; name: string; kind: string; site: string; fees_url: string | null; reason: string; sources: string[] }
interface Data { institutions: Institution[]; suggestions: Suggestion[]; last_run: { finished_at: string; status: string } | null }

const KINDS: [string, string][] = [["", "Todos"], ["banco", "Bancos"], ["corretora", "Corretoras e apps"], ["gestora", "Gestoras"], ["plataforma", "Plataformas"]];
const KIND_NAME: Record<string, string> = { banco: "Banco", corretora: "Corretora", gestora: "Gestora", plataforma: "Plataforma" };
export const PRODUCT: Record<string, string> = {
  acoes: "Ações", fiis: "FIIs", etfs: "ETFs", bdrs: "BDRs", opcoes: "Opções", tesouro: "Tesouro Direto", renda_fixa: "Renda fixa",
  fundos: "Fundos", previdencia: "Previdência", cripto: "Cripto", exterior: "Exterior", conta: "Conta", outros: "Outros",
};
export const FEE: Record<string, string> = {
  corretagem: "corretagem", custodia: "custódia", administracao: "administração", performance: "performance",
  mensalidade: "mensalidade", saque: "saque", spread: "spread", outra: "outra taxa",
};
const date = (s: string | null) => (s ? new Date(s.length === 10 ? `${s}T12:00:00` : s).toLocaleDateString("pt-BR") : "—");
const ref = (s: string | null) => (s ? `${s.slice(4)}/${s.slice(0, 4)}` : "—");
const age = (s: string) => Math.floor((Date.now() - new Date(`${s}T12:00:00`).getTime()) / (365.25 * 864e5));
const fmt = (v: number, digits: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: digits });
function money(raw: number | string | null) {
  if (raw == null) return "—";
  const v = Number(raw);
  if (v >= 1e12) return `R$ ${fmt(v / 1e12, 2)} tri`;
  if (v >= 1e9) return `R$ ${fmt(v / 1e9, v >= 1e10 ? 0 : 1)} bi`;
  return `R$ ${fmt(v / 1e6, 0)} mi`;
}
function count(v: number | null) {
  if (v == null) return "—";
  if (v >= 1e6) return `${fmt(v / 1e6, 1)} mi`;
  if (v >= 1e3) return `${fmt(v / 1e3, 0)} mil`;
  return String(v);
}

type SortKey = "fees" | "total_assets" | "equity" | "credit_clients" | "bc_since";
const COLUMNS: [SortKey, string, string][] = [
  ["fees", "Instituição", "Ordem padrão: menos taxas cobradas primeiro; no empate, as maiores"],
  ["fees", "Corretagem", "Corretagem lida da página oficial (ações primeiro)"],
  ["fees", "Custódia", "Taxa de custódia lida da página oficial"],
  ["total_assets", "Ativo total", "Tamanho do balanço, do grupo no Banco Central (IF.data)"],
  ["equity", "Patrimônio líq.", "Capital próprio do grupo (IF.data); quanto maior, mais colchão contra perdas"],
  ["credit_clients", "Clientes c/ crédito", "Clientes com empréstimo ou cartão ativo no grupo (IF.data). Não é o total de correntistas"],
  ["bc_since", "Desde", "Início de atividade no cadastro do Banco Central (pode ser posterior à fundação da marca)"],
];
function sortValue(i: Institution, key: SortKey) {
  if (key === "bc_since") return i.bc_since ? -new Date(i.bc_since).getTime() : -Infinity;
  const v = i[key as "total_assets" | "equity" | "credit_clients"];
  return v == null ? -Infinity : Number(v);
}
const pick = (fees: Fee[], type: string) =>
  fees.find((f) => f.fee_type === type && f.product === "acoes") ?? fees.find((f) => f.fee_type === type && f.product === "tesouro") ??
  fees.find((f) => f.fee_type === type);

function FeeTag({ f, review, label }: { f: Fee; review: (id: number, accept: boolean) => void; label?: boolean }) {
  return (
    <span className={`tag ${f.is_free ? "ok" : ""}`} title={`Fonte: ${f.source_url}`} style={{ display: "inline-block", marginBottom: 2 }}>
      {PRODUCT[f.product] ?? f.product}{label && ` · ${FEE[f.fee_type] ?? f.fee_type}`}: {f.value_text}
      {f.pending_text && (
        <span className="running"> → nova leitura: {f.pending_text}{" "}
          <a href="#" onClick={(e) => { e.preventDefault(); review(f.id, true); }}>aceitar</a> ·{" "}
          <a href="#" onClick={(e) => { e.preventDefault(); review(f.id, false); }}>ignorar</a>
        </span>
      )}
    </span>
  );
}

function NoFee({ i }: { i: Institution }) {
  if (i.fees.length > 0) return <span className="muted small">não informada</span>;
  return <span className="muted small" title={i.last_error ?? "aguardando a primeira leitura"}>aguardando leitura</span>;
}

export default function Institutions() {
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const [sort, setSort] = useState<SortKey>("fees");
  const { data, error } = useQuery({ queryKey: ["institutions"], queryFn: () => api<Data>("/institutions") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["institutions"] });
  const run = useMutation({ mutationFn: (job: string) => post(`/run/${job}`) });
  const busy = new Set(useRunning(["fees", "institution_suggestions"]).map((r) => r.job));
  const reviewFee = useMutation({ mutationFn: ({ id, accept }: { id: number; accept: boolean }) => post(`/institutions/fees/${id}/review`, { accept }), onSuccess: refresh });
  const reviewSug = useMutation({ mutationFn: ({ id, accept }: { id: number; accept: boolean }) => post(`/institutions/suggestions/${id}/review`, { accept }), onSuccess: refresh });

  if (error) return <p className="err">Não foi possível carregar as instituições.</p>;
  if (!data) return <SkTable head={["#", ...COLUMNS.map(([, label]) => label)]} rows={8} label="Carregando instituições…" />;
  const shown = data.institutions.filter((i) => !kind || i.kind === kind);
  const rows = sort === "fees" ? shown : [...shown].sort((a, b) => sortValue(b, sort) - sortValue(a, sort));
  const groups = new Map<string, string[]>();
  data.institutions.forEach((i) => i.bc_group && groups.set(i.bc_group, [...(groups.get(i.bc_group) ?? []), i.name]));
  const review = (id: number, accept: boolean) => reviewFee.mutate({ id, accept });
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="pills">{KINDS.map(([k, label]) => <button key={k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{label}</button>)}</div>
        <div className="row" style={{ margin: 0 }}>
          <span className="muted small">Taxas lidas das páginas oficiais pela IA · última leitura: {date(data.last_run?.finished_at ?? null)}</span>
          <button className="sec" onClick={() => run.mutate("fees")} disabled={run.isPending || busy.has("fees")}>{busy.has("fees") ? <><span className="spin" aria-hidden="true" /> Lendo taxas…</> : "Atualizar taxas"}</button>
          <button className="sec" onClick={() => run.mutate("institution_suggestions")} disabled={run.isPending || busy.has("institution_suggestions")}>{busy.has("institution_suggestions") ? <><span className="spin" aria-hidden="true" /> Buscando…</> : "Buscar instituições novas"}</button>
        </div>
      </div>
      {run.isSuccess && <p className="muted small">Atualização iniciada; a tabela recarrega quando terminar.</p>}
      <div style={{ overflowX: "auto" }}>
      <table>
        <thead>
          <tr>
            <th>#</th>
            {COLUMNS.map(([key, label, title]) => (
              <th key={label} title={title} onClick={() => setSort(key)} style={{ cursor: "pointer", whiteSpace: "nowrap" }}>
                {label}{sort === key && (key !== "fees" || label === "Instituição") ? " ▾" : ""}
              </th>
            ))}
            <th>Outras taxas</th>
            <th>Verificado</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((i, n) => {
            const brokerage = pick(i.fees, "corretagem");
            const custody = pick(i.fees, "custodia");
            const others = i.fees.filter((f) => f !== brokerage && f !== custody).sort((a, b) => Number(a.is_free) - Number(b.is_free));
            const group = i.bc_group ? groups.get(i.bc_group)!.filter((o) => o !== i.name) : [];
            const bcTitle = i.bc_name ? `${i.bc_name} · IF.data/Banco Central, data-base ${ref(i.bc_ref)}` +
              (group.length ? ` · valores do grupo, que inclui ${group.join(", ")}` : "") : "Fora do IF.data do Banco Central";
            return (
              <tr key={i.slug}>
                <td className="muted small">{n + 1}</td>
                <td style={{ minWidth: 160 }}>
                  <a href={`https://${i.site}`} target="_blank" rel="noreferrer"><b>{i.name}</b></a>
                  <div className="muted small">{KIND_NAME[i.kind]}{i.origin === "sugerida" && " · sugerida pela IA"}</div>
                </td>
                <td style={{ minWidth: 150, maxWidth: 260 }}>{brokerage ? <FeeTag f={brokerage} review={review} /> : <NoFee i={i} />}</td>
                <td style={{ minWidth: 120, maxWidth: 220 }}>{custody ? <FeeTag f={custody} review={review} /> : <NoFee i={i} />}</td>
                <td className="num" title={bcTitle} style={{ whiteSpace: "nowrap" }}>{money(i.total_assets)}{group.length > 0 && <sup className="muted"> grupo</sup>}</td>
                <td className="num" title={bcTitle} style={{ whiteSpace: "nowrap" }}>{money(i.equity)}</td>
                <td className="num" title={bcTitle} style={{ whiteSpace: "nowrap" }}>{count(i.credit_clients)}</td>
                <td className="num" title={i.bc_since ? `Início de atividade no cadastro do BC: ${date(i.bc_since)}` : bcTitle} style={{ whiteSpace: "nowrap" }}>
                  {i.bc_since ? <>{i.bc_since.slice(0, 4)} <span className="muted small">· {age(i.bc_since)} anos</span></> : "—"}
                </td>
                <td style={{ minWidth: 150 }}>
                  {others.length > 0 ? (
                    <details>
                      <summary className="small" style={{ cursor: "pointer" }}>
                        {others.filter((f) => !f.is_free).length} cobradas · {others.filter((f) => f.is_free).length} isentas
                        {others.some((f) => f.pending_text) && <span className="running"> · revisar</span>}
                      </summary>
                      <div className="pills" style={{ marginTop: 4 }}>{others.map((f) => <FeeTag key={f.id} f={f} review={review} label />)}</div>
                    </details>
                  ) : <span className="muted small">—</span>}
                </td>
                <td className="small" style={{ whiteSpace: "nowrap" }}>
                  {date(i.checked_at)}
                  {i.fees_url && <div><a href={i.fees_url} target="_blank" rel="noreferrer">fonte</a></div>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      </div>
      {shown.some((i) => i.last_error?.includes("configure a Claude")) && (
        <p className="muted small">Instituições com “aguardando leitura” não têm página de tarifas cadastrada: configure a Claude em Configurações para ela achar a página no site oficial, ou informe fees_url em config/institutions.yaml.</p>
      )}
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
      <p className="muted small">Ordem padrão: menos taxas cobradas primeiro e, no empate, as maiores; clique no cabeçalho de porte ou idade para reordenar. Taxas como cada instituição publica, sem impostos nem taxas da B3 que ela não cite. Porte vem do IF.data do Banco Central e é do grupo (conglomerado): Ágora aparece com os números do Bradesco, por exemplo. “Clientes c/ crédito” conta quem tem empréstimo ou cartão ativo, não o total de correntistas. Instituição grande não é garantia: veja a cobertura do FGC. Comparativo educacional, não é recomendação; confira na fonte antes de decidir.</p>
    </>
  );
}
