import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, post } from "../api";
import { apiError } from "../orders";
import { KeyField } from "./settings";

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

export const useOpenFinanceStatus = useStatus;

/** Ajustes → Conexões, cartão da Pluggy: chaves, passo a passo e os bancos lidos. Só leitura: não move dinheiro. */
export default function OpenFinanceSettings() {
  const qc = useQueryClient();
  const st = useStatus();
  const refresh = () => qc.invalidateQueries({ queryKey: ["openfinance"] });
  const [f, setF] = useState({ item_id: "", label: "" });
  const add = useMutation({ mutationFn: () => post("/openfinance/items", { item_id: f.item_id.trim(), label: f.label || null }), onSuccess: () => { setF({ item_id: "", label: "" }); refresh(); } });
  const remove = useMutation({ mutationFn: (id: string) => api(`/openfinance/items/${id}`, { method: "DELETE" }), onSuccess: refresh });
  const sync = useSync();
  const items = st.data?.items ?? [];
  return (<>
    <div className="howto">
      <b>O que é e como funciona</b>
      <p>A Pluggy é um serviço de Open Finance: com a sua autorização, ela lê os investimentos que você tem em bancos e corretoras e o app soma tudo na Carteira, todo dia às 6h30. Ela <b>só lê</b>: não compra, não vende e não tem ligação com as corretoras acima.</p>
      <ol>
        <li>Crie uma conta grátis no painel da Pluggy e, dentro dele, uma aplicação.</li>
        <li>Copie o <b>Client ID</b> e o <b>Client Secret</b> dessa aplicação e salve no passo 1 abaixo.</li>
        <li>Ainda no painel da Pluggy, conecte o banco ou a corretora que quer acompanhar. Você faz login do banco na tela da Pluggy, nunca aqui.</li>
        <li>Cada banco conectado ganha um código, o <b>ID do item</b>. Copie e cole no passo 2.</li>
      </ol>
      <a href="https://dashboard.pluggy.ai" target="_blank" rel="noreferrer">Abrir o painel da Pluggy ↗</a>
    </div>
    <div className="step-block">
      <b>1. Chaves da Pluggy</b>
      <KeyField name="PLUGGY_CLIENT_ID" label="Client ID" />
      <KeyField name="PLUGGY_CLIENT_SECRET" label="Client Secret" />
    </div>
    <div className="step-block">
      <b>2. Bancos e corretoras lidos</b>
      {items.length > 0 && (
        <table><thead><tr><th>Nome</th><th>Instituição</th><th>Última leitura</th><th /></tr></thead>
          <tbody>{items.map((i) => (
            <tr key={i.item_id}><td>{i.label}</td><td className="small">{i.connector ?? "—"}</td><td className="small">{lastRead(i)}</td>
              <td className="actions-cell"><button type="button" className="link" onClick={() => { if (confirm(`Remover ${i.label}?`)) remove.mutate(i.item_id); }}>remover</button></td></tr>))}</tbody></table>
      )}
      <form className="form-grid" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <label className="f">ID do item<input required value={f.item_id} pattern="[0-9a-fA-F-]{36}" placeholder="xxxxxxxx-xxxx-…" onChange={(e) => setF({ ...f, item_id: e.target.value })} /></label>
        <label className="f">Apelido (opcional)<input value={f.label} maxLength={60} placeholder="ex.: Banco do dia a dia" onChange={(e) => setF({ ...f, label: e.target.value })} /></label>
        <div className="actions">
          {(add.isError || sync.isError) ? <span className="err">{apiError(add.error ?? sync.error).message}</span>
            : sync.isSuccess ? <span className="small muted">{sync.data.positions} posição(ões) lida(s).</span>
            : !st.data?.configured ? <span className="muted small">Salve as chaves do passo 1 antes.</span> : <span />}
          {items.length > 0 && <button type="button" className="sec" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? "Lendo…" : "Ler agora"}</button>}
          <button disabled={add.isPending || !st.data?.configured}>{add.isPending ? "Conferindo…" : "Salvar"}</button>
        </div>
      </form>
    </div>
  </>);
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
