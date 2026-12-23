import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { brl, post } from "../api";

interface Result {
  symbol: string; name?: string | null; sector?: string | null; price?: number; verdict: string; passed?: number; total?: number;
  checks: { label: string; value: string; ok: boolean }[]; notes: string[];
}

const COLOR: Record<string, string> = { "vale estudar": "positivo", "com ressalvas": "running", "não passa nos critérios": "negativo" };

/** `initial`: já abre avaliando esses códigos (o modal do botão "avaliar" nas tabelas). */
export default function EvaluateStocks({ initial = "" }: { initial?: string }) {
  const [text, setText] = useState(initial);
  const run = useMutation({ mutationFn: (symbols: string) => post<Result[]>("/evaluate", { symbols }) });
  const started = useRef(false); // o StrictMode roda o efeito duas vezes em dev: avalia uma só
  useEffect(() => { if (initial && !started.current) { started.current = true; run.mutate(initial); } }, [initial, run]);
  const submit = (e: FormEvent) => { e.preventDefault(); run.mutate(text); };
  return (
    <>
      <form className="row" onSubmit={submit}>
        <input style={{ flex: 1, minWidth: 260 }} required value={text} onChange={(e) => setText(e.target.value)} placeholder="PETR4, VALE3, ITUB4 (até 10, separadas por vírgula)" aria-label="Códigos das ações" />
        <button disabled={run.isPending}>{run.isPending ? "Avaliando…" : "Vale a pena?"}</button>
      </form>
      {run.isError && <p className="err">Não foi possível avaliar: {run.error.message}</p>}
      {run.data && <>
        <table><thead><tr><th>Ação</th><th>Preço</th><th>Resultado</th><th>Critérios</th></tr></thead>
          <tbody>{run.data.map((r) => (
            <tr key={r.symbol}>
              <td><b>{r.symbol}</b><div className="muted">{[r.name, r.sector].filter(Boolean).join(" · ")}</div></td>
              <td>{r.price ? brl(r.price, 2) : "—"}</td>
              <td><span className={`pill ${COLOR[r.verdict] ?? "neutro"}`}>{r.verdict}</span>{r.total ? <div className="muted">{r.passed} de {r.total} critérios</div> : null}</td>
              <td>{r.checks.map((c) => <div key={c.label} className={c.ok ? "positivo" : "negativo"}>{c.ok ? "✓" : "✗"} {c.label} <span className="muted">({c.value})</span></div>)}
                {r.notes.map((n) => <div key={n} className="muted">{n}</div>)}</td>
            </tr>
          ))}</tbody></table>
        <p className="muted">Critérios fixos sobre os últimos 5 anos e o último balanço (Yahoo), com dividendos incluídos no rendimento. Não olham dívida, gestão nem o futuro do negócio. "Vale estudar" não é ordem de compra. Bancos e setores de crescimento costumam fugir destes limites.</p>
      </>}
    </>
  );
}
