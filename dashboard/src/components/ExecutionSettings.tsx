import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, put } from "../api";
import { apiError, type Currency, type ExecSettings, minorText, money, type Route, ROUTE_NAMES, type Routes, toMinor } from "../orders";
import { errorText, Section } from "./settings";

const REAL: Route[] = ["cripto", "mt5", "ibkr"];

function Limits({ s }: { s: ExecSettings }) {
  const qc = useQueryClient();
  const [lim, setLim] = useState(() => Object.fromEntries((["BRL", "USD"] as Currency[]).map((c) =>
    [c, { order: minorText(s.limits[c]?.order), day: minorText(s.limits[c]?.day) }])) as Record<Currency, { order: string; day: string }>);
  const [allowed, setAllowed] = useState(s.allowed_symbols.join(", "));
  const [real, setReal] = useState<Route[]>(s.real_routes);
  useEffect(() => setReal(s.real_routes), [s.real_routes]);
  const save = useMutation({
    mutationFn: (confirm_real: boolean) => put("/execution/settings", {
      ...s, confirm_real, real_routes: real, allowed_symbols: allowed.split(/[\s,;]+/).filter(Boolean),
      limits: Object.fromEntries(Object.entries(lim).map(([c, v]) => [c, { order: toMinor(v.order), day: toMinor(v.day) }])),
    }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["execution-settings"] }),
  });
  const turningOn = real.filter((r) => !s.real_routes.includes(r));
  const submit = () => {
    if (turningOn.length && !confirm(`Ligar o envio REAL em ${turningOn.map((r) => ROUTE_NAMES[r]).join(", ")}?\n\nA partir daí, cada ordem confirmada na tela Ordens vai para a corretora com o seu dinheiro.`)) return;
    save.mutate(turningOn.length > 0);
  };
  const invalid = Object.values(lim).some((v) => !toMinor(v.order) || !toMinor(v.day));
  return (<>
    <Section title="Envio real" hint="Desligado, a rota só simula: calcula pela cotação de agora e não fala com a corretora. A pausa geral da compra recorrente também barra as ordens reais.">
      {REAL.map((r) => (
        <label key={r} className="row"><input type="checkbox" checked={real.includes(r)} onChange={(e) => setReal(e.target.checked ? [...real, r] : real.filter((x) => x !== r))} /> {ROUTE_NAMES[r]}</label>
      ))}
    </Section>
    <Section title="Tetos" hint="Valem para cada ordem e para a soma das ordens reais do dia (horário de Brasília), por moeda.">
      {(["BRL", "USD"] as Currency[]).map((c) => (
        <div className="row" key={c}>
          <label className="f">Por ordem ({c === "BRL" ? "R$" : "US$"})<input inputMode="decimal" value={lim[c].order} onChange={(e) => setLim({ ...lim, [c]: { ...lim[c], order: e.target.value } })} /></label>
          <label className="f">Por dia ({c === "BRL" ? "R$" : "US$"})<input inputMode="decimal" value={lim[c].day} onChange={(e) => setLim({ ...lim, [c]: { ...lim[c], day: e.target.value } })} /></label>
        </div>
      ))}
    </Section>
    <Section title="Ativos permitidos" hint="Vazio: qualquer ativo. Preenchido: só estes (ex.: BOVA11, ITUB4, BTC/BRL, VT).">
      <input value={allowed} onChange={(e) => setAllowed(e.target.value)} placeholder="todos" style={{ width: "100%" }} />
    </Section>
    <Section title="Salvar">
      <button type="button" onClick={submit} disabled={save.isPending || invalid}>Salvar limites e rotas</button>
      {save.isError && <span className="err"> {apiError(save.error).message}</span>}
      {save.isSuccess && <span className="muted"> Salvo. Hoje: {money(s.limits.BRL.order)} por ordem.</span>}
    </Section>
  </>);
}

function DepositKeys({ s, routes }: { s: ExecSettings; routes?: Routes }) {
  const qc = useQueryClient();
  const [dep, setDep] = useState(s.deposit);
  const save = useMutation({ mutationFn: () => put("/execution/settings", { ...s, deposit: dep, confirm_real: false }), onSuccess: () => qc.invalidateQueries({ queryKey: ["execution-settings"] }) });
  const accounts = [...(routes?.cripto ?? []).map((a) => ({ key: `cripto:${a.id}`, label: a.label })), ...(routes?.mt5 ?? []).map((a) => ({ key: `mt5:${a.id}`, label: a.label }))];
  const set = (k: string, field: string, v: string) => setDep({ ...dep, [k]: { ...dep[k], [field]: v } });
  return (
    <Section title="Pix de depósito" hint="Quando falta saldo, a tela de Ordens monta um Pix copia e cola com o valor que falta. Use a chave Pix que a própria corretora mostra para depósito. O pagamento é feito e aprovado por você no app do banco.">
      {accounts.length ? (<>
        {accounts.map((a) => (
          <div className="row" key={a.key}>
            <b style={{ minWidth: 140 }}>{a.label}</b>
            <label className="f">Chave Pix<input value={dep[a.key]?.pix_key ?? ""} maxLength={77} onChange={(e) => set(a.key, "pix_key", e.target.value)} /></label>
            <label className="f">Nome do recebedor<input value={dep[a.key]?.name ?? ""} maxLength={25} onChange={(e) => set(a.key, "name", e.target.value)} /></label>
            <label className="f">Cidade<input value={dep[a.key]?.city ?? ""} maxLength={15} onChange={(e) => set(a.key, "city", e.target.value)} /></label>
          </div>
        ))}
        <button type="button" onClick={() => save.mutate()} disabled={save.isPending}>Salvar chaves Pix</button>
        {save.isError && errorText(save.error)}
      </>) : <p className="muted">Conecte uma corretora primeiro.</p>}
    </Section>
  );
}

/** Aba Ajustes → Ordens: envio real por rota, tetos, ativos permitidos e Pix de depósito. As contas ficam em Conexões. */
export default function ExecutionSettings() {
  const s = useQuery({ queryKey: ["execution-settings"], queryFn: () => api<ExecSettings>("/execution/settings") });
  const routes = useQuery({ queryKey: ["execution-routes"], queryFn: () => api<Routes>("/execution/routes") });
  if (!s.data) return <p className="muted">Carregando…</p>;
  return (
    <div className="sections">
      <p className="muted small">As contas das corretoras (Binance, Mercado Bitcoin, MetaTrader 5 e IBKR) ficam em <Link to="/config?aba=conexoes">Ajustes → Conexões</Link>.</p>
      <Limits key={JSON.stringify(s.data.limits)} s={s.data} />
      <DepositKeys key={JSON.stringify(s.data.deposit) + (routes.data ? "r" : "")} s={s.data} routes={routes.data} />
    </div>
  );
}
