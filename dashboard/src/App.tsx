import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import { locate, SECTIONS, SETTINGS } from "./menu";
import { RunningContext, SyncBadge, useServerEvents } from "./components/Activity";
import { Glyph } from "./components/Icons";
import TickerStrip from "./components/TickerStrip";
import ActionPlan from "./pages/ActionPlan";
import Config from "./pages/Config";
import Crypto from "./pages/Crypto";
import Evaluate from "./pages/Evaluate";
import Fiis from "./pages/Fiis";
import Banks from "./pages/Banks";
import Income from "./pages/Income";
import IrBolsa from "./pages/IrBolsa";
import Irpf from "./pages/Irpf";
import FixedIncome from "./pages/FixedIncome";
import Habits from "./pages/Habits";
import Learn from "./pages/Learn";
import Ledger from "./pages/Ledger";
import Markets from "./pages/Markets";
import News from "./pages/News";
import Orders from "./pages/Orders";
import Overview from "./pages/Overview";
import Portfolio from "./pages/Portfolio";
import Projection from "./pages/Projection";
import Purchases from "./pages/Purchases";
import Recurring from "./pages/Recurring";
import Taxes from "./pages/Taxes";
import Videos from "./pages/Videos";
import { toggleTheme, useTheme } from "./theme";

/** Barra lateral: uma entrada por seção, Ajustes e o tema embaixo. */
function Rail() {
  const { pathname, search } = useLocation();
  const here = locate(pathname, search);
  const theme = useTheme();
  return (
    <aside className="rail">
      <Link className="rail-logo" to="/" aria-label="Investiment Guide: Início">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 17l6-6 4 4 8-9" /><path d="M15 6h6v6" /></svg>
      </Link>
      <nav aria-label="Seções">
        {SECTIONS.map((s) => {
          const on = here?.section.id === s.id;
          return (
            <Link key={s.id} to={s.tabs[0][0]} className={on ? "active" : undefined} aria-current={on ? "page" : undefined}>
              <span className="rail-ico"><Glyph name={s.icon} /></span>{s.label}
            </Link>
          );
        })}
      </nav>
      <div className="rail-foot">
        <NavLink to={SETTINGS[0]} title={SETTINGS[1]}><span className="rail-ico"><Glyph name="settings" /></span>{SETTINGS[1]}</NavLink>
        <button type="button" className="rail-theme" onClick={toggleTheme} aria-label={theme === "dark" ? "Usar tema claro" : "Usar tema escuro"}>
          <Glyph name={theme === "dark" ? "sun" : "moon"} />
        </button>
      </div>
    </aside>
  );
}

/** Topo: nome da seção e as abas dela. */
function TopBar({ running }: { running: ReturnType<typeof useServerEvents> }) {
  const { pathname, search } = useLocation();
  const here = locate(pathname, search);
  const title = here?.section.label ?? (pathname.startsWith("/config") ? SETTINGS[1] : "");
  return (
    <header className="top">
      <h1 className="page-title">{title}</h1>
      {here && here.section.tabs.length > 1 && (
        <nav className="seg" aria-label={`Abas de ${here.section.label}`}>
          {here.section.tabs.map(([to, label]) => (
            <Link key={to} to={to} className={to === here.tab ? "on" : undefined} aria-current={to === here.tab ? "page" : undefined}>{label}</Link>
          ))}
        </nav>
      )}
      <SyncBadge running={running} />
    </header>
  );
}

export default function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ disclaimer: string }>("/health"), refetchInterval: 60_000 });
  // A IA é opcional para abrir o app, mas sem nenhuma disponível boa parte do guia não funciona direito.
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<Record<string, unknown>>("/llm/status"), refetchInterval: 300_000 });
  const noAi = llm.isSuccess && !Object.values(llm.data).some((v) => typeof v === "object" && v !== null && (v as { available?: boolean }).available);
  // O servidor avisa (SSE) quais jobs rodam e quando terminam: recarrega os dados sem esperar o intervalo.
  const running = useServerEvents();

  return (
    <RunningContext.Provider value={running}>
      <div className="shell">
        <Rail />
        <div className="main-col">
          <TopBar running={running} />
          <TickerStrip />
          <main>
            {health.isError && <p className="err">API fora do ar. Rode <code>analyzer serve</code> na pasta analyzer.</p>}
            {noAi && (
              <div className="card warn">
                <b>IA ainda não disponível.</b> Todo o resto funciona; resumos e análise de notícias entram assim que houver uma IA.
                {" "}No app instalado, a IA local é instalada sozinha em segundo plano. Quem preferir a nuvem salva uma chave do Claude, da OpenAI ou do OpenRouter em <Link to="/config">Ajustes → IA</Link>.
              </div>
            )}
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/habitos" element={<Habits />} />
              <Route path="/aprender" element={<Learn />} />
              <Route path="/plano" element={<ActionPlan />} />
              <Route path="/ordens" element={<Orders />} />
              <Route path="/carteira" element={<Portfolio />} />
              <Route path="/carteira/lancamentos" element={<Ledger />} />
              <Route path="/carteira/proventos" element={<Income />} />
              <Route path="/projecao" element={<Projection />} />
              <Route path="/compras" element={<Purchases />} />
              <Route path="/mercado" element={<Markets />} />
              <Route path="/fiis" element={<Fiis />} />
              <Route path="/ir" element={<IrBolsa />} />
              <Route path="/irpf" element={<Irpf />} />
              <Route path="/cripto" element={<Crypto />} />
              <Route path="/cripto/recorrente" element={<Recurring />} />
              <Route path="/noticias" element={<News />} />
              <Route path="/videos" element={<Videos />} />
              <Route path="/impostos" element={<Taxes />} />
              <Route path="/avaliar" element={<Evaluate />} />
              <Route path="/renda-fixa" element={<FixedIncome />} />
              <Route path="/instituicoes" element={<Banks />} />
              <Route path="/email" element={<Navigate to="/config?aba=email" replace />} />
              <Route path="/ia" element={<Navigate to="/config?aba=ia" replace />} />
              <Route path="/config" element={<Config />} />
            </Routes>
            <div className="disclaimer">{health.data?.disclaimer ?? "Análise educacional, não é recomendação de investimento."} A plataforma só envia ordens nas compras recorrentes de cripto que você ligar no modo real.</div>
          </main>
        </div>
      </div>
    </RunningContext.Provider>
  );
}
