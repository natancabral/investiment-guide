import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, brl, num, pct, post } from "../api";
import BuyTable, { type Item } from "../components/BuyTable";
import FixedIncomeOptions from "../components/FixedIncomeOptions";
import { FEE, PRODUCT } from "../components/Institutions";
import TaxInfo from "../components/TaxInfo";
import { incomeFor } from "../income";
import { Link } from "react-router-dom";
import MoneyInput from "../components/MoneyInput";
import PlanRules from "../components/PlanRules";
import ExportMenu from "../components/ExportMenu";
import PlanHistory, { type PlanRun } from "../components/PlanHistory";
import { useChartColors } from "../theme";
import Download from "../components/Download";
import { EvaluateButton } from "../components/EvaluateModal";

interface Hist { since: string; until: string; nominal: number; real: number; volatility: number; max_drop: number; worst_12m: number; best_12m: number; window_years: number; p10: number; p50: number; p90: number }
interface Plan {
  allocation: { asset_class: string; label: string; weight: number; risk: string; why: string }[];
  reserve: { share: number; from_initial: number; monthly: number } | null;
  today: Item[]; monthly: Item[]; warnings: string[]; price_date: string | null;
  projection: { year: number; invested: number; pessimista: number; base: number; otimista: number; base_today: number; invested_today: number; pessimista_today: number; tax: number; reserve: number; pgbl: number }[];
  rates: Record<string, [number, number, number]>;
  history: Record<string, Hist>;
  pgbl: { limit_year: number; refund_year: number; marginal: number; monthly?: number; used?: boolean; final_with?: number; final_without?: number; gain?: number;
    ir?: { source: "perfil" | "renda"; profile_id: number | null; profile_label: string; year: number; rules_year: number; limit_year: number; already: number; break_even: number | null; best_now: string; pending: string[] } } | null;
  portfolio: { have: number; ignored: number; groups: { group: string; target: number; before: number; after: number; buy: number }[] } | null;
  fii_paper_share: number; fii_etf_share?: number; rules_unchecked?: number; run_id?: number | null;
  ai: { error?: string; adjust?: Record<string, number>; applied?: Record<string, number> | null; before?: Record<string, number>;
    reasons?: { classe: string; motivo: string; dado: string; ia?: string }[]; summary?: string; provider?: string; model?: string; news?: number;
    views?: { provider: string; model?: string; adjust?: Record<string, number>; summary?: string; error?: string }[];
    agreement?: Record<string, { up: number; down: number; same: number }>; method?: string | null } | null;
  where: {
    products: string[]; with_fees: number; total: number;
    ranking: { slug: string; name: string; kind: string; site: string; fees_url: string | null; paid: number; covered: number;
      missing: string[]; total_assets: number | null; bc_name: string | null; bc_since: string | null;
      fees: { product: string; fee_type: string; value_text: string; is_free: boolean; b3?: boolean }[] }[];
  };
  diversification: { label: string; target: number; current: number | null; action: string | null }[];
  monte_carlo: { paths: number; prob_real_gain: number; prob_nominal_loss: number; years: { year: number; p10: number; p50: number; p90: number }[];
    max_drop: { p50: number; p90: number }; prob_drop_over_limit: number | null } | null;
  stress: { name: string; detail: string; drop: number; by_class: Record<string, number> }[];
  fit: { limit: number; before: number; after: number; changes: string[] } | null;
  market_note: { text: string; ipca_real: number; neutral: number; moved: number } | null;
  macro_path: { year: number; ipca: number; selic: number }[];
  bond_risk?: { bond: string; maturity: string; rate: number; business_days: number; duration: number; modified_duration: number;
    convexity: number; dv01_per_1000: number; up_1pp: number; down_1pp: number; implied_vna?: number }[];
  fii_valuation?: { symbol: string; kind: string; price: number; dy_12m: number; pvp: number | null; bazin_ceiling: number;
    margin_to_ceiling: number; reference: string; reference_rate: number | null; premium: number | null; month: string | null; price_date?: string | null }[];
  fgts?: null | { deposito_ano: number; deposito_mensal: number; saldo_hoje: number; saldo_informado: boolean; anos: { year: number; saldo: number; saldo_today: number }[]; final: { year: number; saldo: number; saldo_today: number } | null };
  retirement_income?: { year: number; rates: { rate: number; p10: number; p50: number; p90: number }[] } | null;
  ipca_ladder?: { amount: number; rate: number; duration: number; up_1pp: number;
    rungs: { bond: string; maturity: string; rate: number; weight: number; amount: number; duration: number; up_1pp: number }[];
    single: { bond: string; duration: number; up_1pp: number; rate: number } } | null;
}
interface Explain { text: string; provider: string; model: string; news: number }

const GROUP_NAMES: Record<string, string> = { reserva: "Pós-fixado / reserva", renda_fixa_longa: "Renda fixa (IPCA+ e prefixado)", acoes_brasil: "Ações Brasil", fiis: "Fundos imobiliários", exterior: "Exterior", cripto: "Cripto" };
const HISTORY_NAMES: Record<string, string> = { cdi: "Juros (CDI)", ibov: "Ações (Ibovespa)", sp500_brl: "EUA (S&P 500 em reais)" };
const RESERVE_PCT: Record<string, number> = { conservador: 30, moderado: 20, arrojado: 10 };
const STORAGE = "plano-de-acao";
// IAs que podem analisar o plano (as mesmas da tela IA); a escolha fica salva com as outras respostas
const AIS: [string, string][] = [["claude", "Claude (Anthropic)"], ["openai", "ChatGPT (OpenAI)"], ["openrouter", "OpenRouter"], ["ollama", "Ollama (local)"]];
const AI_NAME = Object.fromEntries(AIS.map(([k, v]) => [k, v.split(" (")[0]]));
const pp = (d: number) => `${d > 0 ? "+" : ""}${(d * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} p.p.`;
const EMPTY = {
  has_initial: "sim", initial: 10000 as number | "", monthly: 1000 as number | "", horizon_years: 10, reserve: "nao", reserve_pct: "" as number | "",
  profile: "", drop_reaction: "espero", max_drop: "" as string, exterior: "pouco", exterior_via: "b3", cripto: "nao", gross_income: "" as number | "", pgbl: "nao", ir_profile_id: "auto" as number | "auto" | "nenhum", use_portfolio: "sim", ai: "sim",
  ai_providers: [] as string[],
};
type Form = typeof EMPTY;
/** Respostas enviadas ao /plan (guardadas no histórico) de volta para o formulário */
const fromBody = (b: Record<string, any>): Form => ({
  ...EMPTY, ...Object.fromEntries(Object.entries(b).filter(([k]) => k in EMPTY)),
  has_initial: b.initial > 0 ? "sim" : "nao", initial: b.initial > 0 ? b.initial : EMPTY.initial,
  reserve: b.reserve ? "sim" : "nao", reserve_pct: b.reserve_pct == null ? "" : Math.round(b.reserve_pct * 100),
  max_drop: b.max_drop == null ? "nao_sei" : String(Math.round(b.max_drop * 100)), cripto: b.cripto ? "sim" : "nao",
  gross_income: b.gross_income || "", pgbl: b.pgbl ? "sim" : "nao", ir_profile_id: b.ir_profile_id ?? "nenhum", use_portfolio: b.use_portfolio === false ? "nao" : "sim",
  ai: b.ai ? "sim" : "nao", ai_providers: b.ai_providers ?? [],
});

const saved = (): Form => {
  try { return { ...EMPTY, ...JSON.parse(localStorage.getItem(STORAGE) ?? "{}") }; } catch { return EMPTY; }
};
/** 2026-12-21 -> 21/12/2026; 2026-11 -> 11/2026 */
const br = (iso: string | null | undefined) => { if (!iso) return "—"; const [y, m, d] = iso.slice(0, 10).split("-"); return d ? `${d}/${m}/${y}` : `${m}/${y}`; };
const assets = (v: number) => v >= 1e12 ? `R$ ${(v / 1e12).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} tri` : v >= 1e9 ? `R$ ${Math.round(v / 1e9).toLocaleString("pt-BR")} bi` : `R$ ${Math.max(1, Math.round(v / 1e6)).toLocaleString("pt-BR")} mi`;
const riskClass = (r: string) => (r === "baixo" ? "positivo" : r === "médio" ? "running" : "negativo");
const Risk = ({ r }: { r: string }) => <span className={`pill ${riskClass(r)}`}>risco {r}</span>;

function SavePlan({ p, answers }: { p: Plan; answers: unknown }) {
  const qc = useQueryClient();
  const save = useMutation({ onSuccess: () => qc.invalidateQueries({ queryKey: ["plan-runs"] }), mutationFn: () => post<{ id: number; alerts_created: number }>("/plan/snapshot", {
    answers, run_id: p.run_id ?? null, allocation: p.allocation.map((a) => ({ asset_class: a.asset_class, weight: a.weight })), monthly: p.monthly,
    fii_symbols: [...new Set([...p.today, ...p.monthly].filter((i) => i.asset_class === "fiis").map((i) => i.name))],
    ipca_bond: p.bond_risk?.find((b) => b.bond.startsWith("Tesouro IPCA+")) ? { bond: p.bond_risk.find((b) => b.bond.startsWith("Tesouro IPCA+"))!.bond } : null,
  }) });
  return (
    <div className="card"><b>Vai seguir este plano?</b> Salve-o como plano do mês para comparar com o que você comprar e receber alertas de preço-teto dos FIIs e do IPCA+ da lista.
      <div className="row" style={{ marginTop: 8 }}>
        <button type="button" onClick={() => save.mutate()} disabled={save.isPending || save.isSuccess}>{save.isPending ? "Salvando…" : save.isSuccess ? "Plano do mês salvo" : "Salvar como plano do mês"}</button>
        {save.isSuccess && <span className="muted">{save.data.alerts_created ? `${save.data.alerts_created} alerta(s) criado(s). ` : ""}<Link to="/compras">Registrar compras e ver alertas</Link> · <Link to="/ordens">Gerar as ordens deste plano</Link></span>}
        {save.isError && <span className="err">{(save.error as Error).message}</span>}
      </div>
    </div>
  );
}

function AlertButton({ body }: { body: { symbol: string; kind: string; rule: string; threshold: number } }) {
  const add = useMutation({ mutationFn: () => post("/alerts", body) });
  return <button type="button" className="link small" onClick={() => add.mutate()} disabled={add.isPending || add.isSuccess}
    title="Avisa na tela Início e por e-mail quando o critério for atendido">{add.isSuccess ? "alerta criado" : "criar alerta"}</button>;
}

function Question({ label, children }: { label: string; children: ReactNode }) {
  return <label className="f q"><span>{label}</span>{children}</label>;
}

export default function ActionPlan() {
  const c = useChartColors();
  const [f, setF] = useState<Form>(saved);
  const [picked, setPicked] = useState<Item | null>(null);
  // perfis do questionário de IR (do ano mais novo para o mais antigo): "auto" usa o principal (não cenário)
  // do ano atual; sem ele, o mais recente salvo
  const irProfiles = useQuery({ queryKey: ["ir-profiles", "all"], queryFn: () => api<{ id: number; year: number; label: string; scenario: boolean }[]>("/ir/profiles") });
  const thisYear = new Date().getFullYear();
  const irPick = (v: Form["ir_profile_id"]) => {
    if (v === "nenhum") return null;
    const list = irProfiles.data ?? [];
    if (v !== "auto") return list.some((p) => p.id === v) ? v : null;
    return (list.find((p) => p.year === thisYear && !p.scenario) ?? list.find((p) => !p.scenario) ?? list[0])?.id ?? null;
  };
  const toBody = ({ has_initial, cripto, reserve, reserve_pct, gross_income, max_drop, pgbl, use_portfolio, ai, ai_providers, ir_profile_id, ...body }: Form) => ({
    ...body, ir_profile_id: irPick(ir_profile_id), ai: ai === "sim", ai_providers: ai === "sim" ? ai_providers : [], pgbl: pgbl === "sim" && Number(gross_income) > 0, use_portfolio: use_portfolio === "sim", max_drop: max_drop === "" || max_drop === "nao_sei" ? null : +max_drop / 100, initial: has_initial === "sim" ? body.initial : 0, cripto: cripto === "sim", reserve: reserve === "sim",
    reserve_pct: reserve_pct === "" ? null : reserve_pct / 100, gross_income: gross_income || 0,
  });
  const qc = useQueryClient();
  // plano antigo aberto do histórico: mostra o resultado guardado, sem recalcular
  const [viewing, setViewing] = useState<PlanRun | null>(null);
  const plan = useMutation({ mutationFn: (form: Form) => post<Plan>("/plan", toBody(form)),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["plan-runs"] }) });
  const explain = useMutation({ mutationFn: (form: Form) => post<Explain>("/plan/explain", toBody(form)) });
  const set = (k: keyof Form, v: string | number | string[]) => { setF({ ...f, [k]: v }); setViewing(null); plan.reset(); explain.reset(); };
  const open = (run: PlanRun) => {
    setF(fromBody(run.answers)); setViewing(run); plan.reset(); explain.reset();
    page.current?.scrollIntoView({ behavior: "smooth" });
  };
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<Record<string, { available?: boolean; model?: string }>>("/llm/status"), enabled: f.ai === "sim" });
  const toggleAi = (k: string) => set("ai_providers", f.ai_providers.includes(k) ? f.ai_providers.filter((x) => x !== k) : [...f.ai_providers, k]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    try { localStorage.setItem(STORAGE, JSON.stringify(f)); } catch { /* sem armazenamento: só não lembra */ }
    setViewing(null);
    plan.mutate(f);
    explain.reset();
  };
  const money = (k: "initial" | "monthly", label: string) => (
    <Question label={label}><MoneyInput required value={f[k]} onChange={(v) => set(k, v)} /></Question>
  );
  const choice = (k: keyof Form, label: string, options: [string | number, string][]) => (
    <Question label={label}>
      <select required value={f[k]} onChange={(e) => set(k, k === "horizon_years" ? +e.target.value : e.target.value)}>
        {(k === "profile" || k === "max_drop") && <option value="" disabled>Escolha…</option>}
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </Question>
  );
  const page = useRef<HTMLDivElement>(null);
  const p: Plan | undefined = viewing ? { ...(viewing.result as Plan), run_id: viewing.id } : plan.data;

  return (
    <div ref={page}>
      <div className="page-head"><h2>Plano de Ação</h2><div className="row">
        {p?.run_id && <Download className="sec" href={`/api/plan/runs/${p.run_id}/json`} fallbackName="plano.json" title="Respostas, resultado completo e cenário do dia">Baixar JSON</Download>}
        <ExportMenu target={page} name="plano-de-acao" /></div></div>
      <p className="sub">Responda às perguntas para ver uma carteira modelo, o que comprar e uma projeção de até 30 anos. A divisão parte do seu perfil e se ajusta ao juro real do Tesouro de hoje; a projeção usa o Focus, os títulos à venda, os impostos e custos da tabela abaixo e mil cenários sorteados do histórico. É um simulador educacional: não é uma recomendação e não garante lucro.</p>

      <form className="card form" onSubmit={submit}>
        {choice("profile", "Qual é o seu perfil?", [["conservador", "Conservador: não quero perder dinheiro"], ["moderado", "Intermediário: aceito oscilar um pouco"], ["arrojado", "Arrojado: quero arriscar"]])}
        {choice("max_drop", "Quanto você aguenta ver a carteira cair sem vender?", [["5", "Até 5%"], ["10", "Até 10%"], ["15", "Até 15%"], ["20", "Até 20%"], ["30", "Até 30%"], ["nao_sei", "Não sei / não quero limite"]])}
        {choice("horizon_years", "Quando pretende usar o dinheiro?", [1, 2, 3, 4, 5, 10, 15, 20, 25, 30].map((y) => [y, `Em ${y} ${y === 1 ? "ano" : "anos"}`]))}
        {choice("has_initial", "Vai fazer um investimento inicial?", [["sim", "Sim"], ["nao", "Não, só aportes mensais"]])}
        {f.has_initial === "sim" && money("initial", "Quanto vai investir agora?")}
        {money("monthly", "Quanto vai investir por mês?")}
        {choice("reserve", "Quer separar uma reserva pessoal?", [["nao", "Não, invisto tudo"], ["sim", "Sim, guardar uma parte"]])}
        {f.reserve === "sim" && <Question label="Quanto guardar? (% do valor investido)"><input type="number" min={1} max={90} value={f.reserve_pct} placeholder={`sugerido: ${RESERVE_PCT[f.profile] ?? 20}%`} onChange={(e) => set("reserve_pct", e.target.value === "" ? "" : +e.target.value)} /></Question>}
        {choice("exterior", "Quer investir fora do país?", [["nao", "Não"], ["pouco", "Um pouco"], ["bastante", "Bastante"]])}
        {f.exterior !== "nao" && choice("exterior_via", "Como investir fora?", [["b3", "ETF na bolsa brasileira"], ["fora", "Conta em corretora no exterior"]])}
        {choice("cripto", "Quer uma aposta em cripto?", [["nao", "Não"], ["sim", "Sim, uma parte pequena"]])}
        {(irProfiles.data?.length ?? 0) > 0 && <Question label="Usar meu perfil do Imposto de Renda no PGBL?">
          <select value={String(f.ir_profile_id)} onChange={(e) => set("ir_profile_id", e.target.value === "auto" || e.target.value === "nenhum" ? e.target.value : +e.target.value)}>
            <option value="auto">Sim, o principal ({irProfiles.data!.find((p) => p.id === irPick("auto"))?.label})</option>
            {irProfiles.data!.map((p) => <option key={p.id} value={p.id}>{p.year} · {p.label || `Perfil ${p.id}`}{p.scenario ? " (cenário)" : ""}</option>)}
            <option value="nenhum">Não, usar só a renda abaixo</option>
          </select></Question>}
        {irPick(f.ir_profile_id) == null && <>
          <Question label="Renda bruta mensal (opcional, para o desconto de IR do PGBL)"><MoneyInput value={f.gross_income} placeholder="0" onChange={(v) => set("gross_income", v)} /></Question>
          {Number(f.gross_income) > 0 && choice("pgbl", "Contribui ao INSS e quer avaliar o PGBL?", [["nao", "Não (ou não sei)"], ["sim", "Sim: avaliar o PGBL no plano"]])}
          <p className="muted small full">Para uma conta mais precisa (INSS, dependentes, saúde, MEI e o que já aportou), responda o <Link to="/irpf">questionário do Imposto de Renda</Link>.</p>
        </>}
        {f.has_initial === "sim" && choice("use_portfolio", "Descontar o que já tenho na carteira importada?", [["sim", "Sim: comprar o que falta"], ["nao", "Não: dividir tudo pelos percentuais"]])}
        {choice("ai", "Usar a análise da IA com o cenário de hoje?", [["sim", "Sim: a IA lê notícias e números do dia e ajusta os percentuais"], ["nao", "Não: só o cálculo"]])}
        {f.ai === "sim" && <fieldset className="full" style={{ border: 0, padding: 0, margin: 0 }}>
          <span className="muted small">Quais IAs analisam o plano? Escolha uma ou mais: cada uma analisa sozinha, os ajustes são juntados pela média e a primeira escreve o resumo conjunto. Sem escolha, vale a ordem da tela IA.</span>
          <div className="pills" style={{ marginTop: 4 }}>{AIS.map(([k, name]) => { const st = llm.data?.[k]; const off = llm.data != null && !st?.available; return (
            <label key={k} className="tag" title={off ? "O teste de conexão falhou (sem chave ou fora do ar): pode escolher, mas talvez não responda. Configure na tela IA." : st?.model ?? ""} style={{ opacity: off ? 0.6 : 1, cursor: "pointer" }}>
              <input type="checkbox" checked={f.ai_providers.includes(k)} onChange={() => toggleAi(k)} /> <span>{name}{st?.model ? ` · ${st.model}` : ""}{off ? " (não confirmada)" : ""}</span>
            </label>); })}</div>
          {f.ai_providers.length > 1 && <span className="muted small">Com {f.ai_providers.length} IAs a consulta leva mais tempo: elas rodam ao mesmo tempo, e depois uma delas junta os textos.</span>}
        </fieldset>}
        <div className="full"><button disabled={plan.isPending}>{plan.isPending ? (f.ai === "sim" ? `Calculando e consultando ${f.ai_providers.length > 1 ? `${f.ai_providers.length} IAs` : "a IA"}… (pode levar ${f.ai_providers.length > 1 ? "alguns minutos" : "1 minuto"})` : "Calculando…") : "Montar meu plano"}</button></div>
      </form>
      {plan.isError && <p className="err">Não foi possível montar o plano: {plan.error.message}</p>}
      <PlanHistory current={p?.run_id ?? null} onOpen={open} onDeleted={(id) => viewing?.id === id && setViewing(null)} />
      {viewing && <div className="card warn"><b>Plano guardado em {new Date(viewing.created_at).toLocaleString("pt-BR")}{viewing.label ? ` · ${viewing.label}` : ""}.</b>{" "}
        Os números são os daquele dia{viewing.market?.price_date ? ` (preços de ${br(viewing.market.price_date)})` : ""}; o formulário acima voltou às respostas usadas. Mude uma resposta ou clique em "Montar meu plano" para calcular com o cenário de hoje.
        {" "}<button type="button" className="link" onClick={() => setViewing(null)}>Fechar</button></div>}

      {p && (<>
        <SavePlan key={p.run_id ?? "novo"} p={p} answers={toBody(f)} />
        {p.warnings.length > 0 && <div className="card warn"><b>Atenção</b><ul>{p.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
        {p.reserve && <div className="card warn"><b>Guarde {pct(p.reserve.share, 0)} como reserva</b>: {p.reserve.from_initial > 0 && <>{brl(p.reserve.from_initial)} do investimento inicial{p.reserve.monthly > 0 && " e "}</>}{p.reserve.monthly > 0 && <>{brl(p.reserve.monthly)} por mês</>}. No fim do prazo ela vale cerca de {brl(p.projection.at(-1)!.reserve)}.</div>}

        <h3>Que porcentagem investir em cada coisa</h3>
        <p className="muted">{p.reserve ? "Divide o dinheiro que sobra depois de separar a reserva." : "Divide todo o dinheiro investido."}</p>
        {p.fit && <div className={`card ${p.fit.after > p.fit.limit + 0.001 ? "warn" : ""}`}><b>Ajustado à queda que você aguenta ({pct(p.fit.limit, 0)}).</b> {p.fit.changes.length === 0
          ? <>A carteira padrão já cabe: no pior teste de estresse ela cai {pct(p.fit.before, 0)}.</>
          : <>No pior teste de estresse a carteira cairia {pct(p.fit.before, 0)}; com os ajustes abaixo, cai {pct(p.fit.after, 0)}.<ul>{p.fit.changes.map((c) => <li key={c}>{c}</li>)}</ul>Cair menos custa retorno: compare a projeção com a resposta "Não sei".</>}</div>}
        {p.market_note && <div className="card"><b>Ajuste pelo cenário de hoje.</b> {p.market_note.text} Se o juro real cair, a carteira volta para perto da divisão padrão do perfil.</div>}
        {p.ai && !p.ai.error ? <div className="card">
          <b>Análise da IA com o cenário de hoje</b>
          {p.ai.summary && p.ai.summary.replace(/\*\*/g, "").split(/\n\s*\n/).map((t, i) => <p key={i}>{t}</p>)}
          {p.ai.applied && Object.keys(p.ai.applied).length > 0 ? <>
            <table><thead><tr><th>Classe</th><th>Cálculo</th><th>Ajuste {p.ai.method ? "final (média)" : "da IA"}</th>{p.ai.agreement && (p.ai.views?.length ?? 0) > 1 && <th>IAs</th>}<th>Motivo</th></tr></thead>
              <tbody>{Object.entries(p.ai.applied).map(([c, d]) => { const rs = p.ai!.reasons?.filter((x) => x.classe === c) ?? []; const ag = p.ai!.agreement?.[c]; return (
                <tr key={c}><td>{p.allocation.find((a) => a.asset_class === c)?.label ?? c}</td><td>{pct(p.ai!.before?.[c] ?? 0)}</td>
                  <td className={d > 0 ? "positivo" : "negativo"}>{pp(d)}</td>
                  {p.ai!.agreement && (p.ai!.views?.length ?? 0) > 1 && <td className="muted small">{ag ? [ag.up && `${ag.up} subiu`, ag.down && `${ag.down} baixou`, ag.same && `${ag.same} manteve`].filter(Boolean).join(" · ") : "—"}</td>}
                  <td className="muted small">{rs.length ? rs.map((r, n) => <div key={n}>{r.ia && <b>{AI_NAME[r.ia] ?? r.ia}: </b>}{r.motivo}{r.dado && <> <i>({r.dado})</i></>}</div>) : c === "selic" ? "Recebe ou cede a diferença dos outros ajustes." : "—"}</td></tr>); })}</tbody></table>
            <p className="muted small">Os percentuais da tabela abaixo já incluem esses ajustes (e, depois deles, o limite de queda que você informou).</p>
          </> : <p className="muted">A IA não viu motivo para mudar a divisão hoje.</p>}
          {(p.ai.views?.length ?? 0) > 1 && <>
            <p className="muted small"><b>O que cada IA propôs</b> (os ajustes finais são a média de quem respondeu; quem não mexeu numa classe conta como zero):</p>
            <table><thead><tr><th>IA</th><th>Ajustes propostos</th><th>Análise</th></tr></thead>
              <tbody>{p.ai.views!.map((v) => <tr key={v.provider}><td><b>{AI_NAME[v.provider] ?? v.provider}</b>{v.model && <div className="muted small">{v.model}</div>}</td>
                <td className="small">{v.error ? <span className="err">não respondeu</span> : Object.keys(v.adjust ?? {}).length ? Object.entries(v.adjust!).map(([c, d]) => `${p.allocation.find((a) => a.asset_class === c)?.label ?? c} ${pp(d)}`).join(" · ") : "nenhum"}</td>
                <td className="muted small">{v.error ?? (v.summary ? <details><summary>ler</summary>{v.summary.replace(/\*\*/g, "").split(/\n\s*\n/).map((t, i) => <p key={i}>{t}</p>)}</details> : "—")}</td></tr>)}</tbody></table>
          </>}
          <p className="muted small">Escrito por IA ({p.ai.provider}{p.ai.model ? ` · ${p.ai.model}` : ""}) com os números do dia e {p.ai.news} notícias recentes. Cada ajuste é limitado a 10 pontos e a IA não cria taxas nem preços. O resultado pode mudar a cada consulta, conforme o cenário e as notícias. Simulador educacional: não é uma recomendação de investimento.</p>
        </div> : <>{p.ai?.error && <p className="err">A análise da IA não respondeu ({p.ai.error}); o plano abaixo é só o cálculo.</p>}
          <div className="card">
          <b>O que o cenário do Brasil está dizendo</b>
          {explain.data ? <>{explain.data.text.replace(/\*\*/g, "").split(/\n\s*\n/).map((t, i) => <p key={i}>{t}</p>)}<p className="muted small">Texto escrito por IA ({explain.data.provider}{explain.data.model ? ` · ${explain.data.model}` : ""}) a partir dos números do plano e de {explain.data.news} notícias recentes. Os números vêm do cálculo, não da IA.</p></>
            : <p className="muted">A IA lê a Selic, a inflação, o Focus, os títulos de hoje, as notícias recentes e o resultado do plano, e explica o porquê da divisão. Ela não cria números.</p>}
          {!explain.data && <button disabled={explain.isPending} onClick={() => explain.mutate(f)}>{explain.isPending ? "Escrevendo…" : "Explicar com IA"}</button>}
          {explain.isError && <p className="err">{explain.error.message}</p>}
        </div></>}
        <table><thead><tr><th>Onde</th><th style={{ width: "22%" }}>Percentual</th><th>Risco</th><th>Por quê</th></tr></thead>
          <tbody>{p.allocation.map((a) => (
            <tr key={a.asset_class}><td><b>{a.label}</b></td>
              <td>{pct(a.weight)}<div className="bar"><div style={{ width: pct(a.weight).replace(",", ".") }} /></div></td>
              <td><Risk r={a.risk} /></td><td className="muted">{a.why}</td></tr>
          ))}</tbody></table>

        <h3>Testes de estresse: quanto a carteira cairia de uma vez</h3>
        <table><thead><tr><th>Cenário</th><th>O que acontece</th><th>Queda da carteira</th>{f.has_initial === "sim" && Number(f.initial) > 0 && <th>Sobre o investimento inicial</th>}<th>Por classe</th></tr></thead>
          <tbody>{p.stress.map((st) => (
            <tr key={st.name}><td><b>{st.name}</b></td><td className="muted">{st.detail}</td>
              <td className={`num ${p.fit && -st.drop > p.fit.limit + 0.001 ? "negativo" : ""}`}><b>{pct(-st.drop, 1)}</b></td>
              {f.has_initial === "sim" && Number(f.initial) > 0 && <td className="num">{brl(Number(f.initial) * st.drop)}</td>}
              <td className="muted small">{Object.entries(st.by_class).filter(([, v]) => v !== 0).map(([c, v]) => `${p.allocation.find((a) => a.asset_class === c)?.label ?? c} ${pct(v, 0)}`).join(" · ") || "—"}</td></tr>
          ))}</tbody></table>
        {!!p.bond_risk?.length && <>
          <h4>Risco dos títulos do plano (por R$ 1.000 aplicados)</h4>
          <table><thead><tr><th>Título</th><th>Taxa</th><th>Dias úteis</th><th>Duration</th><th>Se o juro subir 1 ponto</th><th>Se cair 1 ponto</th><th>DV01</th></tr></thead>
            <tbody>{p.bond_risk.map((b) => <tr key={b.bond}><td><b>{b.bond}</b> <AlertButton body={{ symbol: b.bond, kind: b.bond.startsWith("Tesouro IPCA+") ? "ipca" : "pre", rule: b.bond.startsWith("Tesouro IPCA+") ? "real_rate_min" : "rate_min", threshold: b.rate }} />{b.implied_vna != null && <div className="muted small">VNA implícito no preço: {brl(b.implied_vna)}</div>}</td>
              <td className="num">{pct(b.rate, 2)}</td><td className="num">{b.business_days.toLocaleString("pt-BR")}</td>
              <td className="num">{num(b.duration, 1)} anos<div className="muted small">modificada {num(b.modified_duration, 1)}</div></td>
              <td className="num negativo">{pct(b.up_1pp, 1)}</td><td className="num positivo">+{pct(b.down_1pp, 1)}</td><td className="num">{brl(b.dv01_per_1000, 2)}</td></tr>)}</tbody></table>
          <p className="muted small">Título sem cupom: preço = VNA ÷ (1 + taxa)^(dias úteis/252), com calendário de feriados nacionais. A queda com +1 ponto é a conta exata; a duration modificada dá a aproximação e o DV01 é quanto o preço muda por 0,01 ponto de juro. A diferença entre subir e cair é a convexidade.</p>
        </>}
        {p.ipca_ladder && <>
          <h4>Alternativa: escada de IPCA+ ({brl(p.ipca_ladder.amount)})</h4>
          <p>Em vez de um título só, dividir o IPCA+ em {p.ipca_ladder.rungs.length} vencimentos até o fim do prazo. A duration cai de <b>{num(p.ipca_ladder.single.duration, 1)}</b> para <b>{num(p.ipca_ladder.duration, 1)} anos</b>, e a queda do extrato com +1 ponto de juro vai de <b className="negativo">{pct(p.ipca_ladder.single.up_1pp, 1)}</b> para <b className="negativo">{pct(p.ipca_ladder.up_1pp, 1)}</b>. {p.ipca_ladder.rate < p.ipca_ladder.single.rate ? <>Em troca, a taxa média cai para IPCA + {pct(p.ipca_ladder.rate, 2)} (o mais longo paga IPCA + {pct(p.ipca_ladder.single.rate, 2)})</> : <>Hoje a taxa média até fica maior, IPCA + {pct(p.ipca_ladder.rate, 2)} contra IPCA + {pct(p.ipca_ladder.single.rate, 2)} do mais longo</>}; o custo é que o dinheiro que vence antes precisa ser reaplicado à taxa da época.</p>
          <table><thead><tr><th>Degrau</th><th>Vence em</th><th>Taxa</th><th>Valor</th><th>Duration</th><th>Se o juro subir 1 ponto</th></tr></thead>
            <tbody>{p.ipca_ladder.rungs.map((r) => <tr key={r.bond}><td><b>{r.bond}</b></td><td>{r.maturity.split("-").reverse().join("/")}</td><td className="num">IPCA + {pct(r.rate, 2)}</td><td className="num">{brl(r.amount)}</td><td className="num">{num(r.duration, 1)} anos</td><td className="num negativo">{pct(r.up_1pp, 1)}</td></tr>)}</tbody></table>
        </>}
        <p className="muted">A reserva e o Tesouro Selic quase não oscilam. IPCA+ e prefixado caem de preço quando os juros sobem, e mais quanto mais longe for o vencimento. Levando até o vencimento você recebe a taxa contratada, mas no meio do caminho o extrato mostra a queda. Crises no Brasil costumam juntar bolsa caindo e juros subindo.</p>

        {p.portfolio && <div className="card"><b>Considerando a carteira que você já tem ({brl(p.portfolio.have)}).</b> O investimento inicial vai primeiro para o que está abaixo da meta; nada é vendido.{p.portfolio.ignored > 0 && <> Previdência e outros ({brl(p.portfolio.ignored)}) ficam fora da conta.</>}
          <table><thead><tr><th>Classe</th><th>Meta</th><th>Hoje</th><th>Depois da compra</th><th>Compra</th></tr></thead>
            <tbody>{p.portfolio.groups.map((g) => <tr key={g.group}><td>{GROUP_NAMES[g.group] ?? g.group}</td><td>{pct(g.target)}</td><td>{pct(g.before)}</td><td>{pct(g.after)}</td><td className="num">{brl(g.buy)}</td></tr>)}</tbody></table>
          <p className="muted small">Os aportes mensais seguem os percentuais. Para chegar mais perto da meta, direcione os próximos aportes para as classes que ainda estão abaixo.</p></div>}
        {p.today.length > 0 && <><h3>O que comprar hoje</h3><BuyTable items={p.today} onPick={setPicked} /></>}
        {p.monthly.length > 0 && <><h3>O que comprar a cada mês</h3><BuyTable items={p.monthly} onPick={setPicked} /></>}
        {picked && <FixedIncomeOptions cls={picked.asset_class} name={picked.name.split(" (")[0]} amount={picked.amount}
          horizonYears={f.horizon_years} onClose={() => setPicked(null)} />}
        <p className="muted">Na renda fixa, clique no nome do título para ver CDB, LCI, LCA e Tesouro que cabem no valor, com o lucro já sem IR e taxas. A lista completa fica em <Link to="/renda-fixa">Renda fixa: ofertas</Link>.</p>
        <p className="muted">Preços de fechamento até {br(p.price_date)}; confira na corretora antes de comprar. Para menos de 100 ações, use o mercado fracionário (código com F no final). Ações e FIIs saem só da sua lista acompanhada, ordenados pelo sinal de preço. Na análise, "inflação subir" usa 10% ao ano e "deflação" usa -1% ao ano, como exemplos; a coluna "É bom?" segue regras fixas, para estudo, e não é recomendação.</p>
        {[...p.today, ...p.monthly].some((i) => incomeFor(i.asset_class, i.name).pays) && <p className="muted"><b>Rendimentos:</b> os itens marcados "paga" depositam dinheiro na sua conta da corretora. Ele não volta sozinho para o investimento: junte ao aporte do mês seguinte e siga os percentuais acima. Os marcados "reinveste sozinho" já acumulam dentro do ativo.</p>}

        <h3>Onde comprar: taxas nos produtos do seu plano</h3>
        <p className="muted">Seu plano usa {p.where.products.map((x) => PRODUCT[x] ?? x).join(", ")}. A lista cruza esses produtos com as taxas de corretagem e custódia já salvas em <Link to="/instituicoes">Bancos e corretoras</Link> ({p.where.with_fees} de {p.where.total} instituições têm taxa lida para algum deles): primeiro quem publica taxa para mais produtos do plano, depois quem cobra menos; no empate, a de maior ativo total no Banco Central. A custódia de 0,20% ao ano da B3 no Tesouro Direto é igual em todas as corretoras (o Tesouro Selic é isento até R$ 10 mil): aparece quando a página cita, mas não conta como cobrança da instituição.</p>
        {p.where.ranking.length === 0 ? <p className="muted">Ainda não há taxas lidas para esses produtos. Use “Atualizar taxas” em <Link to="/instituicoes">Bancos e corretoras</Link>.</p> : (
          <table><thead><tr><th>#</th><th>Instituição</th><th>Taxas nos produtos do plano</th><th>Sem taxa publicada</th><th>Ativo total do grupo (BC)</th></tr></thead>
            <tbody>{p.where.ranking.map((r, n) => (
              <tr key={r.slug}>
                <td className="muted small">{n + 1}</td>
                <td style={{ minWidth: 150 }}><a href={`https://${r.site}`} target="_blank" rel="noreferrer"><b>{r.name}</b></a>
                  <div className="muted small">{r.paid === 0 ? "nenhuma cobrada" : `${r.paid} cobrada${r.paid > 1 ? "s" : ""}`}{r.fees_url && <> · <a href={r.fees_url} target="_blank" rel="noreferrer">fonte</a></>}</div></td>
                <td><div className="pills">{r.fees.map((f) => <span key={f.product + f.fee_type} className={`tag ${f.is_free ? "ok" : ""}`}>{PRODUCT[f.product] ?? f.product} · {FEE[f.fee_type] ?? f.fee_type}{f.b3 ? " (B3, igual em todas)" : ""}: {f.value_text}</span>)}</div></td>
                <td className="muted small">{r.missing.length ? r.missing.map((x) => PRODUCT[x] ?? x).join(", ") : "—"}</td>
                <td className="num" style={{ whiteSpace: "nowrap" }}>{r.total_assets == null ? "—" : assets(r.total_assets)}{r.total_assets != null && r.bc_name && <div className="muted small" style={{ whiteSpace: "normal" }}>{r.bc_name}</div>}</td>
              </tr>
            ))}</tbody></table>
        )}
        <p className="muted">“Sem taxa publicada” quer dizer que a página lida não citou o valor, não que a instituição não oferece o produto. Taxas como cada uma publica, sem impostos nem taxas da B3 que ela não cite. O ativo total é o do conglomerado no Banco Central (IF.data), que pode incluir o banco do grupo, e não só a corretora. Comparativo educacional, não é recomendação; confira na fonte antes de abrir conta.</p>

        <h3>Projeção ano a ano</h3>
        <div className="chartbox" style={{ height: 300 }}><ResponsiveContainer><LineChart data={p.projection}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="year" tickFormatter={(y) => `ano ${y}`} /><YAxis width={100} tickFormatter={(v) => brl(v)} /><Tooltip formatter={(v) => brl(Number(v))} labelFormatter={(y) => `ano ${y}`} /><Legend />
          {([["pessimista", c.down], ["base", c.main], ["otimista", c.up], ["invested", c.ref]] as const).map(([k, c]) => <Line key={k} dataKey={k} name={k === "invested" ? "você colocou" : k} stroke={c} strokeWidth={2} dot={false} isAnimationActive={false} />)}</LineChart></ResponsiveContainer></div>
        <table><thead><tr><th>Ano</th><th>Você colocou</th><th>Pessimista</th><th>Base</th><th>Otimista</th><th>IR na base</th><th>Você colocou em dinheiro de hoje</th><th>Base em dinheiro de hoje</th><th>Pessimista em dinheiro de hoje</th></tr></thead>
          <tbody>{p.projection.map((r) => <tr key={r.year}><td>{r.year}</td><td>{brl(r.invested)}</td><td className={r.pessimista < r.invested ? "negativo" : ""}>{brl(r.pessimista)}</td><td><b>{brl(r.base)}</b></td><td>{brl(r.otimista)}</td><td>{brl(r.tax)}</td><td>{brl(r.invested_today)}</td><td>{brl(r.base_today)}</td><td className={r.pessimista_today < r.invested_today ? "negativo" : ""}>{brl(r.pessimista_today)}</td></tr>)}</tbody></table>
        <p className="muted">Valores já sem o IR se você resgatasse naquele ano: renda fixa pela tabela regressiva; ações, exterior e cripto a 15%, com a isenção de vendas mensais (R$ 20 mil em ações avulsas, R$ 35 mil em cripto) supondo o resgate espalhado em 12 meses; FIIs com rendimento isento e 20% sobre a valorização da cota{p.fii_etf_share ? `; no ETF de FIIs (${pct(p.fii_etf_share, 0)} dos FIIs do plano), 20% sobre todo o ganho, porque ele reinveste os rendimentos, e taxa de administração de 0,30% ao ano` : ""}{p.fii_paper_share > 0 ? `; nos FIIs de papel (${pct(p.fii_paper_share, 0)} dos FIIs do plano), o rendimento cai aos poucos com os 5% de IR sobre CRIs emitidos desde 2027` : ""}. Já descontados: custódia do Tesouro, taxa de administração dos ETFs e, se investir fora, IOF da remessa e spread de câmbio. Não inclui corretagem.{p.rules_unchecked ? ` Atenção: ${p.rules_unchecked} das regras de imposto e custo usadas aqui ainda estão com o valor inicial do projeto, sem conferência na fonte.` : ""} Selic e inflação seguem o Focus (a Selic do ano é a média entre o fim do ano anterior e o deste) e depois convergem ao longo prazo em 5 anos: {p.macro_path.slice(0, 6).map((m) => `${m.year}: Selic ${pct(m.selic, 1)}, IPCA ${pct(m.ipca, 1)}`).join("; ")}. O título de hoje rende a taxa contratada só para o dinheiro aplicado nos próximos 12 meses; aportes depois disso compram à taxa de longo prazo. Retorno médio ao ano (pessimista / base / otimista): {Object.entries(p.rates).map(([k, r]) => `${k}: ${r.map((x) => pct(x, 1)).join(" / ")}`).join("; ")}.</p>

        {p.monte_carlo && <>
          <h3>Mil futuros possíveis</h3>
          <p>Em <b>{pct(p.monte_carlo.prob_real_gain, 0)}</b> dos {p.monte_carlo.paths.toLocaleString("pt-BR")} cenários você termina com mais poder de compra do que colocou, e em <b>{pct(p.monte_carlo.prob_nominal_loss, 0)}</b> termina com menos reais do que colocou. No fim do prazo, em dinheiro de hoje e já descontado o IR: 1 em cada 10 cenários fica abaixo de <b>{brl(p.monte_carlo.years.at(-1)!.p10)}</b>, o do meio dá <b>{brl(p.monte_carlo.years.at(-1)!.p50)}</b> e 1 em cada 10 passa de <b>{brl(p.monte_carlo.years.at(-1)!.p90)}</b>.</p>
          <p>Antes de chegar lá, o extrato oscila: em metade dos cenários a maior queda no caminho passa de <b>{pct(p.monte_carlo.max_drop.p50, 0)}</b>, e em 1 de cada 10 passa de <b>{pct(p.monte_carlo.max_drop.p90, 0)}</b>.{p.monte_carlo.prob_drop_over_limit != null && <> Em <b>{pct(p.monte_carlo.prob_drop_over_limit, 0)}</b> dos cenários a queda passa do seu limite de {pct(p.fit?.limit ?? 0, 0)} em algum momento.</>}</p>
          <div className="chartbox" style={{ height: 280 }} data-export-data={JSON.stringify({ cols: ["Ano", "1 em 10 abaixo de (dinheiro de hoje)", "Cenário do meio", "1 em 10 acima de", "Você colocou (dinheiro de hoje)"], rows: p.monte_carlo.years.map((y) => [y.year, brl(y.p10), brl(y.p50), brl(y.p90), p.projection[y.year - 1] ? brl(p.projection[y.year - 1].invested_today) : "—"]) })}><ResponsiveContainer><ComposedChart data={p.monte_carlo.years.map((y) => ({ ...y, band: [y.p10, y.p90], invested: p.projection[y.year - 1]?.invested_today }))}>
            <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="year" tickFormatter={(y) => `ano ${y}`} /><YAxis width={100} tickFormatter={(v) => brl(v)} />
            <Tooltip formatter={(v) => (Array.isArray(v) ? `${brl(Number(v[0]))} a ${brl(Number(v[1]))}` : brl(Number(v)))} labelFormatter={(y) => `ano ${y}`} /><Legend />
            <Area dataKey="band" name="8 em cada 10 cenários" fill={c.main} fillOpacity={0.18} stroke="none" isAnimationActive={false} />
            <Line dataKey="p50" name="cenário do meio" stroke={c.main} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="invested" name="você colocou (dinheiro de hoje)" stroke={c.ref} strokeWidth={2} dot={false} isAnimationActive={false} />
          </ComposedChart></ResponsiveContainer></div>
          <p className="muted">A tendência de cada classe é a do cenário base; a oscilação vem do histórico desde 2004, sorteando blocos de 12 meses com juros, inflação, bolsa e dólar do mesmo período. Títulos comprados hoje rendem a taxa contratada até o vencimento, mas antes disso entram pelo preço de mercado: o juro deles oscila cerca de 1,2 ponto por ano e tende a subir quando a bolsa cai. A queda no caminho é medida como a cota de um fundo, sem contar os aportes. FIIs usam 60% da oscilação do Ibovespa e cripto o triplo dela, por falta de histórico longo.</p>
        </>}

        {p.retirement_income && <>
          <h4>Que renda esse patrimônio sustenta?</h4>
          <table><thead><tr><th>Retirada por ano</th><th>1 em 10 abaixo de</th><th>Cenário do meio</th><th>1 em 10 acima de</th></tr></thead>
            <tbody>{p.retirement_income.rates.map((r) => <tr key={r.rate}><td>{pct(r.rate, 1)}{r.rate < 0.04 ? " (prudente)" : " (otimista)"}</td>
              <td className="num">{brl(r.p10)}/mês</td><td className="num"><b>{brl(r.p50)}/mês</b></td><td className="num">{brl(r.p90)}/mês</td></tr>)}</tbody></table>
          <p className="muted small">Renda mensal em dinheiro de hoje, já descontado o IR do resgate, no fim do prazo. Com dados brasileiros desde 1968 (Ibovespa e poupança, método de Bengen) a maior retirada que nunca zerou ficou entre 3,4% e 4% ao ano; a regra dos 4% falhou em quem se aposentou em 1972.</p>
        </>}

        {!!p.fii_valuation?.length && <>
          <h3>Os FIIs da lista estão caros ou baratos?</h3>
          <table><thead><tr><th>FII</th><th>Preço</th><th>DY 12 meses</th><th>P/VP</th><th>Preço-teto Bazin (6%)</th><th>Prêmio sobre a referência</th></tr></thead>
            <tbody>{p.fii_valuation.map((f) => <tr key={f.symbol}><td><b>{f.symbol}</b><EvaluateButton symbol={f.symbol} /> <AlertButton body={{ symbol: f.symbol, kind: "fii", rule: "bazin", threshold: 0.06 }} /><div className="muted small">{f.kind}{f.month ? ` · informe ${br(f.month)}` : ""}</div></td>
              <td className="num">{brl(f.price, 2)}{f.price_date && <div className="muted small">fechamento {br(f.price_date)}</div>}</td><td className="num">{pct(f.dy_12m, 1)}</td>
              <td className={`num ${f.pvp != null && f.pvp > 1.1 ? "negativo" : ""}`}>{f.pvp != null ? num(f.pvp, 2) : "—"}</td>
              <td className={`num ${f.margin_to_ceiling < 0 ? "negativo" : ""}`}>{brl(f.bazin_ceiling, 2)}</td>
              <td className={`num ${f.premium != null && f.premium < 0 ? "negativo" : ""}`}>{f.premium != null ? `${f.premium >= 0 ? "+" : ""}${num(f.premium * 100, 1)} p.p.` : "—"}<div className="muted small">vs {f.reference}{f.reference_rate != null ? ` (${pct(f.reference_rate, 1)})` : ""}</div></td></tr>)}</tbody></table>
          <p className="muted small">O preço é o mesmo fechamento da lista de compras; o rendimento dos últimos 12 meses e o valor patrimonial da cota saem do informe mensal da CVM, e DY e P/VP são recalculados nesse preço. O preço-teto de Bazin é o preço em que o rendimento dos últimos 12 meses daria 6% ao ano (não garante que se repita). FIIs de imóveis são comparados com o juro real da NTN-B longa, porque o aluguel acompanha a inflação; FIIs de papel, com o CDI já sem IR, porque o rendimento deles é isento.</p>
        </>}

        <PlanRules />

        <TaxInfo classes={[...p.allocation.map((a) => a.asset_class), ...(p.reserve ? ["reserva"] : [])]} />

        {Object.keys(p.history).length > 0 ? <>
          <h3>O que o histórico mostra</h3>
          <table><thead><tr><th>Índice</th><th>Ao ano</th><th>Acima da inflação</th><th>Maior queda</th><th>Pior 12 meses</th><th>Melhor 12 meses</th><th>10 anos: ruim / típico / bom (acima da inflação)</th></tr></thead>
            <tbody>{Object.entries(p.history).map(([k, h]) => <tr key={k}><td><b>{HISTORY_NAMES[k] ?? k}</b><div className="muted">{h.since} a {h.until}</div></td><td>{pct(h.nominal)}</td><td>{pct(h.real)}</td><td>{pct(h.max_drop)}</td><td>{pct(h.worst_12m)}</td><td>{pct(h.best_12m)}</td><td>{pct(h.p10)} / {pct(h.p50)} / {pct(h.p90)}</td></tr>)}</tbody></table>
          <p className="muted">Fechamentos mensais (Banco Central e Yahoo), então quedas dentro do mês não aparecem. O S&P 500 aqui não inclui dividendos. FIIs e cripto não têm histórico longo nesta análise: os retornos deles são hipóteses. Em ações e exterior a projeção é mais contida que o histórico: o típico é a média entre o histórico e 5% acima da inflação (no máximo 6%), e o pessimista nunca supera a inflação. Por isso as ações do plano rendem perto de {pct(p.history.ibov ? Math.min((p.history.ibov.p50 + 0.05) / 2, 0.06) : 0.05, 1)} acima da inflação no cenário base. O passado não garante o futuro.</p>
        </> : <p className="err">Histórico longo indisponível agora: a projeção usou hipóteses fixas.</p>}

        {p.pgbl && <><h3>Desconto no IR com PGBL</h3>
          {p.pgbl.ir && <p className="muted small">{p.pgbl.ir.source === "perfil"
            ? <>Conta feita com o seu perfil do IR <Link to="/irpf">“{p.pgbl.ir.profile_label}”</Link> (regras de {p.pgbl.ir.rules_year}){p.pgbl.ir.already > 0 && <>, descontando {brl(p.pgbl.ir.already)} já aportados no ano</>}.</>
            : <>Conta feita só com a renda informada (INSS estimado, sem dependentes nem outras deduções). <Link to="/irpf">Responda o questionário do IR</Link> para usar seus dados.</>}
            {" "}{p.pgbl.ir.break_even ? <>Os primeiros <b>{brl(p.pgbl.ir.break_even)}</b> aportados no ano só empatam a declaração completa com a simplificada e não devolvem nada.</> : p.pgbl.ir.break_even === 0 ? <>A declaração completa já vale a pena sem PGBL: cada real aportado reduz o imposto.</> : null}
            {p.pgbl.ir.pending.length > 0 && <> Regras ainda pendentes de confirmação: {p.pgbl.ir.pending.join(", ")}.</>}</p>}
          {p.pgbl.used === undefined ? <p>Com declaração completa e contribuindo ao INSS, aplicar até <b>{brl(p.pgbl.limit_year)}</b> por ano em PGBL reduz o IR em cerca de <b>{brl(p.pgbl.refund_year)}</b> ({pct(p.pgbl.marginal, 1)} do aporte). Responda "Sim" na pergunta do PGBL para o plano calcular se compensa no seu prazo.</p>
            : p.pgbl.used ? <p><b>Compensa no seu prazo.</b> O plano põe <b>{brl(p.pgbl.monthly!)}</b> por mês no PGBL (até 12% da renda tributável e no máximo metade do aporte) e reinveste nos percentuais a restituição de cerca de <b>{brl(p.pgbl.refund_year)}</b> por ano. No fim do prazo, no cenário base e já descontado o IR: <b>{brl(p.pgbl.final_with!)}</b> com PGBL contra {brl(p.pgbl.final_without!)} sem ele (<b>+{brl(p.pgbl.gain!)}</b>). A parte no PGBL chega a {brl(p.projection.at(-1)!.pgbl)}.</p>
            : <p><b>Não compensa no seu prazo.</b> {p.pgbl.refund_year > 0 ? <>O desconto seria de cerca de {brl(p.pgbl.refund_year)} por ano, mas o PGBL paga IR sobre o valor todo no resgate (35% até 2 anos, 10% só depois de 10): no fim do prazo ficaria {brl(p.pgbl.final_with!)} contra {brl(p.pgbl.final_without!)} sem ele.</> : <>Com essa renda você já está isento de IR, então não há o que deduzir.</>}</p>}
          <p className="muted">Supõe um PGBL de renda fixa que acompanha a Selic, com taxa de administração de 0,8% ao ano e tabela regressiva. A restituição sai da simulação do Imposto de Renda (simplificada x completa, com a sua faixa), e volta para o plano em maio de cada ano.</p></>}
        {p.fgts?.final && <><h3>FGTS (fora da carteira)</h3>
          <p>A empresa deposita cerca de <b>{brl(p.fgts.deposito_mensal)}</b> por mês ({brl(p.fgts.deposito_ano)} por ano, com férias e 13º) no seu FGTS.
            {p.fgts.saldo_informado ? <> Partindo de {brl(p.fgts.saldo_hoje)} hoje,</> : <> Sem o saldo de hoje (informe no <Link to="/irpf">questionário do IR</Link>),</>}
            {" "}em {p.fgts.final.year} {p.fgts.final.year === 1 ? "ano" : "anos"} ele chega a cerca de <b>{brl(p.fgts.final.saldo)}</b> ({brl(p.fgts.final.saldo_today)} em dinheiro de hoje).</p>
          <p className="muted">Não entra nos percentuais, nas compras nem na projeção da carteira: é seu, mas só sai em casos da lei (demissão sem justa causa, compra da casa própria, aposentadoria, doença grave). Pode servir de entrada para um imóvel. Hipótese: rende o mesmo que a inflação (pela lei, 3% ao ano mais a TR e parte do resultado do fundo; o STF garantiu no mínimo o IPCA) e os depósitos acompanham a inflação.</p></>}

        <h3>Como diversificar</h3>
        <table><thead><tr><th>Classe</th><th>Plano</th><th>Sua carteira hoje</th><th>Ação</th></tr></thead>
          <tbody>{p.diversification.map((d) => <tr key={d.label}><td>{d.label}</td><td>{pct(d.target)}</td><td>{d.current === null ? "—" : pct(d.current)}</td><td>{d.action ?? "—"}</td></tr>)}</tbody></table>
        {p.diversification.every((d) => d.current === null) && <p className="muted">Importe seu extrato da B3 na tela Carteira para comparar o plano com o que você já tem.</p>}
      </>)}

      <p className="muted">Quer saber se uma ação específica vale estudar? Use <Link to="/avaliar">Avaliar ações</Link>. Os impostos de cada aplicação estão em <Link to="/impostos">Impostos 2027</Link>.</p>
    </div>
  );
}
