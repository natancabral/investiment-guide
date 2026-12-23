import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, brl, num, pct, post } from "../api";
import MoneyInput from "../components/MoneyInput";
import { SkTable } from "../components/Skeleton";
import { Busy } from "../components/Download";
import { EvaluateButton } from "../components/EvaluateModal";

const CLASSES: Record<string, string> = {
  reserva: "Reserva", selic: "Tesouro Selic", ipca: "Tesouro IPCA+", pre: "Prefixado", acoes: "Ações Brasil",
  fiis: "Fundos imobiliários", exterior: "Exterior", cripto: "Cripto", pgbl: "PGBL",
};
const RULES: Record<string, { label: string; kinds: string[]; unit: "pct" | "x" }> = {
  bazin: { label: "DY 12 meses de pelo menos (Bazin)", kinds: ["fii"], unit: "pct" },
  pvp_max: { label: "P/VP de no máximo", kinds: ["fii"], unit: "x" },
  premium_min: { label: "Prêmio sobre a referência de pelo menos", kinds: ["fii"], unit: "pct" },
  real_rate_min: { label: "Juro real de compra de pelo menos", kinds: ["ipca"], unit: "pct" },
  rate_min: { label: "Taxa de compra de pelo menos", kinds: ["pre"], unit: "pct" },
};
const del = (path: string) => api(path, { method: "DELETE" });
const today = () => new Date().toLocaleDateString("sv-SE"); // AAAA-MM-DD no fuso local
const fmt = (unit: "pct" | "x", v: number) => (unit === "pct" ? pct(v, 2) : num(v, 2));

interface Purchase { id: number; date: string; symbol: string; asset_class: string; quantity: number; price: number; fees: number; note: string | null; source: string }
interface Alert { id: number; symbol: string; kind: string; rule: string; threshold: number; active: boolean; last_state: boolean | null; last_value: number | null; last_checked_at: string | null }

export default function Purchases() {
  const qc = useQueryClient();
  const refresh = () => ["purchases", "purchases-summary", "vs-plan", "alerts", "alert-events"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const list = useQuery({ queryKey: ["purchases"], queryFn: () => api<Purchase[]>("/purchases") });
  const summary = useQuery({ queryKey: ["purchases-summary"], queryFn: () => api<any>("/purchases/summary") });
  const vs = useQuery({ queryKey: ["vs-plan"], queryFn: () => api<any>("/purchases/vs-plan") });
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: () => api<Alert[]>("/alerts") });
  const [f, setF] = useState({ date: today(), symbol: "", asset_class: "fiis", quantity: "" as number | "", price: 0, fees: 0, note: "" });
  const add = useMutation({ mutationFn: () => post("/purchases", { ...f, quantity: Number(f.quantity), symbol: f.symbol.trim().toUpperCase().startsWith("TESOURO") ? f.symbol.trim() : f.symbol.trim().toUpperCase(), note: f.note || null }),
    onSuccess: () => { setF({ ...f, symbol: "", quantity: "", price: 0, fees: 0, note: "" }); refresh(); } });
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData(); fd.append("file", file);
      const r = await fetch("/api/purchases/import", { method: "POST", body: fd });
      if (!r.ok) throw new Error(await r.text());
      return r.json() as Promise<{ found: number; added: number }>;
    },
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: (id: number) => del(`/purchases/${id}`), onSuccess: refresh });
  const saveAlert = useMutation({ mutationFn: (a: Partial<Alert>) => post("/alerts", a), onSuccess: refresh });
  const removeAlert = useMutation({ mutationFn: (id: number) => del(`/alerts/${id}`), onSuccess: refresh });
  const check = useMutation({ mutationFn: () => post("/run/alerts"), onSuccess: () => setTimeout(refresh, 4000) });
  const v = vs.data;
  return (
    <>
      <h2>Compras do plano</h2>
      <p className="sub">Registre o que você comprou e compare com o plano do mês salvo no <Link to="/plano">Plano de Ação</Link>. O preço médio usa a mesma conta do IR: custo com taxas ÷ quantidade. Os dados ficam só no seu computador.</p>

      <h3>Planejado × comprado {v && <span className="muted small">(plano salvo em {new Date(v.snapshot.created_at).toLocaleDateString("pt-BR")}, compras desde {v.since.split("-").reverse().join("/")})</span>}</h3>
      {vs.isLoading ? <SkTable cols={4} rows={4} /> : !v ? <p className="muted">Nenhum plano salvo ainda. No Plano de Ação, monte o plano e clique em “Salvar como plano do mês”.</p> : <>
        <div className="stats"><div><span>Planejado no mês</span><b>{brl(v.planned_total)}</b></div><div><span>Comprado</span><b>{brl(v.bought_total)}</b></div><div><span>Falta</span><b className={v.bought_total < v.planned_total ? "negativo" : "positivo"}>{brl(Math.max(v.planned_total - v.bought_total, 0))}</b></div></div>
        <table><thead><tr><th>Classe</th><th>Planejado</th><th>Comprado</th><th>Diferença</th></tr></thead>
          <tbody>{v.by_class.map((c: any) => <tr key={c.asset_class}><td>{CLASSES[c.asset_class] ?? c.asset_class}</td><td className="num">{brl(c.planned)}</td><td className="num">{brl(c.bought)}</td><td className={`num ${c.diff < -1 ? "negativo" : ""}`}>{c.diff > 0 ? "+" : ""}{brl(c.diff)}</td></tr>)}</tbody></table>
        <details><summary>Por ativo</summary>
          <table><thead><tr><th>Ativo</th><th>Planejado</th><th>Comprado</th><th>Diferença</th></tr></thead>
            <tbody>{v.by_asset.map((a: any) => <tr key={a.symbol}><td>{a.name}</td><td className="num">{brl(a.planned)}</td><td className="num">{brl(a.bought)}</td><td className={`num ${a.diff < -1 ? "negativo" : ""}`}>{a.diff > 0 ? "+" : ""}{brl(a.diff)}</td></tr>)}</tbody></table></details>
      </>}

      <h3>Registrar compra</h3>
      <div className="row">
        <label className="f">Data<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label className="f">Ativo (ticker ou nome do título)<input value={f.symbol} placeholder="BTLG11 ou Tesouro IPCA+ 2045" onChange={(e) => setF({ ...f, symbol: e.target.value })} /></label>
        <label className="f">Classe<select value={f.asset_class} onChange={(e) => setF({ ...f, asset_class: e.target.value })}>{Object.entries(CLASSES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label className="f">Quantidade<input type="number" min={0} step="any" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value === "" ? "" : +e.target.value })} /></label>
        <label className="f">Preço unitário (PU no Tesouro)<MoneyInput value={f.price} onChange={(x) => setF({ ...f, price: x || 0 })} /></label>
        <label className="f">Taxas<MoneyInput value={f.fees} onChange={(x) => setF({ ...f, fees: x || 0 })} /></label>
        <label className="f">Nota (ex.: taxa contratada)<input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
      </div>
      <div className="row">
        <button onClick={() => add.mutate()} disabled={add.isPending || !f.symbol.trim() || !Number(f.quantity)}>{add.isPending ? "Salvando…" : "Registrar"}</button>
        <label className="f">…ou importe a nota de negociação da B3 (XLSX) ou CSV date,symbol,side,qty,price[,fees]<input type="file" accept=".xlsx,.xls,.csv" disabled={upload.isPending} onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} /></label>
        {upload.isPending && <span className="syncing" role="status"><Busy>Importando…</Busy></span>}
        {upload.data && <span className="muted">{upload.data.found} compras no arquivo, {upload.data.added} novas.</span>}
        {(add.isError || upload.isError) && <span className="err">{((add.error || upload.error) as Error).message}</span>}
      </div>

      <h3>Preço médio por ativo</h3>
      {summary.isLoading ? <SkTable cols={5} rows={3} /> : !summary.data?.positions.length ? <p className="muted">Nenhuma compra registrada.</p> :
        <table><thead><tr><th>Ativo</th><th>Classe</th><th>Quantidade</th><th>Preço médio</th><th>Investido</th><th>Compras</th></tr></thead>
          <tbody>{summary.data.positions.map((p: any) => <tr key={p.symbol}><td><b>{p.symbol}</b><EvaluateButton symbol={p.symbol} /></td><td>{CLASSES[p.asset_class] ?? p.asset_class}</td><td className="num">{num(p.quantity, p.quantity % 1 ? 2 : 0)}</td><td className="num">{brl(p.average_price, 2)}</td><td className="num">{brl(p.cost, 2)}</td><td className="muted small">{p.count}× · última {p.last.split("-").reverse().join("/")}</td></tr>)}</tbody></table>}

      <details><summary>Todas as compras ({list.data?.length ?? 0})</summary>
        <table><thead><tr><th>Data</th><th>Ativo</th><th>Qtd.</th><th>Preço</th><th>Taxas</th><th>Origem</th><th /></tr></thead>
          <tbody>{(list.data ?? []).map((p) => <tr key={p.id}><td>{p.date.split("-").reverse().join("/")}</td><td>{p.symbol}<EvaluateButton symbol={p.symbol} />{p.note && <div className="muted small">{p.note}</div>}</td><td className="num">{num(p.quantity, p.quantity % 1 ? 2 : 0)}</td><td className="num">{brl(p.price, 2)}</td><td className="num">{brl(p.fees, 2)}</td><td className="muted">{p.source === "b3" ? "nota B3" : "manual"}</td>
            <td><button className="link" onClick={() => remove.mutate(p.id)} aria-label={`Apagar compra de ${p.symbol}`}>apagar</button></td></tr>)}</tbody></table></details>

      <h3>Alertas de preço-teto</h3>
      <p className="muted">Você recebe um aviso na tela Início e por e-mail (se houver conta configurada) quando o critério passa a ser atendido. A conferência roda junto com a atualização do mercado. É um aviso de cálculo, não uma recomendação.</p>
      {!alerts.data?.length ? <p className="muted">Nenhum alerta. Ao salvar o plano do mês, os FIIs da lista ganham alerta de Bazin (6%) e o IPCA+ ganha alerta de juro real.</p> :
        <table><thead><tr><th>Ativo</th><th>Critério</th><th>Valor</th><th>Hoje</th><th>Ativo?</th><th /></tr></thead>
          <tbody>{alerts.data.map((a) => { const r = RULES[a.rule]; return (
            <tr key={a.id}><td><b>{a.symbol}</b><EvaluateButton symbol={a.symbol} /></td><td>{r?.label ?? a.rule}</td>
              <td><input type="number" step={r?.unit === "x" ? 0.01 : 0.1} style={{ width: 90 }} defaultValue={r?.unit === "pct" ? +(a.threshold * 100).toFixed(2) : a.threshold}
                onBlur={(e) => { const t = r?.unit === "pct" ? +e.target.value / 100 : +e.target.value; if (t !== a.threshold) saveAlert.mutate({ symbol: a.symbol, kind: a.kind, rule: a.rule, threshold: t, active: a.active }); }} />{r?.unit === "pct" ? " %" : ""}</td>
              <td className={a.last_state ? "positivo" : "muted"}>{a.last_value != null ? `${fmt(r?.unit ?? "pct", a.last_value)} ${a.last_state ? "✓ atende" : "· ainda não"}` : "não conferido"}</td>
              <td><input type="checkbox" checked={a.active} onChange={(e) => saveAlert.mutate({ symbol: a.symbol, kind: a.kind, rule: a.rule, threshold: a.threshold, active: e.target.checked })} aria-label={`Alerta de ${a.symbol} ativo`} /></td>
              <td><button className="link" onClick={() => removeAlert.mutate(a.id)} aria-label={`Apagar alerta de ${a.symbol}`}>apagar</button></td></tr>); })}</tbody></table>}
      <div className="row"><button onClick={() => check.mutate()} disabled={check.isPending || !alerts.data?.length}>{check.isPending ? "Conferindo…" : "Conferir alertas agora"}</button></div>
    </>
  );
}
