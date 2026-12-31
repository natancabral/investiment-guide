import Exchanges from "./Exchanges";
import { BrokerConnections } from "./ExecutionSettings";
import OpenFinanceSettings from "./OpenFinance";
import { KeyField, Section } from "./settings";

const GROUPS = [
  { id: "conexao-b3", label: "B3 e exterior" },
  { id: "conexao-cripto", label: "Binance e Mercado Bitcoin" },
  { id: "conexao-pluggy", label: "Pluggy (Open Finance)" },
] as const;

/** Aba Ajustes → Conexões: num lugar só, as chaves e contas de cada serviço externo (as chaves das IAs ficam na aba IA). */
export default function Integrations() {
  const go = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  return (
    <>
      <div className="row" role="group" aria-label="Ir para">
        {GROUPS.map((g) => <button type="button" key={g.id} className="sec" onClick={() => go(g.id)}>{g.label}</button>)}
      </div>
      <h3 id="conexao-b3">B3 e exterior</h3>
      <div className="sections">
        <Section title="Cotações da B3" hint="Token da brapi.dev, usado para buscar as cotações.">
          <KeyField name="BRAPI_TOKEN" label="Token" site="https://brapi.dev/dashboard" />
        </Section>
        <BrokerConnections />
      </div>
      <h3 id="conexao-cripto">Binance e Mercado Bitcoin</h3>
      <Exchanges />
      <h3 id="conexao-pluggy">Pluggy (Open Finance)</h3>
      <OpenFinanceSettings />
    </>
  );
}
