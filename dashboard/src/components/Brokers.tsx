import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../api";
import { errorText } from "./settings";

export interface Connection {
  id: number; kind: "mt5" | "ibkr"; label: string; settings: Record<string, unknown>;
  last_check: Record<string, any> | null; verified_at: string | null;
}

const BRIDGE_GUIDE = "https://github.com/natancabral/investiment-guide/blob/main/bridges/mt5/README.md";
const NAMES = { mt5: "MetaTrader 5", ibkr: "Interactive Brokers" } as const;

export const useBrokerConnections = () =>
  useQuery({ queryKey: ["broker-connections"], queryFn: () => api<Connection[]>("/broker-connections") });

function useConnectionActions() {
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["broker-connections"] }); qc.invalidateQueries({ queryKey: ["execution-routes"] }); };
  const add = useMutation({ mutationFn: (body: Record<string, unknown>) => post<{ id: number; error?: string }>("/broker-connections", body), onSuccess: refresh });
  const verify = useMutation({ mutationFn: (id: number) => post(`/broker-connections/${id}/verify`), onSuccess: refresh });
  const remove = useMutation({ mutationFn: (id: number) => api(`/broker-connections/${id}`, { method: "DELETE" }), onSuccess: refresh });
  return { add, verify, remove };
}

/** Contas já conectadas de um tipo, com conferir e remover. */
function ConnectionList({ kind, actions }: { kind: "mt5" | "ibkr"; actions: ReturnType<typeof useConnectionActions> }) {
  const list = useBrokerConnections().data?.filter((c) => c.kind === kind) ?? [];
  const { verify, remove } = actions;
  if (!list.length) return null;
  const account = (c: Connection) => {
    const chk = c.last_check;
    if (!chk) return "—";
    const demo = kind === "mt5" ? chk.account?.demo ?? chk.demo : chk.paper;
    return demo ? (kind === "mt5" ? "conta demo" : "conta paper") : <b className="negativo">conta REAL</b>;
  };
  return (<>
    <table><thead><tr><th>Nome</th><th>Conta</th><th>Conferida</th><th /></tr></thead>
      <tbody>{list.map((c) => (
        <tr key={c.id}><td>{c.label}</td><td className="small">{account(c)}</td>
          <td className="muted small">{c.verified_at ? new Date(c.verified_at).toLocaleString("pt-BR") : "—"}</td>
          <td className="actions-cell"><button type="button" className="link" onClick={() => verify.mutate(c.id)} disabled={verify.isPending}>conferir</button>{" "}
            <button type="button" className="link" onClick={() => { if (confirm(`Remover ${c.label}?`)) remove.mutate(c.id); }}>remover</button></td></tr>))}</tbody></table>
    {verify.isError && errorText(verify.error)}
  </>);
}

function SaveRow({ add, note }: { add: ReturnType<typeof useConnectionActions>["add"]; note: string }) {
  return (
    <div className="actions">
      {add.isError ? errorText(add.error) : add.data?.error
        ? <span className="err">Salva, mas a conferência falhou: {add.data.error}</span>
        : <span className="muted small">{note}</span>}
      <button disabled={add.isPending}>{add.isPending ? "Conectando…" : "Salvar e conferir"}</button>
    </div>
  );
}

const randomToken = () => Array.from(crypto.getRandomValues(new Uint8Array(24)), (b) => b.toString(16).padStart(2, "0")).join("");

/** MetaTrader 5: ordens de ações e FIIs da B3, pela ponte que roda no Windows ao lado do terminal. */
export function Mt5Service() {
  const actions = useConnectionActions();
  const [f, setF] = useState({ label: "", url: "http://127.0.0.1:8765", token: "" });
  const submit = () => actions.add.mutate({ kind: "mt5", label: f.label || NAMES.mt5, url: f.url, token: f.token },
    { onSuccess: () => setF({ ...f, label: "", token: "" }) });
  return (<>
    <ConnectionList kind="mt5" actions={actions} />
    <div className="howto">
      <b>O que é e como funciona</b>
      <p>O MetaTrader 5 é o programa de negociação que várias corretoras brasileiras liberam para a B3. Ele não tem chave de API: o app conversa com ele por uma <b>ponte</b>, um pequeno programa que vem com o Investiment Guide e roda no mesmo Windows do MetaTrader (o MetaTrader só existe para Windows).</p>
      <ol>
        <li>Peça à sua corretora o MetaTrader 5 para a B3 e entre nele, de preferência numa <b>conta demo</b>.</li>
        <li>No MetaTrader: Ferramentas → Opções → Expert Advisors → marque <b>Permitir negociação algorítmica</b>.</li>
        <li>Instale e abra a ponte nesse Windows, seguindo o guia abaixo. Na hora de abrir, você escolhe um <b>token</b> (uma senha longa): use o botão “Gerar” aqui e copie o mesmo texto para a ponte.</li>
        <li>Preencha o <b>endereço da ponte</b>: se o app roda no mesmo Windows, deixe <code>http://127.0.0.1:8765</code>. Se a ponte está em outro PC ou numa máquina virtual, use o IP dele na sua rede, por exemplo <code>http://192.168.0.20:8765</code>.</li>
      </ol>
      <a href={BRIDGE_GUIDE} target="_blank" rel="noreferrer">Guia de instalação da ponte ↗</a>
    </div>
    <form className="form-grid" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label className="f">Endereço da ponte<input required value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></label>
      <label className="f">Token (o mesmo da ponte)
        <span className="input-with-btn">
          <input required minLength={16} autoComplete="off" spellCheck={false} value={f.token} onChange={(e) => setF({ ...f, token: e.target.value })} />
          <button type="button" className="sec" onClick={() => setF({ ...f, token: randomToken() })}>Gerar</button>
        </span></label>
      <label className="f">Apelido (opcional)<input value={f.label} maxLength={60} placeholder={NAMES.mt5} onChange={(e) => setF({ ...f, label: e.target.value })} /></label>
      <SaveRow add={actions.add} note="A conferência mostra a conta, o saldo e se ela é demo ou real." />
    </form>
  </>);
}

const PORTS = [
  { value: "4002", label: "IB Gateway, conta paper (4002)" },
  { value: "4001", label: "IB Gateway, conta real (4001)" },
  { value: "7497", label: "TWS, conta paper (7497)" },
  { value: "7496", label: "TWS, conta real (7496)" },
];

/** Interactive Brokers: ações e ETFs do exterior, pelo TWS ou IB Gateway aberto neste computador. */
export function IbkrService() {
  const actions = useConnectionActions();
  const [f, setF] = useState({ label: "", host: "127.0.0.1", port: "4002", client_id: "17", account: "" });
  const submit = () => actions.add.mutate({ kind: "ibkr", label: f.label || NAMES.ibkr, host: f.host, port: Number(f.port), client_id: Number(f.client_id), account: f.account || null },
    { onSuccess: () => setF({ ...f, label: "" }) });
  return (<>
    <ConnectionList kind="ibkr" actions={actions} />
    <div className="howto">
      <b>O que é e como funciona</b>
      <p>A Interactive Brokers (IBKR) é uma corretora americana, para ações e ETFs do exterior em dólar. Ela também não usa chave de API: o app conversa com o programa <b>IB Gateway</b> (ou o TWS) aberto <b>neste computador</b>, logado na sua conta.</p>
      <ol>
        <li>Baixe e instale o IB Gateway e entre com seu usuário da IBKR. Para testar, escolha <b>Paper Trading</b> na tela de login.</li>
        <li>No Gateway: Configure → Settings → API → Settings. Marque <b>Enable ActiveX and Socket Clients</b> e deixe <b>Allow connections from localhost only</b> marcado.</li>
        <li>Abaixo, escolha a porta que bate com o que você abriu. O Gateway precisa ficar aberto enquanto o app manda ordens.</li>
      </ol>
      <a href="https://www.interactivebrokers.com/en/trading/ibgateway-stable.php" target="_blank" rel="noreferrer">Baixar o IB Gateway ↗</a>
    </div>
    <form className="form-grid" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label className="f">Programa e conta
        <select value={PORTS.some((p) => p.value === f.port) ? f.port : ""} onChange={(e) => setF({ ...f, port: e.target.value })}>
          {PORTS.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
          {!PORTS.some((p) => p.value === f.port) && <option value="">Outra porta ({f.port})</option>}
        </select></label>
      <label className="f">Apelido (opcional)<input value={f.label} maxLength={60} placeholder={NAMES.ibkr} onChange={(e) => setF({ ...f, label: e.target.value })} /></label>
      <details className="advanced">
        <summary>Avançado (só se precisar mudar)</summary>
        <div className="form-grid">
          <label className="f">Computador do Gateway<input value={f.host} onChange={(e) => setF({ ...f, host: e.target.value })} /></label>
          <label className="f">Porta<input inputMode="numeric" value={f.port} onChange={(e) => setF({ ...f, port: e.target.value })} /></label>
          <label className="f">Client ID<input inputMode="numeric" value={f.client_id} onChange={(e) => setF({ ...f, client_id: e.target.value })} /></label>
          <label className="f">Conta (se tiver mais de uma)<input value={f.account} onChange={(e) => setF({ ...f, account: e.target.value })} /></label>
        </div>
        <p className="muted small"><code>127.0.0.1</code> é este computador. O Client ID é um número qualquer que identifica o app no Gateway; troque só se outro programa já usa o 17.</p>
      </details>
      <SaveRow add={actions.add} note="A conferência mostra se a conta é paper ou real." />
    </form>
  </>);
}
