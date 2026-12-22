import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, brl, pct, post } from "../api";
import { useRunning } from "./Activity";

/** Classes do Plano de Ação que têm opções de renda fixa no modal. */
export const FIXED_INCOME_CLASSES = new Set(["reserva", "selic", "pre", "ipca"]);

interface Money { amount: number; gross_profit: number; fees: number; tax: number; net_profit: number; net_profit_today: number; years: number }
interface Offer extends Money {
  distributor: string; issuer: string; product: string; indexer: string; rate_typical: number; minimum_amount: number | null;
  redemption: string | null; term_label: string; tax_rate: number; fgc: boolean; daily: boolean; net_annual: number; real_annual: number;
}
interface Bond extends Money { bond: string; maturity: string; indexer: string; rate: number; tax_rate: number; net_annual: number; real_annual: number }
interface Data {
  groups: { key: string; label: string; offers: Offer[]; available: number }[]; tesouro: Bond[];
  above_fgc: boolean; letters_exempt: boolean; horizon_years: number; disclaimer: string; collected_at: string | null; sources: number;
}

const PAGE = 6;
const MORE = 10;
const REDEMPTION: Record<string, string> = { DIARIA: "diária", DIARIA_PRAZO_CARENCIA: "diária após carência", DATA_VENCIMENTO: "no vencimento" };
const INDEXER_PARAM: Record<string, string> = { pos: "CDI", pre: "PRE", ipca: "IPCA" };

export function rateLabel(indexer: string, v: number) {
  if (indexer === "CDI" || indexer === "SELIC") return `${pct(v, 2)} do ${indexer}`;
  if (indexer === "IPCA") return `IPCA + ${pct(v, 2)}`;
  if (indexer === "SELIC+") return `Selic + ${pct(v, 2)}`;
  return `${pct(v, 2)} a.a.`;
}
const years = (y: number) => `${y.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} ${y < 1.05 ? "ano" : "anos"}`;

function MoneyCells({ m }: { m: Money }) {
  return (<>
    <td className="num">{brl(m.gross_profit)}</td>
    <td className="num">{m.fees > 0.5 ? `−${brl(m.fees)}` : "sem taxa"}</td>
    <td className="num">{m.tax > 0.5 ? `−${brl(m.tax)}` : "isento"}</td>
    <td className="num"><b>{brl(m.net_profit)}</b><div className="muted small">em {years(m.years)}; {brl(m.net_profit_today)} em dinheiro de hoje</div></td>
  </>);
}

export default function FixedIncomeOptions({ cls, name, amount, horizonYears, onClose }:
  { cls: string; name: string; amount: number; horizonYears: number; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [daily, setDaily] = useState(cls === "reserva");
  const [unusual, setUnusual] = useState(false);
  const [perGroup, setPerGroup] = useState(PAGE);
  useEffect(() => { ref.current?.showModal(); }, []);
  const qs = new URLSearchParams({ amount: String(amount), cls, horizon_years: String(horizonYears), daily: String(daily),
    unusual: String(unusual), per_group: String(perGroup) });
  const data = useQuery({ queryKey: ["fixed-income-options", qs.toString()], queryFn: () => api<Data>(`/fixed-income/options?${qs}`),
    placeholderData: keepPreviousData });
  // Buscar ofertas novas roda a coleta do Open Finance; quando termina, o SSE recarrega os dados abertos.
  // O aviso de "rodando" chega pelo SSE alguns segundos depois do clique: até lá, o botão fica travado.
  const [asked, setAsked] = useState(false);
  const refresh = useMutation({ mutationFn: () => post("/run/fixed_income"), onMutate: () => setAsked(true),
    onSettled: () => setTimeout(() => setAsked(false), 15_000) });
  const running = useRunning(["fixed_income"]).length > 0;
  const collecting = running || asked;
  const [tab, setTab] = useState<string | null>(null);
  const d = data.data;
  const group = d?.groups.find((g) => g.key === (tab ?? d.groups[0]?.key));
  const listLink = group ? `/renda-fixa?${new URLSearchParams({
    ...(INDEXER_PARAM[group.key] ? { indexer: INDEXER_PARAM[group.key] } : {}),
    max_minimum: String(Math.round(amount)), ...(daily ? { daily: "true" } : {}),
  })}` : "/renda-fixa";

  return (
    <dialog ref={ref} className="modal" onClose={onClose} onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
      <div className="modal-head">
        <div><h3>Opções para {brl(amount)}: {name}</h3>
          <p className="muted small">Títulos que cabem nesse valor e vencem dentro do seu prazo de {years(horizonYears)}, por tipo. O lucro é no prazo de cada título, levado até o vencimento, já sem IR e custódia. É uma comparação para estudo, não recomendação: confira taxa, vencimento e condições no app da instituição antes de comprar.</p></div>
        <button type="button" className="sec" onClick={() => ref.current?.close()} aria-label="Fechar">✕</button>
      </div>

      {data.isLoading ? <p className="muted">Calculando…</p> : data.error ? <p className="muted">Não foi possível carregar: {String(data.error)}</p> : d && (<>
        <div className="row">
          <div className="pills">{d.groups.map((g) => <button key={g.key} type="button" className={g.key === group?.key ? "on" : "sec"} onClick={() => setTab(g.key)}>{g.label} ({g.available})</button>)}</div>
          <label><input type="checkbox" checked={daily} onChange={(e) => setDaily(e.target.checked)} /> Só com liquidez diária</label>
          <label><input type="checkbox" checked={unusual} onChange={(e) => setUnusual(e.target.checked)} /> Incluir promoções e taxas fora do comum</label>
        </div>
        <div className="row">
          <button type="button" className="sec" disabled={collecting} onClick={() => refresh.mutate()}
            title="Consulta de novo os bancos e corretoras do Open Finance (leva cerca de meio minuto)">{collecting ? "Buscando ofertas…" : "Buscar ofertas novas"}</button>
          <span className="muted small">{d.collected_at ? `Ofertas de ${d.sources} fontes, coletadas em ${new Date(d.collected_at).toLocaleString("pt-BR")}` : "Ainda não há coleta."}{data.isFetching && " · atualizando…"}</span>
        </div>
        {d.above_fgc && <p className="negativo">O valor passa de R$ 250 mil, o limite do FGC por emissor. Divida entre emissores diferentes.</p>}
        {group?.key === "isento" && d.letters_exempt && <p className="muted small">Isentas só se aplicadas até 31/12/2026; LCI e LCA emitidas a partir de 2027 pagam 5% de IR (Lei 15.588/2026).</p>}

        {group && (group.offers.length === 0 ? <p className="muted">Nenhuma oferta desse tipo cabe no valor e no prazo.</p> : (
          <table><thead><tr><th>Título · emissor</th><th>Onde · mínimo</th><th>Taxa</th><th>Prazo · resgate</th><th className="num">Rendimento bruto</th><th className="num">Taxas</th><th className="num">IR</th><th className="num">Lucro líquido</th><th className="num">Por ano</th></tr></thead>
            <tbody>{group.offers.map((o, i) => (
              <tr key={i}>
                <td><b>{o.product}</b> {o.issuer}<div className="muted small">{o.fgc ? "FGC" : "sem FGC"}</div></td>
                <td>{o.distributor}<div className="muted small">{o.minimum_amount != null ? `mínimo ${brl(o.minimum_amount)}` : "sem mínimo informado"}{o.distributor.includes("Private") && " · exige patrimônio alto"}</div></td>
                <td className="nowrap">{rateLabel(o.indexer, o.rate_typical)}</td>
                <td className="nowrap" title={`A conta usa ${years(o.years)}`}>{o.term_label}<div className="muted small">resgate {REDEMPTION[o.redemption ?? ""] ?? "—"}</div></td>
                <MoneyCells m={o} />
                <td className="num">{pct(o.net_annual, 2)}<div className="muted small">{pct(o.real_annual, 2)} acima da inflação</div></td>
              </tr>))}</tbody></table>))}
        {group && group.offers.length > 0 && <div className="row">
          <span className="muted small">Mostrando {group.offers.length} de {group.available} ofertas deste tipo.</span>
          {group.offers.length < group.available && <button type="button" className="sec" disabled={data.isFetching}
            onClick={() => setPerGroup(perGroup + MORE)}>{data.isFetching ? "Carregando…" : `Mostrar mais ${Math.min(MORE, group.available - group.offers.length)}`}</button>}
        </div>}

        {d.tesouro.length > 0 && <>
          <h4>Tesouro Direto do mesmo tipo, para comparar</h4>
          <table><thead><tr><th>Título</th><th>Taxa</th><th>Vence</th><th className="num">Rendimento bruto</th><th className="num">Custódia</th><th className="num">IR</th><th className="num">Lucro líquido</th><th className="num">Por ano</th></tr></thead>
            <tbody>{d.tesouro.map((b) => (
              <tr key={b.bond}><td><b>{b.bond}</b></td><td>{rateLabel(b.indexer, b.rate)}</td><td className="nowrap">{b.maturity.split("-").reverse().join("/")}</td>
                <MoneyCells m={b} />
                <td className="num">{pct(b.net_annual, 2)}<div className="muted small">{pct(b.real_annual, 2)} acima da inflação</div></td></tr>))}</tbody></table>
        </>}

        <ul className="muted small">
          <li>Prazos diferentes não se comparam pelo lucro em reais: use a coluna "Por ano". Um título curto devolve o dinheiro antes, e aí você reaplica à taxa da época.</li>
          <li>A conta usa a Selic e o IPCA do Focus, como o resto do plano. O prazo das ofertas vem em faixas; o lucro mostra o prazo usado na conta. Bancos e corretoras não cobram taxa em CDB, LCI e LCA; no Tesouro, a custódia da B3 é de 0,20% ao ano.</li>
          <li>Ofertas com taxa fora do comum (promoções, em geral para conta nova e com valor limitado) só aparecem se você marcar a opção acima. A mesma condição em duas plataformas aparece uma vez.</li>
        </ul>
        <p><Link to={listLink} onClick={() => ref.current?.close()}>Ver todas as ofertas de renda fixa →</Link></p>
        <p className="muted small">{d.disclaimer}</p>
      </>)}
    </dialog>
  );
}
