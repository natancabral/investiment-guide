import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, post } from "../api";
import { apiError } from "../orders";
import { KeyField, Section } from "./settings";

interface Item { item_id: string; label: string; connector: string | null; status: string | null; last_sync_at: string | null; last_error: string | null }
interface Status { configured: boolean; items: Item[] }

const useStatus = () => useQuery({ queryKey: ["openfinance"], queryFn: () => api<Status>("/openfinance") });
const lastRead = (i: Item) => i.last_error ? <span className="err">{i.last_error}</span>
  : i.last_sync_at ? `lido em ${new Date(i.last_sync_at).toLocaleString("pt-BR")}` : "ainda não lido";

function useSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => post<{ positions: number }>("/openfinance/sync"),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["openfinance"] }); qc.invalidateQueries({ queryKey: ["portfolio-summary"] }); },
  });
}

/** Ajustes → Conexões, parte da Pluggy: chaves da Pluggy e as instituições conectadas. Só leitura: não move dinheiro. */
export default function OpenFinanceSettings() {
  const qc = useQueryClient();
  const st = useStatus();
  const refresh = () => qc.invalidateQueries({ queryKey: ["openfinance"] });
  const [f, setF] = useState({ item_id: "", label: "" });
  const add = useMutation({ mutationFn: () => post("/openfinance/items", { item_id: f.item_id.trim(), label: f.label || null }), onSuccess: () => { setF({ item_id: "", label: "" }); refresh(); } });
  const remove = useMutation({ mutationFn: (id: string) => api(`/openfinance/items/${id}`, { method: "DELETE" }), onSuccess: refresh });
  const sync = useSync();
  return (
    <div className="sections">
      <Section title="Chaves da Pluggy" hint="Client ID e Client Secret da sua conta na Pluggy. Ficam guardados só neste computador.">
        <KeyField name="PLUGGY_CLIENT_ID" label="Client ID" site="https://docs.pluggy.ai/docs/authentication" />
        <KeyField name="PLUGGY_CLIENT_SECRET" label="Client Secret" />
      </Section>
      <Section title="Instituições conectadas" hint="Cada banco ou corretora autorizado na Pluggy é um “item”. Conecte a instituição pela Pluggy e cole aqui o ID do item. O app lê os investimentos todo dia às 6h30.">
        {st.data?.items.length ? (
          <table><thead><tr><th>Nome</th><th>Instituição</th><th>Última leitura</th><th /></tr></thead>
            <tbody>{st.data.items.map((i) => (
              <tr key={i.item_id}><td>{i.label}</td><td className="small">{i.connector ?? "—"}</td><td className="small">{lastRead(i)}</td>
                <td><button type="button" className="link" onClick={() => { if (confirm(`Remover ${i.label}?`)) remove.mutate(i.item_id); }}>remover</button></td></tr>))}</tbody></table>
        ) : <p className="muted">Nenhuma instituição conectada.</p>}
        <form className="row" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <label className="f">ID do item<input required value={f.item_id} pattern="[0-9a-fA-F-]{36}" placeholder="xxxxxxxx-xxxx-…" onChange={(e) => setF({ ...f, item_id: e.target.value })} /></label>
          <label className="f">Nome (opcional)<input value={f.label} maxLength={60} onChange={(e) => setF({ ...f, label: e.target.value })} /></label>
          <button disabled={add.isPending || !st.data?.configured}>{add.isPending ? "Conferindo…" : "Adicionar"}</button>
          <button type="button" className="sec" disabled={sync.isPending || !st.data?.items.length} onClick={() => sync.mutate()}>{sync.isPending ? "Lendo…" : "Sincronizar agora"}</button>
        </form>
        {!st.data?.configured && <p className="muted small">Salve as chaves acima antes de adicionar.</p>}
        {sync.isSuccess && <p className="small muted">{sync.data.positions} posição(ões) lida(s).</p>}
        {(add.isError || sync.isError) && <p className="err">{apiError(add.error ?? sync.error).message}</p>}
      </Section>
    </div>
  );
}

/** Quadro na Carteira: estado da última leitura e "Sincronizar agora". A configuração fica em Ajustes. */
export function OpenFinanceSync() {
  const st = useStatus();
  const sync = useSync();
  const items = st.data?.items ?? [];
  return (
    <div className="import-box">
      <div><b>Open Finance (Pluggy)</b>
        <p className="small muted">{items.length
          ? <>{items.map((i, n) => <span key={i.item_id}>{n ? " · " : ""}{i.label}: {lastRead(i)}</span>)}</>
          : "Lê os investimentos dos bancos e corretoras que você autorizar. Só leitura: não move dinheiro."}</p>
        <p className="small"><Link to="/config?aba=conexoes">Chaves e instituições em Ajustes → Conexões</Link></p></div>
      {items.length > 0 && (
        <button type="button" className="sec" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? "Lendo…" : "Sincronizar agora"}</button>
      )}
      {sync.isSuccess && <p className="small muted">{sync.data.positions} posição(ões) lida(s).</p>}
      {sync.isError && <p className="err">{apiError(sync.error).message}</p>}
    </div>
  );
}
