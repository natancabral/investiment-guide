import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, brl, num, post, put } from "../api";
import { EXCHANGE_NAMES, useExchangeAccounts } from "../components/Exchanges";
import MoneyInput from "../components/MoneyInput";
import { errorText } from "../components/settings";
import { SkTable } from "../components/Skeleton";

type Mode = "simulacao" | "real";
export interface Plan {
  id: number; account_id: number; exchange: string; account_label: string; symbol: "BTC/BRL" | "ETH/BRL";
  amount_mode: "fixo" | "zona"; base_amount: number; frequency: "diaria" | "semanal" | "mensal";
  day_of_week: number | null; day_of_month: number | null; time_of_day: string; mode: Mode;
  max_per_order: number | null; max_per_month: number | null; catchup_hours: number; active: boolean; next_run_at: string | null;
}
interface Execution {
  id: number; plan_id: number; symbol: string; scheduled_for: string; executed_at: string; mode: Mode; zone: string | null;
  multiplier: number | null; amount_brl: number | null; status: string; filled_qty: number | null; avg_price: number | null;
  message: string | null; ledger_id: number | null;
}

const WEEK = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"];
const STATUS: Record<string, string> = {
  simulada: "simulada", executada: "comprou", enviada: "aguardando", sem_saldo: "sem saldo", bloqueada: "bloqueada",
  pulada: "pulada", erro: "erro",
};
const GOOD = new Set(["simulada", "executada"]);

const when = (p: Pick<Plan, "frequency" | "day_of_week" | "day_of_month" | "time_of_day">) => {
  const h = p.time_of_day.slice(0, 5);
  if (p.frequency === "diaria") return `todo dia às ${h}`;
  if (p.frequency === "semanal") return `toda ${WEEK[p.day_of_week ?? 0]} às ${h}`;
  return `todo dia ${p.day_of_month} às ${h}`;
};

type Draft = Omit<Plan, "id" | "exchange" | "account_label" | "next_run_at" | "base_amount" | "max_per_order" | "max_per_month"> & {
  base_amount: number | ""; max_per_order: number | ""; max_per_month: number | "";
};

const blank = (account_id: number, symbol: Plan["symbol"], base: number | ""): Draft => ({
  account_id, symbol, amount_mode: "fixo", base_amount: base, frequency: "mensal", day_of_week: 0, day_of_month: 5,
  time_of_day: "10:00", mode: "simulacao", max_per_order: "", max_per_month: "", catchup_hours: 48, active: true,
});

function PlanForm({ initial, editing, onDone }: { initial: Draft; editing?: Plan; onDone: () => void }) {
  const accounts = useExchangeAccounts();
  const qc = useQueryClient();
  const [d, setD] = useState<Draft>(initial);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD({ ...d, [k]: v });
  const save = useMutation({
    mutationFn: () => {
      const goingReal = d.mode === "real" && editing?.mode !== "real";
      if (goingReal && !confirm(`Ligar o modo REAL?\n\nA partir de agora o app manda ordens de compra de verdade na ${EXCHANGE_NAMES[accounts.data?.find((a) => a.id === d.account_id)?.exchange ?? ""] ?? "corretora"}:\n` +
        `${d.symbol} · ${d.amount_mode === "zona" ? `base ${brl(+d.base_amount)} × zona (0,5× a 1,5×)` : brl(+d.base_amount)} · ${when(d)}\n` +
        `Teto por ordem: ${d.max_per_order ? brl(+d.max_per_order) : "sem teto"} · teto por mês: ${d.max_per_month ? brl(+d.max_per_month) : "—"}`)) {
        return Promise.reject(new Error("modo real não confirmado"));
      }
      const body = { ...d, max_per_order: d.max_per_order || null, max_per_month: d.max_per_month || null,
        day_of_week: d.frequency === "semanal" ? d.day_of_week : null, day_of_month: d.frequency === "mensal" ? d.day_of_month : null,
        confirm_real: goingReal };
      return editing ? put(`/dca/plans/${editing.id}`, body) : post("/dca/plans", body);
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["dca-plans"] }); onDone(); },
  });
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <h3>{editing ? `Editar plano #${editing.id}` : "Novo plano"}</h3>
      <div className="row">
        <label className="f">Corretora<select value={d.account_id} onChange={(e) => set("account_id", +e.target.value)}>
          {accounts.data?.map((a) => <option key={a.id} value={a.id}>{a.label} ({EXCHANGE_NAMES[a.exchange]})</option>)}</select></label>
        <label className="f">Moeda<select value={d.symbol} onChange={(e) => set("symbol", e.target.value as Plan["symbol"])}>
          <option value="BTC/BRL">Bitcoin (BTC/BRL)</option><option value="ETH/BRL">Ethereum (ETH/BRL)</option></select></label>
        <label className="f">Valor<select value={d.amount_mode} onChange={(e) => set("amount_mode", e.target.value as Draft["amount_mode"])}>
          <option value="fixo">Fixo</option><option value="zona">Base × zona do sinal</option></select></label>
        <label className="f">{d.amount_mode === "zona" ? "Valor-base" : "Valor por compra"}<MoneyInput required value={d.base_amount} onChange={(v) => set("base_amount", v)} /></label>
      </div>
      <div className="row">
        <label className="f">Frequência<select value={d.frequency} onChange={(e) => set("frequency", e.target.value as Draft["frequency"])}>
          <option value="diaria">Diária</option><option value="semanal">Semanal</option><option value="mensal">Mensal</option></select></label>
        {d.frequency === "semanal" && <label className="f">Dia da semana<select value={d.day_of_week ?? 0} onChange={(e) => set("day_of_week", +e.target.value)}>
          {WEEK.map((w, i) => <option key={w} value={i}>{w}</option>)}</select></label>}
        {d.frequency === "mensal" && <label className="f">Dia do mês<input type="number" min={1} max={28} required value={d.day_of_month ?? 5} onChange={(e) => set("day_of_month", +e.target.value)} /></label>}
        <label className="f">Horário (Brasília)<input type="time" required value={d.time_of_day.slice(0, 5)} onChange={(e) => set("time_of_day", e.target.value)} /></label>
        <label className="f">Atraso aceito (h)<input type="number" min={0} max={336} value={d.catchup_hours} onChange={(e) => set("catchup_hours", +e.target.value)} title="Se o app estiver fechado no horário, compra quando abrir dentro deste prazo" /></label>
      </div>
      <div className="row">
        <label className="f">Teto por ordem<MoneyInput value={d.max_per_order} onChange={(v) => set("max_per_order", v)} placeholder="sem teto" /></label>
        <label className="f">Teto por mês{d.mode === "real" && " *"}<MoneyInput required={d.mode === "real"} value={d.max_per_month} onChange={(v) => set("max_per_month", v)} placeholder="sem teto" /></label>
        <label className="f">Modo<select value={d.mode} onChange={(e) => set("mode", e.target.value as Mode)}>
          <option value="simulacao">Simulação (não manda ordem)</option><option value="real">Real (compra de verdade)</option></select></label>
        <label className="f">Ativo<input type="checkbox" checked={d.active} onChange={(e) => set("active", e.target.checked)} /></label>
      </div>
      <p className="muted small">Compra a mercado pelo valor em reais, com o saldo em BRL que já estiver na corretora. Combine com um Pix agendado no seu banco um ou dois dias antes.</p>
      <div className="row">
        <button disabled={save.isPending || d.base_amount === ""}>{save.isPending ? "Salvando…" : "Salvar plano"}</button>
        <button type="button" className="link" onClick={onDone}>cancelar</button>
        {save.isError && errorText(save.error)}
      </div>
    </form>
  );
}

function PlanRow({ p, onEdit }: { p: Plan; onEdit: () => void }) {
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["dca-plans"] }); qc.invalidateQueries({ queryKey: ["dca-executions"] }); };
  const preview = useQuery({ queryKey: ["dca-preview", p.id], queryFn: () => api<any>(`/dca/preview/${p.id}`), staleTime: 60_000 });
  const run = useMutation({
    mutationFn: () => {
      if (p.mode === "real" && !confirm(`Comprar agora, de verdade, ${p.symbol} na ${EXCHANGE_NAMES[p.exchange]}?`)) return Promise.reject(new Error("cancelado"));
      return post(`/dca/plans/${p.id}/run`, { confirm: p.mode === "real" });
    },
    onSuccess: refresh,
  });
  const toggle = useMutation({
    mutationFn: () => put(`/dca/plans/${p.id}`, { ...p, active: !p.active }),
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: () => api(`/dca/plans/${p.id}`, { method: "DELETE" }), onSuccess: refresh });
  const pv = preview.data;
  return (
    <tr className={p.active ? "" : "muted"}>
      <td><b>{p.symbol.split("/")[0]}</b> <span className="muted small">{EXCHANGE_NAMES[p.exchange]}</span></td>
      <td>{p.amount_mode === "zona" ? <>base {brl(p.base_amount)} × zona</> : brl(p.base_amount)}
        {pv && !pv.exchange_error && <div className="small muted">agora: {brl(pv.amount)}{p.amount_mode === "zona" && pv.zone ? ` (${pv.zone}, ${num(pv.multiplier, 1)}×)` : ""}{pv.blocked ? ` · ${pv.message}` : ""}</div>}
        {pv?.exchange_error && <div className="small err">{pv.exchange_error}</div>}</td>
      <td>{when(p)}<div className="small muted">{p.active && p.next_run_at ? `próxima: ${new Date(p.next_run_at).toLocaleString("pt-BR")}` : "desligado"}</div></td>
      <td><span className={`pill ${p.mode === "real" ? "kind-venda" : "kind-desdobramento"}`}>{p.mode === "real" ? "Real" : "Simulação"}</span>
        <div className="small muted">{p.max_per_month ? `teto ${brl(p.max_per_month)}/mês` : "sem teto mensal"}</div></td>
      <td>
        <button type="button" className="link" onClick={() => run.mutate()} disabled={run.isPending}>rodar agora</button>{" "}
        <button type="button" className="link" onClick={() => toggle.mutate()}>{p.active ? "desligar" : "ligar"}</button>{" "}
        <button type="button" className="link" onClick={onEdit}>editar</button>{" "}
        <button type="button" className="link" onClick={() => { if (confirm("Apagar este plano e o histórico dele?")) remove.mutate(); }}>apagar</button>
        {run.isError && <div>{errorText(run.error)}</div>}
      </td>
    </tr>
  );
}

/** Compra recorrente de BTC/ETH pela API da corretora (Ajustes → Corretoras). */
export default function Recurring() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const accounts = useExchangeAccounts();
  const plans = useQuery({ queryKey: ["dca-plans"], queryFn: () => api<Plan[]>("/dca/plans") });
  const exes = useQuery({ queryKey: ["dca-executions"], queryFn: () => api<Execution[]>("/dca/executions?limit=100"), refetchInterval: 60_000 });
  const pause = useQuery({ queryKey: ["dca-pause"], queryFn: () => api<{ paused: boolean }>("/dca/pause") });
  const setPause = useMutation({
    mutationFn: (paused: boolean) => put("/dca/pause", { paused }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["dca-pause"] }); qc.invalidateQueries({ queryKey: ["dca-preview"] }); },
  });
  const fromCrypto = params.get("par") === "ETH" ? "ETH/BRL" : "BTC/BRL";
  const [form, setForm] = useState<{ initial: Draft; editing?: Plan } | null>(null);
  const openNew = () => accounts.data?.[0] && setForm({ initial: blank(accounts.data[0].id, fromCrypto, Number(params.get("base")) || "") });
  const wantsNew = params.get("novo") === "1";
  // vindo da página Cripto ("Automatizar este aporte"): abre o formulário já preenchido
  useEffect(() => { if (wantsNew && accounts.data?.length) openNew(); }, [wantsNew, accounts.data?.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const paused = pause.data?.paused;
  const noAccount = accounts.isSuccess && !accounts.data.length;
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Compra recorrente de cripto</h2>
          <p className="sub">O app compra BTC ou ETH sozinho, no dia e horário do plano, com o saldo em reais da corretora. Todo plano começa em simulação. Não é recomendação: valor, moeda e frequência são escolha sua.</p>
        </div>
        {plans.data?.length ? <button type="button" className={paused ? "" : "danger"} onClick={() => setPause.mutate(!paused)} disabled={setPause.isPending}>
          {paused ? "Retomar compras" : "Pausar todas"}</button> : null}
      </div>
      {paused && <div className="alert" role="status"><span className="alert-icon" aria-hidden="true">⏸</span><div><b>Pausa geral ligada.</b> Nenhum plano compra (nem simula) até você retomar.</div></div>}
      {noAccount && (
        <div className="card">
          <p><b>Primeiro, conecte uma corretora.</b> Crie na Binance ou no Mercado Bitcoin uma chave de API só com leitura e negociação (sem saque) e cole em Ajustes.</p>
          <Link className="btn" to="/config?aba=corretoras">Conectar corretora</Link>
        </div>
      )}
      <div className="card small">
        <b>Como o dinheiro chega lá:</b> agende no seu banco um Pix recorrente para a chave de depósito da corretora, um ou dois dias antes do plano.
        O Open Finance não permite que um app pessoal mova dinheiro nem compre cripto; o Pix agendado faz a parte do dinheiro e este plano faz a compra.
      </div>
      {form ? <PlanForm key={form.editing?.id ?? "novo"} initial={form.initial} editing={form.editing} onDone={() => setForm(null)} />
        : !noAccount && <button type="button" onClick={openNew} disabled={!accounts.data?.length}>Novo plano</button>}
      <h3>Planos</h3>
      {plans.isLoading ? <SkTable head={["Moeda", "Valor", "Quando", "Modo", ""]} rows={2} label="Carregando planos…" />
        : plans.data?.length ? (
          <table><thead><tr><th>Moeda</th><th>Valor</th><th>Quando</th><th>Modo</th><th /></tr></thead>
            <tbody>{plans.data.map((p) => <PlanRow key={p.id} p={p} onEdit={() => setForm({
              editing: p, initial: { ...p, time_of_day: p.time_of_day.slice(0, 5), max_per_order: p.max_per_order ?? "", max_per_month: p.max_per_month ?? "" } })} />)}</tbody></table>
        ) : <p className="muted">Nenhum plano ainda.</p>}
      <h3>Histórico</h3>
      {exes.data?.length ? (
        <table><thead><tr><th>Horário</th><th>Moeda</th><th>Modo</th><th>Status</th><th>Valor</th><th>Quantidade</th><th>Preço</th><th>Detalhe</th></tr></thead>
          <tbody>{exes.data.map((e) => (
            <tr key={e.id}>
              <td>{new Date(e.scheduled_for).toLocaleString("pt-BR")}</td>
              <td>{e.symbol.split("/")[0]}</td>
              <td className="small">{e.mode === "real" ? "real" : "simulação"}</td>
              <td><span className={`pill ${GOOD.has(e.status) ? "kind-compra" : "kind-venda"}`}>{STATUS[e.status] ?? e.status}</span></td>
              <td>{e.amount_brl != null ? brl(e.amount_brl, 2) : "—"}</td>
              <td>{e.filled_qty != null ? num(e.filled_qty, 8) : "—"}</td>
              <td>{e.avg_price != null ? brl(e.avg_price, 2) : "—"}</td>
              <td className="muted small">{e.message}{e.ledger_id && <> · <Link to="/carteira/lancamentos">no livro</Link></>}</td>
            </tr>))}</tbody></table>
      ) : <p className="muted">Nada rodou ainda.</p>}
    </>
  );
}
