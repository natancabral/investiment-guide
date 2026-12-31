/** Ordens: tipos e dinheiro em centavos. A API recebe e devolve inteiros (unidades mínimas); decimal só na tela. */

export type Route = "cripto" | "mt5" | "ibkr" | "manual";
export type Mode = "simulacao" | "real";
export type Currency = "BRL" | "USD";

export interface Order {
  id: number; route: Route; account_id: number | null; mode: Mode; symbol: string; asset_class: string;
  side: "compra" | "venda"; currency: Currency; amount_minor: number | null; quantity: string | null;
  limit_price_minor: number | null; planned_minor: number | null; status: string; client_order_id: string | null;
  broker_ref: string | null; filled_qty: string | null; avg_price_minor: number | null; fee_minor: number | null;
  note: string | null; message: string | null; snapshot_id: number | null; recorded: boolean;
  created_at: string; confirmed_at: string | null; updated_at: string;
}

export interface Account { id: number; label: string; exchange?: string }
export type Routes = Record<"cripto" | "mt5" | "ibkr", Account[]>;

export interface Deposit { missing_minor: number; currency: Currency; pix_code: string | null; instructions: string }

export interface ExecSettings {
  limits: Record<Currency, { order: number; day: number }>;
  allowed_symbols: string[];
  real_routes: Route[];
  deposit: Record<string, { pix_key?: string; name?: string; city?: string; note?: string }>;
  paused: boolean;
}

export const ROUTE_NAMES: Record<Route, string> = {
  cripto: "Cripto (Binance / Mercado Bitcoin)", mt5: "B3 pela ponte MetaTrader 5", ibkr: "Exterior (Interactive Brokers)",
  manual: "Renda fixa (fora do app)",
};
export const ROUTE_SHORT: Record<Route, string> = { cripto: "Cripto", mt5: "B3 · MT5", ibkr: "IBKR", manual: "Fora do app" };

export const STATUS_NAMES: Record<string, string> = {
  rascunho: "rascunho", enviando: "enviando", enviada: "na corretora", parcial: "parcial", executada: "executada",
  cancelada: "cancelada", rejeitada: "recusada", erro: "erro",
};
export const statusClass = (s: string) =>
  s === "executada" ? "positivo" : ["rejeitada", "erro"].includes(s) ? "negativo" : ["enviada", "parcial", "enviando"].includes(s) ? "running" : "neutro";

/** 123456 centavos → "R$ 1.234,56". Divide só aqui, na saída. */
export function money(minor: number | null | undefined, currency: Currency = "BRL"): string {
  if (minor == null) return "—";
  return (minor / 100).toLocaleString("pt-BR", { style: "currency", currency, minimumFractionDigits: 2 });
}

/** "1.234,56" ou "1234.56" → 123456 centavos, sem passar por float. Vazio ou inválido → null. */
export function toMinor(text: string): number | null {
  let t = text.trim().replace(/^(R\$|US\$|\$)\s*/, "").replace(/\s/g, "");
  if (!t) return null;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(t)) return null;
  const [int, frac = ""] = t.split(".");
  const cents = Number(int) * 100 + Number((frac + "00").slice(0, 2));
  return Number(frac[2] ?? 0) >= 5 ? cents + 1 : cents;
}

/** 123456 → "1234,56" para preencher um campo. */
export const minorText = (minor: number | null | undefined) =>
  minor == null ? "" : `${Math.trunc(minor / 100)},${String(minor % 100).padStart(2, "0")}`;

/** Quantidade × preço em centavos, arredondado uma vez (quantidade como texto: cripto tem fração). */
export function times(priceMinor: number | null, quantity: string | null): number | null {
  if (!priceMinor || !quantity) return null;
  const q = Number(quantity.replace(",", "."));
  return Number.isFinite(q) && q > 0 ? Math.round(priceMinor * q) : null;
}

/** Erro da API: o FastAPI devolve {detail: {code, message, deposit}} ou {detail: "texto"}. */
export function apiError(e: unknown): { code?: string; message: string; deposit?: Deposit } {
  const raw = (e as Error).message ?? String(e);
  const json = raw.slice(raw.indexOf(" ") + 1);
  try {
    const d = JSON.parse(json).detail;
    if (typeof d === "string") return { message: d };
    if (Array.isArray(d)) return { message: d.map((x: { msg: string }) => x.msg).join("; ") };
    return d;
  } catch {
    return { message: raw };
  }
}

export const patch = <T,>(path: string, body: unknown) =>
  fetch(`/api${path}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .then(async (r) => { if (!r.ok) throw new Error(`${r.status} ${await r.text()}`); return r.json() as Promise<T>; });
