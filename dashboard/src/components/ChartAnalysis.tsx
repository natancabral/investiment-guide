import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "../api";

type Analysis = {
  verdict: "favoravel" | "neutro" | "desfavoravel";
  title: string; model: string; chart: string; agree: boolean;
  pros: string[]; cons: string[]; summary: string;
  zone: string | null; provider: string; model_name: string; created_at: string;
  features: { tendencia: string; data: string };
};
type Reply = { analysis: Analysis | null; disclaimer: string };

const VERDICT: Record<Analysis["verdict"], [string, string]> = {
  favoravel: ["Favorável para aportes graduais", "positivo"],
  neutro: ["Neutro: sem pressa", "neutro"],
  desfavoravel: ["Desfavorável: melhor esperar", "negativo"],
};

/** Abaixo do gráfico: a IA principal (fila do Plano de Ação) compara o modelo da plataforma com o desenho do preço.
 * A leitura fica guardada até chegar candle ou sinal novo; pedir de novo chama a IA outra vez. */
export default function ChartAnalysis({ symbol }: { symbol: string }) {
  const qc = useQueryClient();
  const key = ["chart-analysis", symbol];
  const saved = useQuery({ queryKey: key, queryFn: () => api<Reply>(`/chart-analysis/${symbol}`) });
  const run = useMutation({
    mutationFn: () => post<Reply>(`/chart-analysis/${symbol}`),
    onSuccess: (data) => qc.setQueryData(key, data),
  });
  const a = saved.data?.analysis;
  const busy = run.isPending;

  return (
    <section className="card ai-read" aria-label={`Leitura da IA para ${symbol}`} aria-busy={busy}>
      <div className="card-head">
        <div>
          <span className="label">Leitura da IA · {symbol}</span>
          {a && <p className="ai-title"><span className={`pill ${VERDICT[a.verdict][1]}`}>{VERDICT[a.verdict][0]}</span> {a.title}</p>}
          {!a && !busy && <p className="muted small">A IA principal compara o que o modelo diz (barato, neutro ou caro) com o desenho do gráfico: tendência, médias, suporte e resistência.</p>}
        </div>
        <button type="button" className={a ? "sec" : undefined} disabled={busy || saved.isLoading} onClick={() => run.mutate()}>
          {busy ? <><span className="spin" aria-hidden="true" /> Analisando…</> : a ? "Analisar de novo" : "Analisar com IA"}
        </button>
      </div>
      {busy && <p className="muted small">A IA está lendo o gráfico. Com modelo local isso pode levar meio minuto.</p>}
      {run.isError && <p className="err small" role="alert">{(run.error as Error).message}</p>}
      {a && (
        <div className={busy ? "refreshing" : undefined}>
          <div className="ai-compare">
            <div><h5>O modelo</h5><p>{a.model}</p></div>
            <div><h5>O desenho do gráfico <span className="muted">· tendência de {a.features.tendencia}</span></h5><p>{a.chart}</p></div>
          </div>
          <p className={`ai-agree ${a.agree ? "positivo" : "negativo"}`}>{a.agree ? "O gráfico confirma o modelo." : "O gráfico não confirma o modelo."}</p>
          {(a.pros.length > 0 || a.cons.length > 0) && (
            <div className="ai-compare">
              <div><h5>A favor</h5><ul>{a.pros.map((p) => <li key={p}>{p}</li>)}</ul></div>
              <div><h5>Contra</h5><ul>{a.cons.map((p) => <li key={p}>{p}</li>)}</ul></div>
            </div>
          )}
          {a.summary && <p className="ai-summary">{a.summary}</p>}
          <p className="muted small">Feita por {a.provider} · {a.model_name} em {new Date(a.created_at).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}, com o fechamento de {a.features.data}. {saved.data?.disclaimer}</p>
        </div>
      )}
    </section>
  );
}
