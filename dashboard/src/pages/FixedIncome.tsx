import { keepPreviousData, useInfiniteQuery, useMutation } from "@tanstack/react-query";
import { memo, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, brl, pct, post } from "../api";
import { useRunning } from "../components/Activity";
import { SkTable } from "../components/Skeleton";

interface Offer {
  distributor: string; issuer: string; product: string; indexer: string; rate_min: number; rate_max: number; rate_typical: number;
  minimum_amount: number | null; redemption: string | null; term_bucket: string; term_label: string; days_used: number;
  tax_rate: number; fgc: boolean; daily: boolean; unusual: boolean; net_annual: number; real_annual: number; collected_at: string;
}
interface Bond { bond: string; maturity: string; indexer: string; rate: number; days_used: number; tax_rate: number; net_annual: number; real_annual: number }
// Tesouro, fontes e o resto que não muda entre páginas só vêm na primeira (offset 0).
interface Page { offers: Offer[]; offset: number; total: number; hidden_unusual: number }
interface Data extends Page {
  tesouro: Bond[]; distributors: string[];
  sources: { source_url: string; distributor: string; offers: number; collected_at: string }[];
  path: { year: number; ipca: number; selic: number }[]; cdi_spread: number; letters_exempt: boolean; disclaimer: string;
}

const REDEMPTION: Record<string, string> = { DIARIA: "diária", DIARIA_PRAZO_CARENCIA: "diária após carência", DATA_VENCIMENTO: "no vencimento" };
const SIZES = [50, 100, 200, 500];
const DEFAULT_SIZE = 100;
const INDEXER: Record<string, string> = { CDI: "% do CDI", SELIC: "% da Selic", PRE: "Prefixado", IPCA: "IPCA +" };

function rate(indexer: string, v: number) {
  if (indexer === "CDI" || indexer === "SELIC") return `${pct(v, 2)} do ${indexer}`;
  if (indexer === "IPCA") return `IPCA + ${pct(v, 2)}`;
  if (indexer === "SELIC+") return `Selic + ${pct(v, 2)}`;
  return `${pct(v, 2)} a.a.`;
}

// Campo de texto que só grava no endereço (e dispara a busca) depois de 350 ms sem digitar.
function DebouncedInput({ value, onCommit, ...rest }: { value: string; onCommit: (v: string) => void } & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange">) {
  const [local, setLocal] = useState(value);
  useEffect(() => setLocal(value), [value]);
  useEffect(() => {
    if (local === value) return;
    const t = setTimeout(() => onCommit(local), 350);
    return () => clearTimeout(t);
  }, [local]); // eslint-disable-line react-hooks/exhaustive-deps
  return <input {...rest} value={local} onChange={(e) => setLocal(e.target.value)} />;
}

const offerKey = (o: Offer) => `${o.distributor}|${o.issuer}|${o.product}|${o.indexer}|${o.term_bucket}|${o.rate_typical}|${o.minimum_amount}|${o.redemption}`;

// Linha memorizada: "Mostrar mais" acrescenta linhas sem redesenhar as que já estão na tela.
const OfferRow = memo(function OfferRow({ o }: { o: Offer }) {
  return (
    <tr className="cv">
      <td><b>{o.product}</b> {o.issuer}{o.unusual && <div className="pill neutro">fora do comum: confira condições</div>}</td>
      <td>{o.distributor}</td>
      <td>{rate(o.indexer, o.rate_typical)}</td>
      <td className="muted">{o.rate_min === o.rate_max ? "—" : `${rate(o.indexer, o.rate_min)} a ${rate(o.indexer, o.rate_max)}`}</td>
      <td>{o.term_label}</td>
      <td>{REDEMPTION[o.redemption ?? ""] ?? o.redemption ?? "—"}</td>
      <td className="num">{o.minimum_amount != null ? brl(o.minimum_amount) : "—"}</td>
      <td>{o.tax_rate === 0 ? "isento" : pct(o.tax_rate, 1)}</td>
      <td>{o.fgc ? "sim" : "não"}</td>
      <td className="num">{pct(o.net_annual, 2)}</td>
      <td className="num"><b>{pct(o.real_annual, 2)}</b></td>
    </tr>
  );
});

export default function FixedIncome() {
  // Os filtros ficam no endereço: o link da tela (ou do Plano de Ação) já abre filtrado e pode ser compartilhado.
  const [params, setParams] = useSearchParams();
  const f = {
    product: params.get("product") ?? "", indexer: params.get("indexer") ?? "", term: params.get("term") ?? "",
    distributor: params.get("distributor") ?? "", q: params.get("q") ?? "", issuer: params.get("issuer") ?? "", exclude: params.get("exclude") ?? "", daily: params.get("daily") === "true",
    unusual: params.get("unusual") === "true", max_minimum: params.get("max_minimum") ?? "", sort: params.get("sort") ?? "real",
  };
  const set = (k: keyof typeof f, v: string | boolean) => {
    const next = new URLSearchParams(params);
    if (v === "" || v === false || (k === "sort" && v === "real")) next.delete(k); else next.set(k, String(v));
    setParams(next, { replace: true });
  };
  const size = SIZES.includes(Number(params.get("size"))) ? Number(params.get("size")) : DEFAULT_SIZE;
  const setSize = (n: number) => {
    const next = new URLSearchParams(params);
    if (n === DEFAULT_SIZE) next.delete("size"); else next.set("size", String(n));
    setParams(next, { replace: true });
  };
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== "" && v !== false).map(([k, v]) => [k, String(v)]));
  // "Mostrar mais" busca a próxima fatia (offset) e junta à lista; mudar um filtro ou a quantidade recomeça do topo.
  const data = useInfiniteQuery({
    queryKey: ["fixed-income", qs.toString(), size],
    queryFn: ({ pageParam }) => api<Data | Page>(`/fixed-income?${qs}${qs.size ? "&" : ""}limit=${size}&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.offers.length < last.total ? last.offset + last.offers.length : undefined),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  });
  const run = useMutation({ mutationFn: () => post("/run/fixed_income") });
  const busy = useRunning(["fixed_income"]).length > 0;
  const [copied, setCopied] = useState(false);
  const pages = data.data?.pages;
  const d = useMemo(() => pages?.[0] && { ...(pages[0] as Data), offers: pages.flatMap((p) => p.offers) }, [pages]);
  const last = useMemo(() => d?.sources.reduce((a, s) => (s.collected_at > a ? s.collected_at : a), ""), [d?.sources]);
  const filtering = data.isFetching && !data.isFetchingNextPage && !data.isLoading;

  return (
    <>
      <h2>Renda fixa: ofertas dos bancos</h2>
      <p className="sub">CDB, RDB, LCI e LCA que bancos e corretoras publicam na API aberta do Open Finance Brasil, lado a lado com o Tesouro Direto. O rendimento é líquido de IR e custódia, levando o título até o vencimento. Para entender os termos, veja <Link to="/aprender">Para iniciantes</Link>, capítulo "Lendo uma oferta de renda fixa".</p>

      <div className="card">
        <div className="row">
          <label className="f">Produto<select value={f.product} onChange={(e) => set("product", e.target.value)}>
            <option value="">Todos</option>{["CDB", "RDB", "LCA", "LCI"].map((p) => <option key={p}>{p}</option>)}</select></label>
          <label className="f">Indexador<select value={f.indexer} onChange={(e) => set("indexer", e.target.value)}>
            <option value="">Todos</option>{Object.entries(INDEXER).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="f">Prazo<select value={f.term} onChange={(e) => set("term", e.target.value)}>
            <option value="">Todos</option><option value="1_360">até 1 ano</option><option value="361_1080">1 a 3 anos</option><option value="1081+">mais de 3 anos</option></select></label>
          <label className="f">Onde comprar<select value={f.distributor} onChange={(e) => set("distributor", e.target.value)}>
            <option value="">Todos</option>{(d?.distributors ?? []).map((x) => <option key={x}>{x}</option>)}</select></label>
          <label className="f">Buscar<DebouncedInput type="search" value={f.q} onCommit={(v) => set("q", v)} placeholder="ex.: btg lci" title="Procura no título, no emissor e em onde comprar. Todas as palavras precisam aparecer; acentos não importam." /></label>
          <label className="f">Excluir emissor<DebouncedInput value={f.exclude} onCommit={(v) => set("exclude", v)} placeholder="ex.: xp, pan" title="Separe por vírgula. Some a oferta cujo emissor tem uma palavra começando por qualquer um dos termos." /></label>
          <label className="f">Mínimo de até (R$)<DebouncedInput type="number" min={0} value={f.max_minimum} onCommit={(v) => set("max_minimum", v)} /></label>
          <label className="f">Ordenar por<select value={f.sort} onChange={(e) => set("sort", e.target.value)}>
            <option value="real">acima da inflação</option><option value="net">líquido ao ano</option></select></label>
          <label className="f">Por página<select value={size} onChange={(e) => setSize(Number(e.target.value))}>
            {SIZES.map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
        </div>
        <div className="row">
          <label><input type="checkbox" checked={f.daily} onChange={(e) => set("daily", e.target.checked)} /> Só com liquidez diária</label>
          <label><input type="checkbox" checked={f.unusual} onChange={(e) => set("unusual", e.target.checked)} /> Mostrar taxas fora do comum{d && !f.unusual && d.hidden_unusual > 0 ? ` (${d.hidden_unusual} ocultas)` : ""}</label>
          <button type="button" className="sec" disabled={busy || run.isPending} onClick={() => run.mutate()}>{busy ? "Atualizando…" : "Atualizar ofertas"}</button>
          <button type="button" className="sec" onClick={() => navigator.clipboard?.writeText(window.location.href).then(() => setCopied(true))}>{copied ? "Link copiado" : "Copiar link desta lista"}</button>
          {last && <span className="muted small">Última coleta: {new Date(last).toLocaleString("pt-BR")} · {d?.sources.length} fontes</span>}
        </div>
      </div>

      {d && d.letters_exempt && <p className="muted">LCI e LCA emitidas e integralizadas até 31/12/2026 são isentas de IR; as emitidas a partir de 2027 pagam 5% (Lei 15.588/2026). A conta abaixo considera a isenção, válida só para aplicações feitas até 31/12/2026.</p>}

      {data.isLoading ? <SkTable /> : data.error ? <p className="muted">Não foi possível carregar: {String(data.error)}</p> : d && (
        <>
          {d.total === 0 ? (
            <p className="muted">Nenhuma oferta com esses filtros{d.sources.length === 0 ? ". Ainda não há coleta: clique em Atualizar ofertas." : "."}</p>
          ) : (
            <>
              <p className="muted small">Mostrando {d.offers.length} de {d.total} ofertas{filtering ? " · atualizando…" : ""}.</p>
              <div style={{ opacity: filtering ? 0.6 : 1 }}><table>
                <thead><tr><th>Título · emissor</th><th>Onde</th><th>Taxa típica</th><th>Faixa</th><th>Prazo</th><th>Resgate</th><th className="num">Mínimo</th><th>IR</th><th>FGC</th><th className="num">Líquido ao ano</th><th className="num">Acima da inflação</th></tr></thead>
                <tbody>{d.offers.map((o, i) => <OfferRow key={`${offerKey(o)}|${i}`} o={o} />)}</tbody>
              </table></div>
              {data.hasNextPage && (
                <div className="row">
                  <button type="button" className="sec" disabled={data.isFetchingNextPage} onClick={() => data.fetchNextPage()}>
                    {data.isFetchingNextPage ? "Carregando…" : `Mostrar mais ${Math.min(size, d.total - d.offers.length)}`}</button>
                  <span className="muted small">{d.offers.length} de {d.total}</span>
                </div>
              )}
            </>
          )}

          <h3>Tesouro Direto, na mesma conta</h3>
          <div><table>
            <thead><tr><th>Título</th><th>Taxa de compra</th><th>Vence</th><th>IR no vencimento</th><th className="num">Líquido ao ano</th><th className="num">Acima da inflação</th></tr></thead>
            <tbody>{d.tesouro.map((b) => (
              <tr key={b.bond}><td>{b.bond}</td><td>{rate(b.indexer, b.rate)}</td><td>{b.maturity.split("-").reverse().join("/")}</td>
                <td>{pct(b.tax_rate, 1)}</td><td className="num">{pct(b.net_annual, 2)}</td><td className="num"><b>{pct(b.real_annual, 2)}</b></td></tr>))}</tbody>
          </table></div>

          <h3>Como a conta é feita</h3>
          <ul>
            <li>Selic e IPCA de cada ano seguem o Focus e depois convergem ao longo prazo, como no <Link to="/plano">Plano de Ação</Link>: {d.path.slice(0, 5).map((p) => `${p.year}: Selic ${pct(p.selic, 1)}, IPCA ${pct(p.ipca, 1)}`).join("; ")}. O CDI é a Selic menos {pct(-d.cdi_spread || 0.001, 2)}.</li>
            <li>A API publica o prazo em faixas. A conta usa 360 dias para "até 1 ano", 720 para "1 a 3 anos" e 1.800 para "mais de 3 anos", com o IR desse prazo. Confira o vencimento exato no app antes de comparar.</li>
            <li>A taxa típica é a média das faixas de taxa que a instituição informa, pesada pela parte das operações. É a taxa do período informado, não a da vitrine de hoje.</li>
            <li>Pós-fixados curtos parecem melhores quando o Focus prevê juros caindo, mas depois você reaplica a uma taxa menor. Compare títulos de prazo parecido.</li>
            <li>O FGC cobre até R$ 250 mil por CPF e por emissor. Tesouro tem garantia do governo e liquidez diária pelo preço de mercado.</li>
            <li>Instituições fora do ar na última coleta, ou que publicam as taxas zeradas (como o Inter), não aparecem. A lista de fontes que responderam fica no contador "fontes" acima.</li>
          </ul>
          <p className="muted small">{d.disclaimer}</p>
        </>
      )}
    </>
  );
}
