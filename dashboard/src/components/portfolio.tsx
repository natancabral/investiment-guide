import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Busy } from "./Download";

/** Nomes das classes da alocação-alvo (config/app.yaml: portfolio_target). */
export const CLASS_LABELS: Record<string, string> = {
  acoes_brasil: "Ações Brasil", fiis: "FIIs e Fiagros", exterior: "Exterior / dólar", renda_fixa_longa: "Renda fixa longa",
  reserva: "Reserva (pós-fixado)", previdencia: "Previdência", cripto: "Cripto", outros: "Outros",
};
export const classLabel = (c: string) => CLASS_LABELS[c] ?? c;

/** Cor de cada classe no gauge e na legenda (variáveis do tema, com reserva para classes novas). */
const CLASS_COLORS: Record<string, string> = {
  reserva: "var(--chart-1)", acoes_brasil: "var(--good)", exterior: "var(--cyan)", fiis: "var(--chart-2)",
  renda_fixa_longa: "var(--warn)", previdencia: "var(--accent-ink)", cripto: "var(--bad)", outros: "var(--chart-ref)",
};
export const classColor = (c: string) => CLASS_COLORS[c] ?? "var(--chart-ref)";

export interface Position {
  symbol: string; asset_class: string; quantity: number; cost: number; average_price: number; realized: number; fees: number;
  first: string; last: string; brokers: string[]; price: number | null; price_date: string | null; day_change: number | null;
  value: number | null; gain: number | null; gain_pct: number | null;
}
export interface Allocation { asset_class: string; value: number; actual: number; target: number; diff: number; out_of_band: boolean }
export interface Summary {
  has_ledger: boolean; positions: Position[]; closed: Position[];
  others: { symbol: string | null; product: string; asset_class: string; value: number; institution: string | null; imported_at: string }[];
  warnings: string[]; total: number;
  stocks: { value: number; cost: number; gain: number; gain_pct: number | null; realized: number; in_profit: number; count: number };
  best: Position | null; worst: Position | null; income_12m: number; allocation: Allocation[]; target: Record<string, number>;
}
export interface ImportResult {
  format: string; found: number; added: number; skipped: number; replaced_manual: number; income_found: number; income_added: number;
  ignored: Record<string, number>; problems: string[];
}

/** Gauge em meio círculo: uma fatia por classe, proporcional ao valor. */
export function Gauge({ items, children }: { items: { key: string; share: number }[]; children?: React.ReactNode }) {
  const r = 80, len = Math.PI * r;
  let at = 0;
  return (
    <div className="gauge">
      <svg viewBox="0 0 200 110" role="img" aria-label="Alocação por classe">
        <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="var(--soft)" strokeWidth="16" />
        {items.filter((i) => i.share > 0).map((i) => {
          const seg = Math.max(0, i.share * len - 3);
          const el = <path key={i.key} d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke={classColor(i.key)} strokeWidth="16"
            strokeDasharray={`${seg} ${len}`} strokeDashoffset={-at} />;
          at += i.share * len;
          return el;
        })}
      </svg>
      <div className="gauge-center">{children}</div>
    </div>
  );
}

/** Envio dos extratos da B3 (Negociação e Movimentação), um ou vários arquivos de uma vez. */
export function LedgerImport({ compact = false }: { compact?: boolean }) {
  const qc = useQueryClient();
  const [results, setResults] = useState<{ name: string; r: ImportResult }[]>([]);
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      const out: { name: string; r: ImportResult }[] = [];
      for (const f of files) {
        const fd = new FormData(); fd.append("file", f);
        const res = await fetch("/api/ledger/import", { method: "POST", body: fd });
        if (!res.ok) {
          const body = await res.json().catch(() => null);
          throw new Error(`${f.name}: ${body?.detail ?? res.statusText}`);
        }
        out.push({ name: f.name, r: await res.json() });
      }
      return out;
    },
    onSuccess: (out) => {
      setResults(out);
      for (const k of ["portfolio-summary", "portfolio-history", "ledger", "ledger-income", "ticker-strip"]) qc.invalidateQueries({ queryKey: [k] });
      // as cotações dos papéis novos chegam em segundo plano: confere de novo daqui a pouco
      setTimeout(() => ["portfolio-summary", "portfolio-history", "ticker-strip"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })), 20_000);
    },
  });
  return (
    <div className={compact ? "import-box compact" : "import-box"}>
      {!compact && (
        <div>
          <b>Importar extratos da B3</b>
          <p className="small muted">Área do Investidor (investidor.b3.com.br) › Extratos › <b>Negociação</b> e <b>Movimentação</b> ›
            baixar em Excel. Mande os dois: a Negociação traz as compras e vendas; a Movimentação traz desdobramentos, bonificações,
            subscrições e os proventos que caíram na conta. Reenviar o mesmo arquivo não duplica nada.</p>
        </div>
      )}
      <label className="file-btn">
        <input type="file" accept=".xlsx,.xls,.csv" multiple disabled={upload.isPending}
          onChange={(e) => { const fs = Array.from(e.target.files ?? []); e.target.value = ""; if (fs.length) upload.mutate(fs); }} />
        {upload.isPending ? <Busy>Importando…</Busy> : "Escolher arquivos"}
      </label>
      {upload.isError && <p className="err">{(upload.error as Error).message}</p>}
      {results.map(({ name, r }) => (
        <div key={name} className="import-result">
          <b>{name}</b> <span className="tag">{r.format === "negociacao" ? "Negociação" : "Movimentação"}</span>
          {" "}{r.added} {r.added === 1 ? "linha nova" : "linhas novas"}
          {r.skipped > 0 && <>, {r.skipped} já estavam no livro</>}
          {r.replaced_manual > 0 && <>, {r.replaced_manual} lançamento(s) manual(is) trocado(s) pelo extrato</>}
          {r.income_found > 0 && <>, {r.income_added} provento(s) novo(s)</>}.
          {Object.keys(r.ignored).length > 0 && (
            <details><summary className="small">{Object.values(r.ignored).reduce((a, b) => a + b, 0)} linha(s) fora do livro</summary>
              <ul className="small">{Object.entries(r.ignored).map(([k, n]) => <li key={k}>{k}: {n}</li>)}</ul></details>
          )}
          {r.problems.length > 0 && <ul className="small warn-list">{r.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        </div>
      ))}
    </div>
  );
}
