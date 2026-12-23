import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, brl, num, post } from "../api";
import { SkTable } from "../components/Skeleton";
import { classLabel, LedgerImport } from "../components/portfolio";
import { EvaluateButton } from "../components/EvaluateModal";

interface Row {
  id: number; date: string; symbol: string; kind: string; quantity: number; price: number; fees: number; asset_class: string;
  broker: string | null; source: string; origin: string | null;
}

const KIND: Record<string, string> = {
  compra: "Compra", venda: "Venda", bonificacao: "Bonificação", desdobramento: "Desdobramento", grupamento: "Grupamento",
  incorporacao_entrada: "Incorporação (entra)", incorporacao_saida: "Incorporação (sai)",
};
const SOURCE: Record<string, string> = { manual: "à mão", b3_negociacao: "B3 negociação", b3_movimentacao: "B3 movimentação", yahoo: "Yahoo" };
const today = () => new Date().toISOString().slice(0, 10);
const invalidate = ["ledger", "portfolio-summary", "portfolio-history", "ticker-strip"];

function NewEntry() {
  const qc = useQueryClient();
  const [f, setF] = useState({ date: today(), symbol: "", kind: "compra", quantity: "", price: "", fees: "", broker: "" });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const isSplit = f.kind === "desdobramento" || f.kind === "grupamento";
  const n = (v: string) => Number(v.replace(",", ".")) || 0;
  const add = useMutation({
    mutationFn: () => post("/ledger", { date: f.date, symbol: f.symbol, kind: f.kind, quantity: n(f.quantity), price: n(f.price),
      fees: n(f.fees), broker: f.broker || null }),
    onSuccess: () => {
      setF({ ...f, symbol: "", quantity: "", price: "", fees: "" });
      invalidate.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
  });
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
      <b>Lançar à mão</b><p className="small muted">Para o que não está no extrato. O extrato da B3, quando chega, toma o lugar do lançamento do mesmo dia.</p>
      <div className="form entry-form">
        <label className="f">Data<input type="date" required value={f.date} max={today()} onChange={set("date")} /></label>
        <label className="f">Tipo<select value={f.kind} onChange={set("kind")}>
          {["compra", "venda", "bonificacao", "desdobramento", "grupamento"].map((k) => <option key={k} value={k}>{KIND[k]}</option>)}</select></label>
        <label className="f">Código<input required placeholder="PETR4" value={f.symbol} onChange={(e) => setF({ ...f, symbol: e.target.value.toUpperCase() })} /></label>
        <label className="f">{isSplit ? "Fator (1 virou N)" : "Quantidade"}<input required inputMode="decimal" placeholder={isSplit ? "2" : "100"} value={f.quantity} onChange={set("quantity")} /></label>
        {!isSplit && <label className="f">Preço (R$)<input required={f.kind !== "bonificacao"} inputMode="decimal" placeholder="30,50" value={f.price} onChange={set("price")} /></label>}
        {!isSplit && <label className="f">Custos da nota (R$)<input inputMode="decimal" placeholder="0,00" value={f.fees} onChange={set("fees")} /></label>}
        <label className="f">Corretora<input placeholder="XP" value={f.broker} onChange={set("broker")} /></label>
        <div><button type="submit" disabled={add.isPending}>{add.isPending ? "Salvando…" : "Lançar"}</button></div>
      </div>
      {add.isError && <p className="err">{(add.error as Error).message.replace(/^\d+ /, "")}</p>}
    </form>
  );
}

export default function Ledger() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({ queryKey: ["ledger"], queryFn: () => api<Row[]>("/ledger") });
  const del = useMutation({
    mutationFn: (id: number) => api(`/ledger/${id}`, { method: "DELETE" }),
    onSuccess: () => invalidate.forEach((k) => qc.invalidateQueries({ queryKey: [k] })),
  });
  const rows = (data ?? []).filter((r) => !q || r.symbol.includes(q.toUpperCase()));
  return (
    <>
      <p className="sub">O livro de movimentações: a posição só muda por uma linha daqui. Preço médio e resultado das vendas saem da soma
        delas, com as taxas no custo. Desdobramento e grupamento ficam como o fator; bonificação entra com custo zero (o custo atribuído
        pela empresa entra na próxima fase, com o imposto).</p>
      <div className="two">
        <NewEntry />
        <div className="card"><LedgerImport compact />
          <p className="small muted">Negociação e Movimentação da Área do Investidor B3, em Excel ou CSV. Pode mandar os dois juntos.</p></div>
      </div>
      <div className="h3-row"><h3>Movimentações ({data?.length ?? 0})</h3>
        <input type="search" placeholder="Filtrar por código" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      {isLoading ? <SkTable head={["Data", "Tipo", "Papel", "Qtd.", "Preço", "Total"]} rows={6} /> : rows.length ? (
        <table>
          <thead><tr><th>Data</th><th>Tipo</th><th>Papel</th><th>Qtd. / fator</th><th>Preço</th><th>Total</th><th>Corretora</th><th>Origem</th><th /></tr></thead>
          <tbody>{rows.map((r) => {
            const split = r.kind === "desdobramento" || r.kind === "grupamento";
            return (
              <tr key={r.id}>
                <td className="nowrap">{r.date.split("-").reverse().join("/")}</td>
                <td><span className={`pill kind-${r.kind}`}>{KIND[r.kind] ?? r.kind}</span></td>
                <td><span className="mono">{r.symbol}</span><EvaluateButton symbol={r.symbol} /><div className="small muted">{classLabel(r.asset_class)}</div></td>
                <td>{split ? `1 → ${num(r.quantity, r.quantity % 1 ? 4 : 0)}` : num(r.quantity, r.quantity % 1 ? 2 : 0)}</td>
                <td>{split ? "—" : brl(r.price, 2)}</td>
                <td>{split ? "—" : brl(r.quantity * r.price + (r.kind === "venda" ? -r.fees : r.fees), 2)}{r.fees > 0 && <div className="small muted">taxas {brl(r.fees, 2)}</div>}</td>
                <td className="small">{r.broker ?? <span className="muted">—</span>}</td>
                <td className="small muted" title={r.origin ?? ""}>{SOURCE[r.source] ?? r.source}</td>
                <td><button type="button" className="link danger" disabled={del.isPending}
                  onClick={() => confirm(`Apagar ${KIND[r.kind] ?? r.kind} de ${r.symbol} em ${r.date.split("-").reverse().join("/")}?`) && del.mutate(r.id)}>apagar</button></td>
              </tr>
            );
          })}</tbody>
        </table>
      ) : <p className="muted">{q ? "Nada com esse código." : "Livro vazio. Importe o extrato da B3 ou lance a primeira compra."}</p>}
    </>
  );
}
