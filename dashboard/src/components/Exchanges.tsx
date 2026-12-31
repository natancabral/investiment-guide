import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, brl, post } from "../api";
import { errorText } from "./settings";

export interface ExchangeAccount {
  id: number; exchange: "binance" | "mercado"; label: string; verified_at: string | null;
  permissions: { checked?: boolean; trade?: boolean | null; withdraw?: boolean | null; brl?: number };
}

export const EXCHANGE_NAMES: Record<string, string> = { binance: "Binance", mercado: "Mercado Bitcoin" };

type Exchange = "binance" | "mercado";

const HOWTO: Record<Exchange, { site: string; siteLabel: string; steps: ReactNode[] }> = {
  binance: {
    site: "https://www.binance.com/pt-BR/my/settings/api-management", siteLabel: "Abrir Gerenciamento de API da Binance",
    steps: ["Na Binance: Perfil → Gerenciamento de API → Criar API (chave gerada pelo sistema).",
      <>Marque só <b>Ativar leitura</b> e <b>Ativar negociação spot e de margem</b>.</>,
      <><b>Não</b> marque “Ativar saques”: o app recusa chave com saque liberado.</>,
      "Copie a API Key e a Secret Key e cole abaixo."],
  },
  mercado: {
    site: "https://www.mercadobitcoin.com.br/", siteLabel: "Abrir o Mercado Bitcoin",
    steps: ["Entre na sua conta do Mercado Bitcoin e abra a área de chaves de API.",
      <>Crie uma chave com leitura e negociação. Deixe o <b>saque desligado</b>.</>,
      "Copie o ID da chave (client id) e o segredo (client secret) e cole abaixo.",
      "O Mercado Bitcoin não informa se a chave permite saque: confira você mesmo."],
  },
};

export const useExchangeAccounts = () =>
  useQuery({ queryKey: ["exchange-accounts"], queryFn: () => api<ExchangeAccount[]>("/exchange-accounts") });

/** Ajustes → Conexões, cartão de uma corretora de cripto: contas, passo a passo e o formulário. A chave vai para o cofre do sistema. */
export default function ExchangeService({ exchange }: { exchange: Exchange }) {
  const qc = useQueryClient();
  const accounts = useExchangeAccounts();
  const mine = accounts.data?.filter((a) => a.exchange === exchange) ?? [];
  const name = EXCHANGE_NAMES[exchange];
  const [form, setForm] = useState({ label: "", api_key: "", api_secret: "" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["exchange-accounts"] });
  const add = useMutation({
    mutationFn: () => post("/exchange-accounts", { ...form, exchange, label: form.label || name }),
    onSuccess: () => { setForm({ label: "", api_key: "", api_secret: "" }); refresh(); },
  });
  const verify = useMutation({ mutationFn: (id: number) => post(`/exchange-accounts/${id}/verify`), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/exchange-accounts/${id}`, { method: "DELETE" }),
    onSuccess: () => { refresh(); qc.invalidateQueries({ queryKey: ["dca-plans"] }); },
  });
  const howto = HOWTO[exchange];
  return (<>
    {mine.length > 0 && (
      <table><thead><tr><th>Nome</th><th>Saldo BRL</th><th>Permissões</th><th>Conferida</th><th /></tr></thead>
        <tbody>{mine.map((a) => (
          <tr key={a.id}>
            <td>{a.label}</td>
            <td>{a.permissions.brl != null ? brl(a.permissions.brl, 2) : "—"}</td>
            <td className="small">{a.permissions.checked
              ? <>negociar {a.permissions.trade ? "sim" : "não"} · saque <b>{a.permissions.withdraw ? "SIM" : "não"}</b></>
              : <span className="muted">a corretora não informa</span>}</td>
            <td className="muted small">{a.verified_at ? new Date(a.verified_at).toLocaleString("pt-BR") : "—"}</td>
            <td className="actions-cell"><button type="button" className="link" onClick={() => verify.mutate(a.id)} disabled={verify.isPending}>conferir</button>{" "}
              <button type="button" className="link" onClick={() => { if (confirm(`Remover ${a.label}? Os planos de compra dela também saem.`)) remove.mutate(a.id); }}>remover</button></td>
          </tr>))}</tbody></table>
    )}
    {verify.isError && errorText(verify.error)}
    <div className="howto">
      <b>Como pegar a chave</b>
      <ol>{howto.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
      <a href={howto.site} target="_blank" rel="noreferrer">{howto.siteLabel} ↗</a>
    </div>
    <form className="form-grid" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
      <label className="f">{exchange === "mercado" ? "ID da chave" : "API Key"}<input required autoComplete="off" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} /></label>
      <label className="f">{exchange === "mercado" ? "Segredo" : "Secret Key"}<input required type="password" autoComplete="off" value={form.api_secret} onChange={(e) => setForm({ ...form, api_secret: e.target.value })} /></label>
      <label className="f">Apelido (opcional)<input value={form.label} maxLength={60} placeholder={name} onChange={(e) => setForm({ ...form, label: e.target.value })} /></label>
      <div className="actions">
        {add.isError ? errorText(add.error) : <span className="muted small">A chave fica no cofre de senhas do sistema. Usada pela <Link to="/cripto/recorrente">compra recorrente</Link>.</span>}
        <button disabled={add.isPending}>{add.isPending ? "Conferindo…" : "Salvar e conferir"}</button>
      </div>
    </form>
  </>);
}
