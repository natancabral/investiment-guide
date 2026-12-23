import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "../../api";
import type { Occupation, Occupations } from "./types";

const KIND: Record<string, string> = { servicos: "serviços · 32%", comercio: "comércio · 8%", industria: "indústria · 8%", transporte_cargas: "cargas · 8%", transporte_passageiros: "passageiros · 16%" };
const norm = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase();
const MAX = 80;

interface Props { value: string; cnae: string; onPick: (o: Occupation) => void; onClear: () => void }

/** Lista oficial de ocupações do MEI (Anexo XI) com filtro por nome ou CNAE. Escolher preenche o tipo de atividade. */
export default function OccupationPicker({ value, cnae, onPick, onClear }: Props) {
  const q = useQuery({ queryKey: ["mei-occupations"], queryFn: () => api<Occupations>("/ir/mei/occupations"), staleTime: 3_600_000 });
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState(!value);
  const matches = useMemo(() => {
    const words = norm(filter).split(/\s+/).filter(Boolean);
    const list = q.data?.occupations ?? [];
    return words.length ? list.filter((o) => words.every((w) => norm(o.occupation).includes(w) || o.cnae.includes(w))) : list;
  }, [filter, q.data]);
  const known = q.data?.occupations.some((o) => norm(o.occupation) === norm(value));

  if (q.isError) return <p className="err small">Não foi possível carregar a lista oficial: {(q.error as Error).message}</p>;
  if (!q.data) return <p className="muted small">Carregando a lista oficial de ocupações do MEI…</p>;

  if (value && !open) return (
    <div className="chip" style={{ alignItems: "flex-start" }}>
      <div><b>{value}</b><span>CNAE {cnae || "—"}{!known && " · fora da lista oficial"}</span></div>
      <div className="row" style={{ margin: 0 }}>
        <button type="button" className="link small" onClick={() => setOpen(true)}>trocar</button>
        <button type="button" className="link small" onClick={() => { onClear(); setOpen(true); }}>limpar</button>
      </div>
    </div>
  );

  return (
    <div>
      <input type="search" value={filter} autoFocus={!!value} placeholder="Filtrar por nome ou CNAE (ex.: manicure, 9602)"
        aria-label="Filtrar ocupações do MEI" onChange={(e) => setFilter(e.target.value)} style={{ width: "100%" }} />
      <div role="listbox" aria-label="Ocupações permitidas ao MEI" style={{ maxHeight: 260, overflowY: "auto", border: "1px solid var(--line)", borderRadius: 9, marginTop: 6 }}>
        {matches.slice(0, MAX).map((o) => (
          <button key={o.occupation} type="button" role="option" aria-selected={norm(o.occupation) === norm(value)}
            onClick={() => { onPick(o); setFilter(""); setOpen(false); }}
            style={{ display: "flex", justifyContent: "space-between", gap: 8, width: "100%", textAlign: "left", background: "var(--card)", color: "var(--ink)", border: 0, borderBottom: "1px solid var(--line)", borderRadius: 0, fontWeight: 400 }}>
            <span>{o.occupation}</span><span className="muted small" style={{ whiteSpace: "nowrap" }}>{o.cnae} · {KIND[o.atividade] ?? o.atividade}</span>
          </button>
        ))}
        {matches.length === 0 && <p className="muted small" style={{ padding: 8 }}>Nenhuma ocupação com esse nome. Se a sua atividade não está na lista, ela <b>não é permitida no MEI</b>: procure um contador.</p>}
      </div>
      <p className="muted small">{matches.length > MAX ? `Mostrando ${MAX} de ${matches.length}: filtre para achar a sua. ` : `${matches.length} de ${q.data.total} ocupações. `}
        Fonte: <a href={q.data.source_url} target="_blank" rel="noreferrer">Portal do Empreendedor (Anexo XI da Resolução CGSN 140/2018)</a>
        {q.data.page_modified && `, página atualizada em ${new Date(q.data.page_modified).toLocaleDateString("pt-BR")}`}.
        {value && <> <button type="button" className="link small" onClick={() => setOpen(false)}>cancelar</button></>}</p>
    </div>
  );
}
