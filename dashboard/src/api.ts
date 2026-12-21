export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, init);
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json() as Promise<T>;
}

export const post = <T,>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });

export const put = <T,>(path: string, body: unknown) =>
  api<T>(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const brl = (v: number, digits = 0) =>
  v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: digits, minimumFractionDigits: digits });
export const pct = (v: number, digits = 1) => `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: digits, minimumFractionDigits: digits })}%`;
export const num = (v: number, digits = 2) => v.toLocaleString("pt-BR", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const CLASS_NAMES: Record<string, string> = { acao: "Ação", fii: "FII", etf: "ETF", cripto: "Cripto" };

export interface Signal {
  symbol: string; asset_class: string; zone: "barato" | "neutro" | "caro"; score: number;
  explanation: string; dca_hint: string | null; created_at: string; indicators: Record<string, any>;
  backtest: null | { meses: number; zonas: Record<string, number>; melhora_custo_medio: number;
    dca_fixo: { multiplo: number; custo_medio: number }; dca_por_zona: { multiplo: number; custo_medio: number } };
}
export interface NewsItem {
  id: number; kind: string; title: string; url: string; published_at: string | null; collected_at: string; status: string;
  source: string; source_slug: string; category: string; preferred: boolean; summary: string | null;
  sentiment: number | null; sentiment_label: string | null; finbert_label: string | null; tickers: string[]; thesis: string | null;
  horizon: string | null; provider: string | null; model: string | null; has_transcript?: boolean;
}
export interface RunRow { id: number; service: string; job: string; started_at: string; finished_at: string | null; status: string; items: number; message: string | null }
