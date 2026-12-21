import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { brl, pct, post } from "../api";
import EvaluateStocks from "../components/EvaluateStocks";
import BuyTable, { type Item } from "../components/BuyTable";
import { FEE, PRODUCT } from "../components/Institutions";
import TaxInfo from "../components/TaxInfo";
import { incomeFor } from "../income";

interface Hist { since: string; until: string; nominal: number; real: number; volatility: number; max_drop: number; worst_12m: number; best_12m: number; window_years: number; p10: number; p50: number; p90: number }
interface Plan {
  allocation: { asset_class: string; label: string; weight: number; risk: string; why: string }[];
  reserve: { share: number; from_initial: number; monthly: number } | null;
  today: Item[]; monthly: Item[]; warnings: string[]; price_date: string | null;
  projection: { year: number; invested: number; pessimista: number; base: number; otimista: number; base_today: number; invested_today: number; pessimista_today: number; tax: number; reserve: number }[];
  rates: Record<string, [number, number, number]>;
  history: Record<string, Hist>;
  pgbl: { limit_year: number; refund_year: number } | null;
  where: {
    products: string[]; with_fees: number; total: number;
    ranking: { slug: string; name: string; kind: string; site: string; fees_url: string | null; paid: number; covered: number;
      missing: string[]; total_assets: number | null; bc_since: string | null;
      fees: { product: string; fee_type: string; value_text: string; is_free: boolean }[] }[];
  };
  diversification: { label: string; target: number; current: number | null; action: string | null }[];
}

const HISTORY_NAMES: Record<string, string> = { cdi: "Juros (CDI)", ibov: "Ações (Ibovespa)", sp500_brl: "EUA (S&P 500 em reais)" };
const RESERVE_PCT: Record<string, number> = { conservador: 30, moderado: 20, arrojado: 10 };
const STORAGE = "plano-de-acao";
const EMPTY = {
  has_initial: "sim", initial: 10000, monthly: 1000, horizon_years: 10, reserve: "nao", reserve_pct: "" as number | "",
  profile: "", drop_reaction: "espero", exterior: "pouco", exterior_via: "b3", cripto: "nao", gross_income: "" as number | "",
};
type Form = typeof EMPTY;

const saved = (): Form => {
  try { return { ...EMPTY, ...JSON.parse(localStorage.getItem(STORAGE) ?? "{}") }; } catch { return EMPTY; }
};
const riskClass = (r: string) => (r === "baixo" ? "positivo" : r === "médio" ? "running" : "negativo");
const Risk = ({ r }: { r: string }) => <span className={`pill ${riskClass(r)}`}>risco {r}</span>;

function Question({ label, children }: { label: string; children: ReactNode }) {
  return <label className="f q"><span>{label}</span>{children}</label>;
}

export default function ActionPlan() {
  const [f, setF] = useState<Form>(saved);
  const plan = useMutation({
    mutationFn: ({ has_initial, cripto, reserve, reserve_pct, gross_income, ...body }: Form) =>
      post<Plan>("/plan", {
        ...body, initial: has_initial === "sim" ? body.initial : 0, cripto: cripto === "sim", reserve: reserve === "sim",
        reserve_pct: reserve_pct === "" ? null : reserve_pct / 100, gross_income: gross_income || 0,
      }),
  });
  const set = (k: keyof Form, v: string | number) => { setF({ ...f, [k]: v }); plan.reset(); };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    try { localStorage.setItem(STORAGE, JSON.stringify(f)); } catch { /* sem armazenamento: só não lembra */ }
    plan.mutate(f);
  };
  const money = (k: "initial" | "monthly", label: string) => (
    <Question label={label}><input type="number" min={0} step="any" required value={f[k]} onChange={(e) => set(k, e.target.value === "" ? "" : +e.target.value)} /></Question>
  );
  const choice = (k: keyof Form, label: string, options: [string | number, string][]) => (
    <Question label={label}>
      <select required value={f[k]} onChange={(e) => set(k, k === "horizon_years" ? +e.target.value : e.target.value)}>
        {k === "profile" && <option value="" disabled>Escolha…</option>}
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </Question>
  );
  const p = plan.data;

  return (
    <>
      <h2>Plano de Ação</h2>
      <p className="sub">Responda às perguntas para ver uma carteira modelo, o que comprar e uma projeção de até 30 anos. É um simulador educacional com regras fixas: não é uma recomendação e não garante lucro.</p>

      <form className="card form" onSubmit={submit}>
        {choice("profile", "Qual é o seu perfil?", [["conservador", "Conservador: não quero perder dinheiro"], ["moderado", "Intermediário: aceito oscilar um pouco"], ["arrojado", "Arrojado: quero arriscar"]])}
        {choice("drop_reaction", "Se seus investimentos caíssem 20%, você…", [["vendo", "Venderia"], ["espero", "Esperaria recuperar"], ["compro", "Compraria mais"]])}
        {choice("horizon_years", "Quando pretende usar o dinheiro?", [1, 2, 3, 4, 5, 10, 15, 20, 25, 30].map((y) => [y, `Em ${y} ${y === 1 ? "ano" : "anos"}`]))}
        {choice("has_initial", "Vai fazer um investimento inicial?", [["sim", "Sim"], ["nao", "Não, só aportes mensais"]])}
        {f.has_initial === "sim" && money("initial", "Quanto vai investir agora? (R$)")}
        {money("monthly", "Quanto vai investir por mês? (R$)")}
        {choice("reserve", "Quer separar uma reserva pessoal?", [["nao", "Não, invisto tudo"], ["sim", "Sim, guardar uma parte"]])}
        {f.reserve === "sim" && <Question label="Quanto guardar? (% do valor investido)"><input type="number" min={1} max={90} value={f.reserve_pct} placeholder={`sugerido: ${RESERVE_PCT[f.profile] ?? 20}%`} onChange={(e) => set("reserve_pct", e.target.value === "" ? "" : +e.target.value)} /></Question>}
        {choice("exterior", "Quer investir fora do país?", [["nao", "Não"], ["pouco", "Um pouco"], ["bastante", "Bastante"]])}
        {f.exterior !== "nao" && choice("exterior_via", "Como investir fora?", [["b3", "ETF na bolsa brasileira"], ["fora", "Conta em corretora no exterior"]])}
        {choice("cripto", "Quer uma aposta em cripto?", [["nao", "Não"], ["sim", "Sim, uma parte pequena"]])}
        <Question label="Renda bruta mensal (opcional, para o desconto de IR do PGBL)"><input type="number" min={0} step="any" value={f.gross_income} onChange={(e) => set("gross_income", e.target.value === "" ? "" : +e.target.value)} /></Question>
        <div className="full"><button disabled={plan.isPending}>{plan.isPending ? "Calculando…" : "Montar meu plano"}</button></div>
      </form>
      {plan.isError && <p className="err">Não foi possível montar o plano: {plan.error.message}</p>}

      {p && (<>
        {p.warnings.length > 0 && <div className="card warn"><b>Atenção</b><ul>{p.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
        {p.reserve && <div className="card warn"><b>Guarde {pct(p.reserve.share, 0)} como reserva</b>: {p.reserve.from_initial > 0 && <>{brl(p.reserve.from_initial)} do investimento inicial{p.reserve.monthly > 0 && " e "}</>}{p.reserve.monthly > 0 && <>{brl(p.reserve.monthly)} por mês</>}. No fim do prazo ela vale cerca de {brl(p.projection.at(-1)!.reserve)}.</div>}

        <h3>Que porcentagem investir em cada coisa</h3>
        <p className="muted">{p.reserve ? "Divide o dinheiro que sobra depois de separar a reserva." : "Divide todo o dinheiro investido."}</p>
        <table><thead><tr><th>Onde</th><th style={{ width: "22%" }}>Percentual</th><th>Risco</th><th>Por quê</th></tr></thead>
          <tbody>{p.allocation.map((a) => (
            <tr key={a.asset_class}><td><b>{a.label}</b></td>
              <td>{pct(a.weight)}<div className="bar"><div style={{ width: pct(a.weight).replace(",", ".") }} /></div></td>
              <td><Risk r={a.risk} /></td><td className="muted">{a.why}</td></tr>
          ))}</tbody></table>

        {p.today.length > 0 && <><h3>O que comprar hoje</h3><BuyTable items={p.today} /></>}
        {p.monthly.length > 0 && <><h3>O que comprar a cada mês</h3><BuyTable items={p.monthly} /></>}
        <p className="muted">Preços de fechamento até {p.price_date ?? "—"}; confira na corretora antes de comprar. Para menos de 100 ações, use o mercado fracionário (código com F no final). Ações e FIIs saem só da sua lista acompanhada, ordenados pelo sinal de preço. Na análise, "inflação subir" usa 10% ao ano e "deflação" usa -1% ao ano, como exemplos; a coluna "É bom?" segue regras fixas, para estudo, e não é recomendação.</p>
        {[...p.today, ...p.monthly].some((i) => incomeFor(i.asset_class, i.name).pays) && <p className="muted"><b>Rendimentos:</b> os itens marcados "paga" depositam dinheiro na sua conta da corretora. Ele não volta sozinho para o investimento: junte ao aporte do mês seguinte e siga os percentuais acima. Os marcados "reinveste sozinho" já acumulam dentro do ativo.</p>}

        <h3>Onde comprar: taxas nos produtos do seu plano</h3>
        <p className="muted">Seu plano usa {p.where.products.map((x) => PRODUCT[x] ?? x).join(", ")}. A lista cruza esses produtos com as taxas de corretagem e custódia já salvas na tela Início ({p.where.with_fees} de {p.where.total} instituições têm taxa lida para algum deles): primeiro quem publica taxa para mais produtos do plano, depois quem cobra menos; no empate, a de maior ativo total no Banco Central.</p>
        {p.where.ranking.length === 0 ? <p className="muted">Ainda não há taxas lidas para esses produtos. Use “Atualizar taxas” na tela Início.</p> : (
          <table><thead><tr><th>#</th><th>Instituição</th><th>Taxas nos produtos do plano</th><th>Sem taxa publicada</th><th>Ativo total</th></tr></thead>
            <tbody>{p.where.ranking.map((r, n) => (
              <tr key={r.slug}>
                <td className="muted small">{n + 1}</td>
                <td style={{ minWidth: 150 }}><a href={`https://${r.site}`} target="_blank" rel="noreferrer"><b>{r.name}</b></a>
                  <div className="muted small">{r.paid === 0 ? "nenhuma cobrada" : `${r.paid} cobrada${r.paid > 1 ? "s" : ""}`}{r.fees_url && <> · <a href={r.fees_url} target="_blank" rel="noreferrer">fonte</a></>}</div></td>
                <td><div className="pills">{r.fees.map((f) => <span key={f.product + f.fee_type} className={`tag ${f.is_free ? "ok" : ""}`}>{PRODUCT[f.product] ?? f.product} · {FEE[f.fee_type] ?? f.fee_type}: {f.value_text}</span>)}</div></td>
                <td className="muted small">{r.missing.length ? r.missing.map((x) => PRODUCT[x] ?? x).join(", ") : "—"}</td>
                <td className="num" style={{ whiteSpace: "nowrap" }}>{r.total_assets == null ? "—" : r.total_assets >= 1e12 ? `R$ ${(r.total_assets / 1e12).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} tri` : `R$ ${Math.round(r.total_assets / 1e9).toLocaleString("pt-BR")} bi`}</td>
              </tr>
            ))}</tbody></table>
        )}
        <p className="muted">“Sem taxa publicada” quer dizer que a página lida não citou o valor, não que a instituição não oferece o produto. Taxas como cada uma publica, sem impostos nem taxas da B3 que ela não cite. Comparativo educacional, não é recomendação; confira na fonte antes de abrir conta.</p>

        <h3>Projeção ano a ano</h3>
        <div className="chartbox" style={{ height: 300 }}><ResponsiveContainer><LineChart data={p.projection}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="year" tickFormatter={(y) => `ano ${y}`} /><YAxis width={100} tickFormatter={(v) => brl(v)} /><Tooltip formatter={(v) => brl(Number(v))} labelFormatter={(y) => `ano ${y}`} /><Legend />
          {([["pessimista", "#b91c1c"], ["base", "#8b5cf6"], ["otimista", "#15803d"], ["invested", "#9ca3af"]] as const).map(([k, c]) => <Line key={k} dataKey={k} name={k === "invested" ? "você colocou" : k} stroke={c} strokeWidth={2} dot={false} isAnimationActive={false} />)}</LineChart></ResponsiveContainer></div>
        <table><thead><tr><th>Ano</th><th>Você colocou</th><th>Pessimista</th><th>Base</th><th>Otimista</th><th>IR na base</th><th>Você colocou em dinheiro de hoje</th><th>Base em dinheiro de hoje</th><th>Pessimista em dinheiro de hoje</th></tr></thead>
          <tbody>{p.projection.filter((r) => r.year <= 5 || r.year % 5 === 0 || r.year === p.projection.length).map((r) => <tr key={r.year}><td>{r.year}</td><td>{brl(r.invested)}</td><td className={r.pessimista < r.invested ? "negativo" : ""}>{brl(r.pessimista)}</td><td><b>{brl(r.base)}</b></td><td>{brl(r.otimista)}</td><td>{brl(r.tax)}</td><td>{brl(r.invested_today)}</td><td>{brl(r.base_today)}</td><td className={r.pessimista_today < r.invested_today ? "negativo" : ""}>{brl(r.pessimista_today)}</td></tr>)}</tbody></table>
        <p className="muted">Valores já sem o IR se você resgatasse naquele ano: renda fixa pela tabela regressiva, ações, exterior e cripto a 15%, FIIs com rendimento isento e 20% sobre a valorização da cota; custódia de 0,2% em IPCA+ e prefixado. Não inclui corretagem, IOF de câmbio nem isenções para vendas pequenas. Juros e inflação seguem o Focus enquanto houver; depois usam o longo prazo. Retorno médio ao ano (pessimista / base / otimista): {Object.entries(p.rates).map(([k, r]) => `${k}: ${r.map((x) => pct(x, 1)).join(" / ")}`).join("; ")}.</p>

        <TaxInfo classes={[...p.allocation.map((a) => a.asset_class), ...(p.reserve ? ["reserva"] : [])]} />

        {Object.keys(p.history).length > 0 ? <>
          <h3>O que o histórico mostra</h3>
          <table><thead><tr><th>Índice</th><th>Ao ano</th><th>Acima da inflação</th><th>Maior queda</th><th>Pior 12 meses</th><th>Melhor 12 meses</th><th>10 anos: ruim / típico / bom (acima da inflação)</th></tr></thead>
            <tbody>{Object.entries(p.history).map(([k, h]) => <tr key={k}><td><b>{HISTORY_NAMES[k] ?? k}</b><div className="muted">{h.since} a {h.until}</div></td><td>{pct(h.nominal)}</td><td>{pct(h.real)}</td><td>{pct(h.max_drop)}</td><td>{pct(h.worst_12m)}</td><td>{pct(h.best_12m)}</td><td>{pct(h.p10)} / {pct(h.p50)} / {pct(h.p90)}</td></tr>)}</tbody></table>
          <p className="muted">Fechamentos mensais (Banco Central e Yahoo), então quedas dentro do mês não aparecem. O S&P 500 aqui não inclui dividendos. FIIs e cripto não têm histórico longo nesta análise: os retornos deles são hipóteses. Em ações e exterior a projeção é mais contida que o histórico: o típico é puxado para 5% acima da inflação (no máximo 6%) e o pessimista nunca supera a inflação. O passado não garante o futuro.</p>
        </> : <p className="err">Histórico longo indisponível agora: a projeção usou hipóteses fixas.</p>}

        {p.pgbl && <><h3>Desconto no IR com PGBL</h3><p>Com declaração completa e contribuindo ao INSS, aplicar até <b>{brl(p.pgbl.limit_year)}</b> por ano em PGBL reduz o IR em cerca de <b>{brl(p.pgbl.refund_year)}</b> (considerando a faixa de 27,5%). Há IR no resgate, e essa conta não entra na projeção acima.</p></>}

        <h3>Como diversificar</h3>
        <table><thead><tr><th>Classe</th><th>Plano</th><th>Sua carteira hoje</th><th>Ação</th></tr></thead>
          <tbody>{p.diversification.map((d) => <tr key={d.label}><td>{d.label}</td><td>{pct(d.target)}</td><td>{d.current === null ? "—" : pct(d.current)}</td><td>{d.action ?? "—"}</td></tr>)}</tbody></table>
        {p.diversification.every((d) => d.current === null) && <p className="muted">Importe seu extrato da B3 na tela Carteira para comparar o plano com o que você já tem.</p>}
      </>)}

      <EvaluateStocks />
    </>
  );
}
