import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";

/** Job rodando no analyzer (tabela runs), vindo do SSE /api/events. */
export interface RunningJob { service: string; job: string; started_at: string }

const JOB_NAMES: Record<string, string> = {
  collect: "notícias", html_sources: "fontes da web", news_enrich: "análise das notícias", market: "cotações",
  crypto: "cripto", signals: "sinais", digest: "resumo diário", email: "e-mail", fees: "taxas", fixed_income: "ofertas de renda fixa",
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
