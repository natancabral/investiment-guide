import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, post } from "../api";
import {
  apiError, type Account, type Deposit, type ExecSettings, minorText, money, type Order, patch, type Route, ROUTE_NAMES,
  ROUTE_SHORT, type Routes, STATUS_NAMES, statusClass, times, toMinor,
} from "../orders";

const CLASSES: Record<string, string> = {
  acoes: "Ações", fiis: "FIIs", exterior: "Exterior", cripto: "Cripto", reserva: "Reserva", selic: "Tesouro Selic",
  ipca: "IPCA+", pre: "Prefixado", pgbl: "PGBL",
};
const DEFAULT_CLASS: Record<Route, string> = { cripto: "cripto", mt5: "acoes", ibkr: "exterior", manual: "ipca" };
const needsLimit = (r: Route) => r === "mt5" || r === "ibkr";
const accountName = (o: Order, routes?: Routes) =>
  o.route === "manual" ? "—" : routes?.[o.route]?.find((a) => a.id === o.account_id)?.label ?? (o.account_id ? `#${o.account_id}` : "sem conta");
const fmtDate = (iso: string | null) => (iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—");
const qtyText = (q: string | null) => (q == null ? "—" : Number(q).toLocaleString("pt-BR", { maximumFractionDigits: 8 }));

function ModePill({ mode }: { mode: string }) {
  return mode === "real"
    ? <span className="pill negativo" title="Manda a ordem de verdade para a corretora">REAL</span>
    : <span className="pill neutro" title="O app só calcula; nada vai para a corretora">simulação</span>;
}

function useRefresh() {
  const qc = useQueryClient();
  return () => ["orders", "portfolio-summary", "purchases"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
}

/** Revisar, editar e confirmar um rascunho. Ordem real pede o aceite explícito; sem saldo, mostra o Pix. */
function ReviewModal({ order, routes, settings, onClose }: { order: Order; routes?: Routes; settings?: ExecSettings; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  const refresh = useRefresh();
  const [f, setF] = useState({
    account_id: order.account_id, mode: order.mode, quantity: order.quantity ?? "",
    limit: minorText(order.limit_price_minor), amount: minorText(order.amount_minor),
  });
  const [accept, setAccept] = useState(false);
  const [deposit, setDeposit] = useState<Deposit | null>(null);
  const [result, setResult] = useState<Order | null>(null);
  const cur = order.currency;
  const limitMinor = toMinor(f.limit);
  const amount = needsLimit(order.route) ? times(limitMinor, f.quantity || null) : toMinor(f.amount);
  const realOff = f.mode === "real" && !settings?.real_routes.includes(order.route);

  const changes = () => {
    const out: Record<string, unknown> = {};
    if (f.account_id !== order.account_id) out.account_id = f.account_id;
    if (f.mode !== order.mode) out.mode = f.mode;
    if (needsLimit(order.route)) {
      if (f.quantity && f.quantity !== order.quantity) out.quantity = f.quantity.replace(",", ".");
      if (limitMinor && limitMinor !== order.limit_price_minor) out.limit_price_minor = limitMinor;
    } else if (amount && amount !== order.amount_minor) out.amount_minor = amount;
    return out;
  };

  const send = useMutation({
    mutationFn: async () => {
      setDeposit(null);
      const diff = changes();
      const saved = Object.keys(diff).length ? await patch<Order>(`/orders/${order.id}`, diff) : order;
      if (saved.amount_minor !== amount) throw new Error(`O valor mudou para ${money(saved.amount_minor, cur)}: confira e confirme de novo.`);
      return post<Order>(`/orders/${order.id}/confirm`, { symbol: saved.symbol, side: saved.side, mode: saved.mode, amount_minor: saved.amount_minor });
    },
    onSuccess: (o) => { setResult(o); refresh(); },
    onError: (e) => { const err = apiError(e); if (err.code === "sem_saldo" && err.deposit) setDeposit(err.deposit); refresh(); },
  });
  const error = send.isError ? apiError(send.error) : null;
  const accounts: Account[] = order.route === "manual" ? [] : routes?.[order.route] ?? [];

  return (
    <dialog ref={ref} className="modal" onClose={onClose} onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
      <div className="modal-head">
        <div><h3>{order.side === "compra" ? "Comprar" : "Vender"} {order.symbol}</h3>
          <p className="muted small">{ROUTE_NAMES[order.route]} · {CLASSES[order.asset_class] ?? order.asset_class}
            {order.planned_minor ? ` · o plano pede ${money(order.planned_minor)}` : ""}</p></div>
        <button type="button" className="sec" onClick={() => ref.current?.close()}>Fechar</button>
      </div>

      {result ? (
        <div className="card">
          <p><b>Ordem {STATUS_NAMES[result.status] ?? result.status}</b> <ModePill mode={result.mode} /></p>
          {result.message && <p className="small">{result.message}</p>}
          {result.mode === "real" && result.status === "executada" && <p className="small muted">Lançada em <Link to="/compras">Plano × comprado</Link>{result.route !== "ibkr" ? " e no livro da carteira" : ""}.</p>}
          {result.status === "enviada" && <p className="small muted">Ficou esperando na corretora. O app confere o estado a cada 10 minutos, ou use “Atualizar estado”.</p>}
        </div>
      ) : (<>
        <div className="row">
          {accounts.length > 0 && (
            <label className="f">Conta
              <select value={f.account_id ?? ""} onChange={(e) => setF({ ...f, account_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">escolha…</option>
                {accounts.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
              </select></label>
          )}
          <label className="f">Modo
            <select value={f.mode} onChange={(e) => { setF({ ...f, mode: e.target.value as Order["mode"] }); setAccept(false); }}>
              <option value="simulacao">Simulação (nada sai do app)</option>
              <option value="real">Real (manda para a corretora)</option>
            </select></label>
          {needsLimit(order.route) ? (<>
            <label className="f">Quantidade<input inputMode="numeric" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value.replace(/[^\d]/g, "") })} /></label>
            <label className="f">Preço-limite ({cur === "USD" ? "US$" : "R$"})<input inputMode="decimal" value={f.limit} onChange={(e) => setF({ ...f, limit: e.target.value })} /></label>
          </>) : (
            <label className="f">Valor (R$)<input inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>
          )}
        </div>
        <p>Total da ordem: <b>{money(amount, cur)}</b>{order.route === "cripto" && <span className="muted small"> · compra a mercado pelo valor; a corretora cobra a taxa dela</span>}
          {order.route === "mt5" && <span className="muted small"> · ordem limitada, vale só hoje; corretagem e emolumentos da corretora</span>}</p>
        {order.note && <p className="small muted">{order.note}</p>}
        {realOff && <p className="err">O envio real de {ROUTE_SHORT[order.route]} está desligado. Ligue em <Link to="/config?aba=ordens">Ajustes → Ordens</Link>.</p>}
        {f.mode === "real" && !realOff && (
          <div className="card warn">
            <b>Ordem REAL de {money(amount, cur)}.</b> O app manda a ordem para a corretora com o seu dinheiro. Depois de executada, ela não pode ser desfeita pelo app.
            <label className="row small" style={{ marginTop: 8 }}><input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} /> Conferi ativo, quantidade e preço, e quero enviar.</label>
          </div>
        )}
        {deposit && (
          <div className="card warn">
            <b>Falta {money(deposit.missing_minor, deposit.currency)} na corretora.</b> O app não mexe no seu banco: faça o depósito você mesmo e tente de novo.
            {deposit.pix_code ? (<>
              <p className="small">Pix copia e cola com o valor que falta. Cole no app do seu banco (conta no mesmo CPF da corretora):</p>
              <textarea readOnly rows={3} value={deposit.pix_code} style={{ width: "100%" }} onFocus={(e) => e.currentTarget.select()} />
              <button type="button" className="sec" onClick={() => navigator.clipboard.writeText(deposit.pix_code!)}>Copiar código</button>
            </>) : null}
            {deposit.instructions && <p className="small">{deposit.instructions}</p>}
          </div>
        )}
        {error && !deposit && <p className="err" role="alert">{error.message}</p>}
        <div className="row">
          <button type="button" disabled={send.isPending || !amount || realOff || (f.mode === "real" && (!accept || !f.account_id))}
            onClick={() => send.mutate()}>
            {send.isPending ? "Enviando…" : deposit ? "Já depositei, tentar de novo" : f.mode === "real" ? "Enviar ordem real" : "Simular agora"}
          </button>
        </div>
      </>)}
    </dialog>
  );
}

/** Renda fixa e o que mais for comprado fora: registra quantidade e preço do que a pessoa comprou. */
function RecordModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  const refresh = useRefresh();
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), quantity: "1", price: minorText(order.amount_minor), fee: "" });
  const save = useMutation({
    mutationFn: () => post(`/orders/${order.id}/record`, { date: f.date, quantity: f.quantity.replace(",", "."), price_minor: toMinor(f.price), fee_minor: toMinor(f.fee) ?? 0 }),
    onSuccess: () => { refresh(); ref.current?.close(); },
  });
  return (
    <dialog ref={ref} className="modal" onClose={onClose} onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
      <div className="modal-head"><div><h3>Registrar compra de {order.symbol}</h3>
        <p className="muted small">Renda fixa não tem API de compra para pessoa física: compre no banco ou na corretora e anote aqui. Entra em Plano × comprado.</p></div>
        <button type="button" className="sec" onClick={() => ref.current?.close()}>Fechar</button></div>
      <form className="row" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="f">Data<input type="date" required value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label className="f">Quantidade<input required inputMode="decimal" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} /></label>
        <label className="f">Preço unitário (R$)<input required inputMode="decimal" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></label>
        <label className="f">Taxas (R$)<input inputMode="decimal" value={f.fee} onChange={(e) => setF({ ...f, fee: e.target.value })} /></label>
        <button disabled={save.isPending || !toMinor(f.price)}>Registrar</button>
      </form>
      {save.isError && <p className="err">{apiError(save.error).message}</p>}
    </dialog>
  );
}

function NewOrder({ routes, onDone }: { routes?: Routes; onDone: () => void }) {
  const refresh = useRefresh();
  const [f, setF] = useState({ route: "cripto" as Route, account_id: "", symbol: "", asset_class: "cripto", side: "compra", quantity: "", limit: "", amount: "" });
  const accounts = f.route === "manual" ? [] : routes?.[f.route] ?? [];
  const add = useMutation({
    mutationFn: () => post<Order>("/orders", {
      route: f.route, account_id: f.account_id ? Number(f.account_id) : null, symbol: f.symbol, asset_class: f.asset_class,
      side: f.side, currency: f.route === "ibkr" ? "USD" : "BRL",
      ...(needsLimit(f.route) ? { quantity: f.quantity || null, limit_price_minor: toMinor(f.limit) } : { amount_minor: toMinor(f.amount) }),
    }),
    onSuccess: () => { refresh(); onDone(); },
  });
  return (
    <div className="card">
      <b>Nova ordem (rascunho)</b>
      <form className="row" style={{ marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <label className="f">Rota<select value={f.route} onChange={(e) => { const r = e.target.value as Route; setF({ ...f, route: r, asset_class: DEFAULT_CLASS[r], account_id: "", side: "compra" }); }}>
          {(Object.keys(ROUTE_NAMES) as Route[]).map((r) => <option key={r} value={r}>{ROUTE_NAMES[r]}</option>)}</select></label>
        {accounts.length > 0 && <label className="f">Conta<select value={f.account_id} onChange={(e) => setF({ ...f, account_id: e.target.value })}>
          <option value="">padrão</option>{accounts.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}</select></label>}
        <label className="f">{f.route === "cripto" ? "Moeda (BTC, ETH)" : f.route === "manual" ? "Título ou produto" : "Ativo"}
          <input required value={f.symbol} maxLength={120} onChange={(e) => setF({ ...f, symbol: e.target.value })} placeholder={f.route === "mt5" ? "ITUB4" : f.route === "ibkr" ? "VT" : f.route === "cripto" ? "BTC" : "Tesouro IPCA+ 2035"} /></label>
        <label className="f">Classe<select value={f.asset_class} onChange={(e) => setF({ ...f, asset_class: e.target.value })}>
          {Object.entries(CLASSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {needsLimit(f.route) && <label className="f">Lado<select value={f.side} onChange={(e) => setF({ ...f, side: e.target.value })}><option value="compra">compra</option><option value="venda">venda</option></select></label>}
        {needsLimit(f.route) ? (<>
          <label className="f">Quantidade<input required inputMode="numeric" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value.replace(/[^\d]/g, "") })} /></label>
          <label className="f">Preço-limite<input required inputMode="decimal" value={f.limit} onChange={(e) => setF({ ...f, limit: e.target.value })} /></label>
        </>) : <label className="f">Valor (R$)<input required inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>}
        <button disabled={add.isPending}>Criar rascunho</button>
      </form>
      {add.isError && <p className="err">{apiError(add.error).message}</p>}
    </div>
  );
}

export default function Orders() {
  const refresh = useRefresh();
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api<Order[]>("/orders?limit=300"), refetchInterval: 60_000 });
  const routes = useQuery({ queryKey: ["execution-routes"], queryFn: () => api<Routes>("/execution/routes") });
  const settings = useQuery({ queryKey: ["execution-settings"], queryFn: () => api<ExecSettings>("/execution/settings") });
  const [review, setReview] = useState<Order | null>(null);
  const [record, setRecord] = useState<Order | null>(null);
  const [creating, setCreating] = useState(false);
  const propose = useMutation({ mutationFn: () => post<{ created: Order[]; skipped: { name: string; reason: string }[] }>("/orders/propose"), onSuccess: refresh });
  const sync = useMutation({ mutationFn: () => post<{ changed: number }>("/orders/sync"), onSuccess: refresh });
  const cancel = useMutation({ mutationFn: (id: number) => post(`/orders/${id}/cancel`), onSuccess: refresh });

  const drafts = orders.data?.filter((o) => o.status === "rascunho") ?? [];
  const history = orders.data?.filter((o) => o.status !== "rascunho") ?? [];
  const real = settings.data?.real_routes ?? [];

  return (
    <>
      <h2>Ordens</h2>
      <p className="sub">O app monta as ordens a partir do plano do mês. Você revisa e confirma cada uma; nada sai sozinho.</p>
      <div className={`card ${real.length ? "warn" : ""}`}>
        {real.length
          ? <>Envio <b>real</b> ligado em: {real.map((r) => ROUTE_SHORT[r]).join(", ")}. Tetos: {money(settings.data?.limits.BRL.order)} por ordem, {money(settings.data?.limits.BRL.day)} por dia.</>
          : <>Tudo em <b>simulação</b>: as ordens são calculadas pela cotação de agora e não saem do app.</>}
        {settings.data?.paused && <> <b className="negativo">Pausa geral ligada:</b> nenhuma ordem real sai.</>}
        {" "}<Link to="/config?aba=ordens">Ajustes → Ordens</Link>
      </div>

      <div className="row">
        <button type="button" onClick={() => propose.mutate()} disabled={propose.isPending}>{propose.isPending ? "Gerando…" : "Gerar ordens do plano do mês"}</button>
        <button type="button" className="sec" onClick={() => setCreating(!creating)}>{creating ? "Fechar" : "Nova ordem"}</button>
        <button type="button" className="sec" onClick={() => sync.mutate()} disabled={sync.isPending}>{sync.isPending ? "Atualizando…" : "Atualizar estado"}</button>
        {sync.isSuccess && <span className="muted small">{sync.data.changed} ordem(ns) mudaram.</span>}
      </div>
      {propose.isError && <p className="err">{apiError(propose.error).message} {apiError(propose.error).message.includes("plano do mês") && <Link to="/plano">Abrir o Plano de Ação</Link>}</p>}
      {propose.isSuccess && (
        <div className="card"><b>{propose.data.created.length} rascunho(s) criado(s).</b>
          {propose.data.skipped.length > 0 && <ul className="small">{propose.data.skipped.map((s) => <li key={s.name}>{s.name}: {s.reason}</li>)}</ul>}</div>
      )}
      {creating && <NewOrder routes={routes.data} onDone={() => setCreating(false)} />}

      <div className="h3-row"><h3>Rascunhos</h3><span className="small muted">Clique em Revisar para conferir e enviar (ou simular).</span></div>
      {drafts.length ? (
        <table><thead><tr><th>Ativo</th><th>Rota / conta</th><th>Modo</th><th>Qtd.</th><th>Limite</th><th>Valor</th><th>Plano</th><th /></tr></thead>
          <tbody>{drafts.map((o) => (
            <tr key={o.id}>
              <td><b>{o.symbol}</b> <span className="muted small">{o.side}</span></td>
              <td className="small">{ROUTE_SHORT[o.route]} · {accountName(o, routes.data)}</td>
              <td>{o.route === "manual" ? "—" : <ModePill mode={o.mode} />}</td>
              <td>{qtyText(o.quantity)}</td><td>{money(o.limit_price_minor, o.currency)}</td>
              <td>{money(o.amount_minor, o.currency)}</td><td className="muted small">{money(o.planned_minor)}</td>
              <td className="nowrap">
                {o.route === "manual"
                  ? <button type="button" className="link" onClick={() => setRecord(o)}>registrar compra</button>
                  : <button type="button" className="link" onClick={() => setReview(o)}>revisar</button>}{" "}
                <button type="button" className="link" onClick={() => cancel.mutate(o.id)}>descartar</button>
              </td>
            </tr>))}</tbody></table>
      ) : <p className="muted">Nenhum rascunho. Salve um plano do mês no <Link to="/plano">Plano de Ação</Link> e gere as ordens, ou crie uma à mão.</p>}

      <div className="h3-row"><h3>Histórico</h3><span className="small muted">Toda ordem fica registrada, inclusive as recusadas.</span></div>
      {history.length ? (
        <table><thead><tr><th>Quando</th><th>Ativo</th><th>Rota</th><th>Modo</th><th>Estado</th><th>Executado</th><th>Taxas</th><th>Mensagem</th><th /></tr></thead>
          <tbody>{history.map((o) => (
            <tr key={o.id}>
              <td className="small">{fmtDate(o.confirmed_at ?? o.updated_at)}</td>
              <td><b>{o.symbol}</b> <span className="muted small">{o.side}</span></td>
              <td className="small">{ROUTE_SHORT[o.route]}</td>
              <td>{o.route === "manual" ? "—" : <ModePill mode={o.mode} />}</td>
              <td><span className={`pill ${statusClass(o.status)}`}>{STATUS_NAMES[o.status] ?? o.status}</span></td>
              <td className="small">{o.filled_qty ? `${qtyText(o.filled_qty)} × ${money(o.avg_price_minor, o.currency)}` : "—"}</td>
              <td className="small">{money(o.fee_minor, o.currency)}</td>
              <td className="muted small">{o.message}</td>
              <td>{["enviada", "parcial"].includes(o.status) && <button type="button" className="link" onClick={() => cancel.mutate(o.id)}>cancelar</button>}</td>
            </tr>))}</tbody></table>
      ) : <p className="muted">Nenhuma ordem enviada ainda.</p>}
      {cancel.isError && <p className="err">{apiError(cancel.error).message}</p>}

      {review && <ReviewModal order={review} routes={routes.data} settings={settings.data} onClose={() => setReview(null)} />}
      {record && <RecordModal order={record} onClose={() => setRecord(null)} />}
    </>
  );
}
