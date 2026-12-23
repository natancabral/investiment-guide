import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { errorText } from "./settings";
import Download, { Busy } from "./Download";

type Summary = { schema_version: string | null; tables: { table: string; rows: number; market: boolean }[] };
type ImportResult = {
  format: "json" | "sql"; mode: "merge" | "replace"; schema_version: string | null; exported_at: string | null;
  safety_copy: string | null; inserted: number; skipped: number;
  tables: { table: string; rows: number; inserted: number; skipped: number }[];
};

// nomes que a pessoa reconhece; o resto aparece com o nome da tabela
const LABELS: Record<string, string> = {
  articles: "Notícias e vídeos", video_transcripts: "Transcrições", article_analyses: "Análises da IA",
  digests: "Resumos diários", plan_rules: "Regras do plano", plan_rule_changes: "Histórico das regras",
  plan_snapshots: "Planos mensais", plan_runs: "Histórico de planos", purchases: "Compras", price_alerts: "Alertas", alert_events: "Disparos de alertas",
  institutions: "Bancos e corretoras", institution_fees: "Taxas das instituições", institution_suggestions: "Sugestões de taxas",
  settings: "Configurações", sources: "Fontes", portfolio_positions: "Carteira", email_documents: "Notas por e-mail",
  signals: "Sinais", backtests: "Backtests", fundamentals: "Fundamentos", runs: "Execuções",
  quotes: "Cotações", treasury_rates: "Taxas do Tesouro", macro_series: "Séries macro", fixed_income_offers: "Ofertas de renda fixa",
};
const label = (t: string) => LABELS[t] ?? t;
const n = (v: number) => v.toLocaleString("pt-BR");

/** O FastAPI devolve {"detail": "..."}; mostra só a frase. */
async function upload(file: File, mode: "merge" | "replace") {
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch(`/api/backup/import?mode=${mode}`, { method: "POST", body: fd });
  const text = await r.text();
  if (!r.ok) { let msg = text; try { msg = JSON.parse(text).detail ?? text; } catch { /* texto puro */ } throw new Error(msg); }
  return JSON.parse(text) as ImportResult;
}

export default function Backup() {
  const qc = useQueryClient();
  const summary = useQuery({ queryKey: ["backup"], queryFn: () => api<Summary>("/backup") });
  const [market, setMarket] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<"merge" | "replace">("merge");
  const imp = useMutation({
    mutationFn: () => upload(file!, mode),
    onSuccess: () => { setFile(null); qc.invalidateQueries(); },
  });
  const rows = summary.data?.tables ?? [];
  const total = rows.filter((t) => market || !t.market).reduce((s, t) => s + t.rows, 0);
  const href = (format: "json" | "sql") => `/api/backup/export?format=${format}&market=${market}`;
  const submit = () => {
    if (!file) return;
    if (mode === "replace" && !confirm("Substituir apaga os dados atuais das tabelas que estão no backup e coloca os do arquivo no lugar. "
      + "Antes, o app salva uma cópia de tudo em analyzer/data/backups. Continuar?")) return;
    imp.mutate();
  };

  return (
    <>
      <h3>Exportar</h3>
      <p className="sub">Um arquivo com tudo o que o app guardou: transcrições, análises, notícias, pesquisas, regras do plano,
        taxas de bancos e corretoras, compras, alertas e configurações. Chaves de API e senhas de e-mail <b>não</b> entram
        (ficam fora do banco); depois de restaurar em outra máquina, informe-as de novo.</p>
      <label className="row"><input type="checkbox" checked={market} onChange={(e) => setMarket(e.target.checked)} />
        Incluir dados de mercado (cotações, Tesouro, séries macro, ofertas de renda fixa). O app baixa de novo, mas leva tempo.</label>
      <div className="row">
        <Download href={href("json")} fallbackName="backup.json">Baixar JSON</Download>
        <Download className="sec" href={href("sql")} fallbackName="backup.sql">Baixar SQL</Download>
        <span className="muted small">{summary.data ? `${n(total)} linhas · esquema V${summary.data.schema_version}` : "…"}</span>
      </div>
      <p className="muted small">JSON é o formato recomendado para guardar. O SQL também restaura direto no Postgres, num banco
        já migrado pelo app: <code>psql -1 -f arquivo.sql</code>.</p>

      <h3>Importar</h3>
      <form className="card" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <label className="f">Arquivo de backup (.json ou .sql)
          <input type="file" accept=".json,.sql,application/json,application/sql,text/plain"
            onChange={(e) => { setFile(e.target.files?.[0] ?? null); imp.reset(); }} />
        </label>
        <fieldset className="row" style={{ border: 0, padding: 0 }}>
          <legend className="sr-only">Modo</legend>
          <label><input type="radio" name="mode" checked={mode === "merge"} onChange={() => setMode("merge")} /> Mesclar: mantém o que já existe e
            acrescenta o que falta</label>
          <label><input type="radio" name="mode" checked={mode === "replace"} onChange={() => setMode("replace")} /> Substituir: deixa os dados
            iguais aos do arquivo</label>
        </fieldset>
        <div className="row">
          <button disabled={!file || imp.isPending}>{imp.isPending ? <Busy>Importando… pode levar alguns minutos</Busy> : "Importar"}</button>
          {imp.isError && errorText(imp.error)}
        </div>
        <p className="muted small">Tudo ou nada: se algo no arquivo der erro, nenhum dado muda.</p>
      </form>
      {imp.data && (
        <div role="status">
          <p><b>Importado.</b> {n(imp.data.inserted)} linhas gravadas{imp.data.skipped ? `, ${n(imp.data.skipped)} já existiam` : ""}
            {imp.data.exported_at && <> · backup de {new Date(imp.data.exported_at).toLocaleString("pt-BR")}</>}.</p>
          {imp.data.safety_copy && <p className="muted small">Cópia dos dados anteriores: <code>{imp.data.safety_copy}</code></p>}
          <table><thead><tr><th>Dados</th><th>No arquivo</th><th>Gravadas</th><th>Já existiam</th></tr></thead>
            <tbody>{imp.data.tables.filter((t) => t.rows).map((t) => <tr key={t.table}><td>{label(t.table)}</td><td>{n(t.rows)}</td><td>{n(t.inserted)}</td><td>{n(t.skipped)}</td></tr>)}</tbody></table>
        </div>
      )}

      <h3>O que está guardado</h3>
      <table><thead><tr><th>Dados</th><th>Linhas</th></tr></thead>
        <tbody>{rows.filter((t) => t.rows).map((t) => <tr key={t.table} className={!market && t.market ? "muted" : ""}><td>{label(t.table)}{t.market && <span className="muted small"> · mercado</span>}</td><td>{n(t.rows)}</td></tr>)}</tbody></table>
    </>
  );
}
