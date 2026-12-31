import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, brl, post } from "../api";
import { errorText, Section } from "./settings";

export interface ExchangeAccount {
  id: number; exchange: "binance" | "mercado"; label: string; verified_at: string | null;
  permissions: { checked?: boolean; trade?: boolean | null; withdraw?: boolean | null; brl?: number };
}

export const EXCHANGE_NAMES: Record<string, string> = { binance: "Binance", mercado: "Mercado Bitcoin" };

const HOWTO: Record<string, { site?: string; steps: string[] }> = {
  binance: {
    site: "https://www.binance.com/pt-BR/my/settings/api-management",
    steps: ["Perfil → Gerenciamento de API → Criar API (chave gerada pelo sistema).",
      "Marque só “Ativar leitura” e “Ativar negociação spot e de margem”.",
      "NÃO marque “Ativar saques”: o app recusa chave com saque liberado.",
      "Se a Binance pedir, restrinja a chave ao IP da sua internet."],
  },
  mercado: {
    steps: ["No site do Mercado Bitcoin, abra a área de chaves de API da sua conta e crie uma nova.",
      "Dê permissão de leitura e negociação. Deixe saque DESLIGADO.",
      "Copie o ID (client id) e o segredo (client secret) e cole aqui.",
      "A API do Mercado Bitcoin não informa se a chave permite saque: confira você mesmo."],
  },
};

export const useExchangeAccounts = () =>
  useQuery({ queryKey: ["exchange-accounts"], queryFn: () => api<ExchangeAccount[]>("/exchange-accounts") });

/** Ajustes → Conexões, parte das corretoras de cripto: chaves de API para a compra recorrente. A chave vai para o cofre do sistema. */
export default function Exchanges() {
  const qc = useQueryClient();
  const accounts = useExchangeAccounts();
  const [form, setForm] = useState({ exchange: "binance" as "binance" | "mercado", label: "", api_key: "", api_secret: "" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["exchange-accounts"] });
  const add = useMutation({
    mutationFn: () => post("/exchange-accounts", { ...form, label: form.label || EXCHANGE_NAMES[form.exchange] }),
    onSuccess: () => { setForm({ ...form, label: "", api_key: "", api_secret: "" }); refresh(); },
  });
  const verify = useMutation({ mutationFn: (id: number) => post(`/exchange-accounts/${id}/verify`), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/exchange-accounts/${id}`, { method: "DELETE" }),
    onSuccess: () => { refresh(); qc.invalidateQueries({ queryKey: ["dca-plans"] }); },
  });
  const howto = HOWTO[form.exchange];
  return (
    <div className="sections">
      <Section title="Contas conectadas" hint={<>Usadas pela <Link to="/cripto/recorrente">compra recorrente de cripto</Link>. A chave e o segredo ficam no cofre de senhas do sistema, não no banco.</>}>
        {accounts.data?.length ? (
          <table><thead><tr><th>Corretora</th><th>Nome</th><th>Saldo BRL</th><th>Permissões</th><th>Conferida</th><th /></tr></thead>
            <tbody>{accounts.data.map((a) => (
              <tr key={a.id}>
                <td>{EXCHANGE_NAMES[a.exchange]}</td><td>{a.label}</td>
                <td>{a.permissions.brl != null ? brl(a.permissions.brl, 2) : "—"}</td>
                <td className="small">{a.permissions.checked
                  ? <>trade {a.permissions.trade ? "sim" : "não"} · saque <b>{a.permissions.withdraw ? "SIM" : "não"}</b></>
                  : <span className="muted">a corretora não informa: crie a chave sem saque</span>}</td>
                <td className="muted small">{a.verified_at ? new Date(a.verified_at).toLocaleString("pt-BR") : "—"}</td>
                <td><button type="button" className="link" onClick={() => verify.mutate(a.id)} disabled={verify.isPending}>conferir</button>{" "}
                  <button type="button" className="link" onClick={() => { if (confirm(`Remover ${a.label}? Os planos de compra dela também saem.`)) remove.mutate(a.id); }}>remover</button></td>
              </tr>))}</tbody></table>
        ) : <p className="muted">Nenhuma corretora conectada.</p>}
        {verify.isError && errorText(verify.error)}
      </Section>
      <Section title="Conectar corretora" hint="Crie uma chave só com leitura e negociação. O dinheiro chega à corretora pelo Pix que você agenda no seu banco; o app só compra com o saldo que já estiver lá.">
        <form className="row" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <label className="f">Corretora
            <select value={form.exchange} onChange={(e) => setForm({ ...form, exchange: e.target.value as "binance" | "mercado" })}>
              <option value="binance">Binance</option><option value="mercado">Mercado Bitcoin</option>
            </select></label>
          <label className="f">Nome (opcional)<input value={form.label} maxLength={60} placeholder={EXCHANGE_NAMES[form.exchange]} onChange={(e) => setForm({ ...form, label: e.target.value })} /></label>
          <label className="f">{form.exchange === "mercado" ? "ID da chave" : "API Key"}<input required autoComplete="off" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} /></label>
          <label className="f">{form.exchange === "mercado" ? "Segredo" : "Secret Key"}<input required type="password" autoComplete="off" value={form.api_secret} onChange={(e) => setForm({ ...form, api_secret: e.target.value })} /></label>
          <button disabled={add.isPending}>{add.isPending ? "Conferindo…" : "Conectar e conferir"}</button>
        </form>
        {add.isError && errorText(add.error)}
        <ol className="small">{howto.steps.map((s) => <li key={s}>{s}</li>)}</ol>
        {howto.site && <p className="small"><a href={howto.site} target="_blank" rel="noreferrer">Abrir a página de chaves de API da {EXCHANGE_NAMES[form.exchange]} ↗</a></p>}
      </Section>
    </div>
  );
}
