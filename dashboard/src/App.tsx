import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import { RunningContext, SyncBadge, useServerEvents } from "./components/Activity";
import ActionPlan from "./pages/ActionPlan";
import Config from "./pages/Config";
import Crypto from "./pages/Crypto";
import Evaluate from "./pages/Evaluate";
import Fiis from "./pages/Fiis";
import Banks from "./pages/Banks";
import IrBolsa from "./pages/IrBolsa";
import FixedIncome from "./pages/FixedIncome";
import Learn from "./pages/Learn";
import Markets from "./pages/Markets";
import News from "./pages/News";
import Overview from "./pages/Overview";
import Portfolio from "./pages/Portfolio";
import Projection from "./pages/Projection";
import Purchases from "./pages/Purchases";
import Taxes from "./pages/Taxes";
import Videos from "./pages/Videos";
import { toggleTheme, useTheme } from "./theme";

type Entry = [to: string, label: string];
const menus: [string, Entry[]][] = [
  ["Mercado", [["/mercado", "Ações, FIIs e ETFs"], ["/fiis", "Nota de FIIs"], ["/cripto", "Cripto"], ["/noticias", "Notícias e vídeos"], ["/videos", "Vídeos transcritos"]]],
  ["Planejar", [["/plano", "Plano de Ação"], ["/compras", "Compras e alertas"], ["/avaliar", "Avaliar ações"], ["/renda-fixa", "Renda fixa: ofertas"], ["/instituicoes", "Bancos e corretoras"], ["/projecao", "Projeção 2046"], ["/impostos", "Impostos 2027"], ["/ir", "IR da bolsa"]]],
];

function Menu({ label, items }: { label: string; items: Entry[] }) {
  const { pathname } = useLocation();
  // Tirar o foco ao escolher fecha o menu aberto por teclado ou toque.
  const close = () => (document.activeElement as HTMLElement | null)?.blur();
  return (
    <div className="menu">
      <button type="button" className={items.some(([to]) => to === pathname) ? "active" : ""} aria-haspopup="true"
        onClick={(e) => e.currentTarget.focus()}>{label}</button>
      <div className="drop">{items.map(([to, text]) => <NavLink key={to} to={to} onClick={close}>{text}</NavLink>)}</div>
    </div>
  );
}

export default function App() {
  const theme = useTheme();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ disclaimer: string }>("/health"), refetchInterval: 60_000 });
  // A IA é opcional para abrir o app, mas sem nenhuma disponível boa parte do guia não funciona direito.
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<Record<string, unknown>>("/llm/status"), refetchInterval: 300_000 });
  const noAi = llm.isSuccess && !Object.values(llm.data).some((v) => typeof v === "object" && v !== null && (v as { available?: boolean }).available);
  // O servidor avisa (SSE) quais jobs rodam e quando terminam: recarrega os dados sem esperar o intervalo.
  const running = useServerEvents();

  return (
    <RunningContext.Provider value={running}>
      <header className="top">
        <div className="top-in">
          <Link className="logo" to="/">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 17l6-6 4 4 8-9" /><path d="M15 6h6v6" /></svg>
            Investiment Guide
          </Link>
          <nav>
            <NavLink to="/" end>Início</NavLink>
            <NavLink to="/aprender">Para iniciantes</NavLink>
            {menus.map(([label, items]) => <Menu key={label} label={label} items={items} />)}
            <NavLink to="/carteira">Carteira</NavLink>
            <NavLink to="/config">Configurações</NavLink>
          </nav>
          <SyncBadge running={running} />
          <button type="button" className="icon-btn" onClick={toggleTheme} aria-label={theme === "dark" ? "Usar tema claro" : "Usar tema escuro"}>{theme === "dark" ? "☀" : "☾"}</button>
        </div>
      </header>
      <main>
        {health.isError && <p className="err">API fora do ar. Rode <code>analyzer serve</code> na pasta analyzer.</p>}
        {noAi && (
          <div className="card warn">
            <b>Nenhuma IA configurada.</b> O guia abre, mas não vai funcionar direito: resumos, análise de notícias, vídeos e o plano com IA ficam de fora.
            {" "}Instale o Ollama ou salve uma chave do Claude, da OpenAI ou do OpenRouter em <Link to="/config">Configurações → IA</Link>.
          </div>
        )}
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/aprender" element={<Learn />} />
          <Route path="/plano" element={<ActionPlan />} />
          <Route path="/carteira" element={<Portfolio />} />
          <Route path="/projecao" element={<Projection />} />
          <Route path="/compras" element={<Purchases />} />
          <Route path="/mercado" element={<Markets />} />
          <Route path="/fiis" element={<Fiis />} />
          <Route path="/ir" element={<IrBolsa />} />
          <Route path="/cripto" element={<Crypto />} />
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
        <div className="disclaimer">{health.data?.disclaimer ?? "Análise educacional, não é recomendação de investimento."} A plataforma não envia ordens.</div>
      </main>
    </RunningContext.Provider>
  );
}
