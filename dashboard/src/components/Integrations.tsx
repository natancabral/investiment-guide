import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { IbkrService, Mt5Service, useBrokerConnections } from "./Brokers";
import ExchangeService, { useExchangeAccounts } from "./Exchanges";
import OpenFinanceSettings, { useOpenFinanceStatus } from "./OpenFinance";
import { KeyField, useSecrets } from "./settings";

const count = (n: number, one: string, many: string) => (n ? `${n} ${n === 1 ? one : many}` : null);

/** Um serviço externo: a linha fechada diz o que é e se está conectado; aberta, mostra como conectar. */
function Service({ name, what, status, children }: { name: string; what: string; status: string | null; children: ReactNode }) {
  return (
    <details className="service">
      <summary>
        <span className="service-name"><b>{name}</b><span className="muted small">{what}</span></span>
        <span className={`pill ${status ? "ok" : "neutro"}`}>{status ?? "não conectado"}</span>
      </summary>
      <div className="service-body">{children}</div>
    </details>
  );
}

/** Aba Ajustes → Conexões: os serviços externos agrupados pelo que fazem. As chaves das IAs ficam na aba IA. */
export default function Integrations() {
  const secrets = useSecrets().data;
  const exchanges = useExchangeAccounts().data ?? [];
  const brokers = useBrokerConnections().data ?? [];
  const pluggy = useOpenFinanceStatus().data;
  const ex = (k: string) => count(exchanges.filter((a) => a.exchange === k).length, "conta", "contas");
  const br = (k: string) => count(brokers.filter((c) => c.kind === k).length, "conta", "contas");
  return (
    <div className="services">
      <p className="sub">Cada serviço é independente: conecte só o que você usa. Clique num deles para ver o passo a passo.</p>

      <h3>Cotações</h3>
      <p className="muted small">De onde o app busca os preços da B3.</p>
      <Service name="brapi" what="Cotações de ações, FIIs e ETFs da B3" status={secrets?.BRAPI_TOKEN?.configured ? "conectado" : null}>
        <div className="howto">
          <b>Como pegar o token</b>
          <ol><li>Crie uma conta grátis na brapi.dev.</li><li>No painel, copie o seu token e cole abaixo.</li></ol>
          <a href="https://brapi.dev/dashboard" target="_blank" rel="noreferrer">Abrir o painel da brapi ↗</a>
        </div>
        <KeyField name="BRAPI_TOKEN" label="Token" />
      </Service>

      <h3>Corretoras, para enviar ordens</h3>
      <p className="muted small">O app compra e vende por elas. Nada sai de verdade enquanto o envio real estiver desligado em <Link to="/config?aba=ordens">Ajustes › Ordens</Link>.</p>
      <Service name="Binance" what="Cripto, por chave de API" status={ex("binance")}><ExchangeService exchange="binance" /></Service>
      <Service name="Mercado Bitcoin" what="Cripto, por chave de API" status={ex("mercado")}><ExchangeService exchange="mercado" /></Service>
      <Service name="MetaTrader 5" what="Ações e FIIs da B3, pela sua corretora brasileira" status={br("mt5")}><Mt5Service /></Service>
      <Service name="Interactive Brokers" what="Ações e ETFs do exterior, em dólar" status={br("ibkr")}><IbkrService /></Service>

      <h3>Open Finance, só leitura</h3>
      <p className="muted small">Lê os investimentos que você já tem em bancos e corretoras e soma na Carteira. Não envia ordens.</p>
      <Service name="Pluggy" what="Lê saldos e investimentos dos seus bancos"
        status={count(pluggy?.items.length ?? 0, "banco", "bancos") ?? (pluggy?.configured ? "chaves salvas" : null)}>
        <OpenFinanceSettings />
      </Service>
    </div>
  );
}
