import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import ActionPlan from "./pages/ActionPlan";
import Ai from "./pages/Ai";
import Config from "./pages/Config";
import Crypto from "./pages/Crypto";
import Email from "./pages/Email";
import Fiis from "./pages/Fiis";
import IrBolsa from "./pages/IrBolsa";
import Learn from "./pages/Learn";
import Markets from "./pages/Markets";
import News from "./pages/News";
import Overview from "./pages/Overview";
import Portfolio from "./pages/Portfolio";
import Projection from "./pages/Projection";
import Taxes from "./pages/Taxes";
import { toggleTheme, useTheme } from "./theme";

type Entry = [to: string, label: string];
const menus: [string, Entry[]][] = [
  ["Mercado", [["/mercado", "Ações, FIIs e ETFs"], ["/fiis", "Nota de FIIs"], ["/cripto", "Cripto"], ["/noticias", "Notícias e vídeos"]]],
  ["Planejar", [["/plano", "Plano de Ação"], ["/projecao", "Projeção 2046"]]],
  ["Impostos", [["/impostos", "Impostos 2027"], ["/ir", "IR da bolsa"]]],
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
  const qc = useQueryClient();
  const theme = useTheme();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ disclaimer: string }>("/health"), refetchInterval: 60_000 });

  // O servidor avisa (SSE) quando um job termina: recarrega os dados sem esperar o intervalo.
  useEffect(() => {
    const es = new EventSource("/api/events");
    es.addEventListener("run", () => qc.invalidateQueries());
    return () => es.close();
  }, [qc]);

  return (
    <>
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
            <NavLink to="/email">E-mail</NavLink>
            <NavLink to="/ia">IA</NavLink>
            <NavLink to="/config">Configurações</NavLink>
          </nav>
          <button type="button" className="icon-btn" onClick={toggleTheme} aria-label={theme === "dark" ? "Usar tema claro" : "Usar tema escuro"}>{theme === "dark" ? "☀" : "☾"}</button>
        </div>
      </header>
      <main>
        {health.isError && <p className="err">API fora do ar. Rode <code>analyzer serve</code> na pasta analyzer.</p>}
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/aprender" element={<Learn />} />
          <Route path="/plano" element={<ActionPlan />} />
          <Route path="/carteira" element={<Portfolio />} />
          <Route path="/projecao" element={<Projection />} />
          <Route path="/mercado" element={<Markets />} />
          <Route path="/fiis" element={<Fiis />} />
          <Route path="/ir" element={<IrBolsa />} />
          <Route path="/cripto" element={<Crypto />} />
          <Route path="/noticias" element={<News />} />
          <Route path="/impostos" element={<Taxes />} />
          <Route path="/email" element={<Email />} />
          <Route path="/ia" element={<Ai />} />
          <Route path="/config" element={<Config />} />
        </Routes>
        <div className="disclaimer">{health.data?.disclaimer ?? "Análise educacional, não é recomendação de investimento."} A plataforma não envia ordens.</div>
      </main>
    </>
  );
}
