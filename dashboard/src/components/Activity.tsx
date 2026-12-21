import { useIsFetching, useIsMutating, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";

/** Job rodando em algum serviço (analyzer em Python, news-collector em Java…), vindo do SSE /api/events. */
export interface RunningJob { service: string; job: string; started_at: string }

const JOB_NAMES: Record<string, string> = {
  collect: "notícias", html_sources: "fontes da web", news_enrich: "análise das notícias", market: "cotações",
  crypto: "cripto", signals: "sinais", digest: "resumo diário", email: "e-mail", fees: "taxas",
  institution_suggestions: "instituições novas",
};
export const jobName = (job: string) => JOB_NAMES[job] ?? job;

export const RunningContext = createContext<RunningJob[]>([]);
/** Jobs rodando agora nos serviços; `jobs` filtra pelos nomes (ex.: ["fees"]). */
export function useRunning(jobs?: string[]) {
  const all = useContext(RunningContext);
  return jobs ? all.filter((r) => jobs.includes(r.job)) : all;
}

/** Assina o SSE: guarda os jobs em execução e recarrega os dados quando um termina. */
export function useServerEvents() {
  const qc = useQueryClient();
  const [running, setRunning] = useState<RunningJob[]>([]);
  useEffect(() => {
    const es = new EventSource("/api/events");
    es.addEventListener("running", (e) => setRunning(JSON.parse((e as MessageEvent).data)));
    es.addEventListener("run", () => qc.invalidateQueries());
    es.onerror = () => setRunning([]);
    return () => es.close();
  }, [qc]);
  return running;
}

/** Atrasa o "ligado" para pedidos rápidos não piscarem a barra. */
function useDelayed(on: boolean, ms = 250) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!on) { setShown(false); return; }
    const t = setTimeout(() => setShown(true), ms);
    return () => clearTimeout(t);
  }, [on, ms]);
  return shown;
}

/** Barra fina sob o cabeçalho: aparece enquanto o navegador busca dados ou um job roda no servidor. */
export function ActivityBar({ running }: { running: RunningJob[] }) {
  const fetching = useIsFetching() + useIsMutating() > 0;
  return <div className={`activity ${useDelayed(fetching) || running.length > 0 ? "on" : ""}`} aria-hidden="true" />;
}

/** Selo "Atualizando cotações, notícias…" com os jobs em execução nos serviços. */
export function SyncBadge({ running }: { running: RunningJob[] }) {
  if (running.length === 0) return null;
  const names = [...new Set(running.map((r) => jobName(r.job)))];
  const title = running.map((r) => `${jobName(r.job)} (${r.service}) desde ${new Date(r.started_at).toLocaleTimeString("pt-BR")}`).join("\n");
  return (
    <span className="syncing" role="status" title={title}>
      <span className="spin" aria-hidden="true" />
      Atualizando {names.length > 2 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(" e ")}
    </span>
  );
}
