import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, brl, num, pct, post } from "../api";
import MoneyInput from "../components/MoneyInput";
import { Sk, SkChart, SkPage, SkTable } from "../components/Skeleton";
import { useChartColors } from "../theme";

export default function Projection() {
  const c = useChartColors();
  const def = useQuery({ queryKey: ["projection-default"], queryFn: () => api<any>("/projection/default") });
  const [f, setF] = useState<any>(null);
  const [yearDraft, setYearDraft] = useState<string | null>(null);
  useEffect(() => { if (def.data && !f) setF({ inss_monthly: 0, end_age: 95, allocation: { cdi: 0.6, ibov: 0.25, sp500_brl: 0.15 }, ...def.data.input }); }, [def.data, f]);
  const res = useQuery({ queryKey: ["projection", f], enabled: !!f, queryFn: () => post<any>("/projection", f), placeholderData: keepPreviousData });
  if (!f) return (
    <SkPage>
      <div className="row">{Array.from({ length: 7 }, (_, i) => <div className="sk-stack" key={i}><Sk w={110} h={10} /><Sk w={150} h={32} r={9} /></div>)}</div>
      <SkChart h={296} label="Calculando projeção…" /><SkTable cols={6} rows={3} />
    </SkPage>
  );
  const r = res.data?.result;
  const set = (k: string, v: number) => setF({ ...f, [k]: v });
  const setStep = (i: number, v: number) => setF({ ...f, steps: f.steps.map((s: any, j: number) => (j === i ? { ...s, monthly: v } : s)) });
  const startYear = Math.min(...f.steps.map((s: any) => +String(s.start).slice(0, 4)));
  const endYear = startYear + Math.round(f.months / 12) - 1;
  const setEndYear = (txt: string) => {
    setYearDraft(txt);
    const y = +txt;
    if (Number.isInteger(y) && y >= startYear && y < startYear + 50) set("months", (y - startYear + 1) * 12);
  };
  const chart = r ? r.years.map((y: number, i: number) => ({ ano: y, ...Object.fromEntries(r.scenarios.map((s: any, j: number) => [`r${j}`, s.path[i]])) })) : [];
  return (
    <>
      <h2>Projeção até {endYear}</h2>
      <p className="sub">Valores de hoje (acima da inflação). O líquido desconta 10% sobre o PGBL e 15% sobre o ganho nominal do resto. Retorno real constante é uma simplificação: o mercado oscila.</p>
      <div className="row">
        <label className="f">Patrimônio inicial<MoneyInput value={f.initial} onChange={(v) => set("initial", v || 0)} /></label>
        {f.steps.map((s: any, i: number) => <label className="f" key={s.start}>Aporte desde {s.start}<MoneyInput value={s.monthly} onChange={(v) => setStep(i, v || 0)} /></label>)}
        <label className="f">PGBL por mês<MoneyInput value={f.pgbl_monthly} onChange={(v) => set("pgbl_monthly", v || 0)} /></label>
        <label className="f">Restituição anual reinvestida<MoneyInput value={f.restitution} onChange={(v) => set("restitution", v || 0)} /></label>
        <label className="f">Gasto mensal<MoneyInput value={f.monthly_expense} onChange={(v) => set("monthly_expense", v || 0)} /></label>
        <label className="f">Ano da aposentadoria<input type="number" min={startYear} max={startYear + 49} value={yearDraft ?? endYear} onChange={(e) => setEndYear(e.target.value)} onBlur={() => setYearDraft(null)} /></label>
        <label className="f">Idade hoje<input type="number" value={f.age_now} onChange={(e) => set("age_now", +e.target.value)} /></label>
        <label className="f">Idade do INSS<input type="number" value={f.inss_age} onChange={(e) => set("inss_age", +e.target.value)} /></label>
        <label className="f">INSS esperado/mês<MoneyInput value={f.inss_monthly ?? 0} onChange={(v) => set("inss_monthly", v || 0)} /></label>
        <label className="f">Dinheiro deve durar até<input type="number" value={f.end_age ?? 95} onChange={(e) => set("end_age", +e.target.value)} /></label>
        {(["cdi", "ibov", "sp500_brl"] as const).map((k) => <label className="f" key={k}>{{ cdi: "% em CDI", ibov: "% em Ibovespa", sp500_brl: "% em S&P 500 (R$)" }[k]}<input type="number" min={0} max={100} value={Math.round((f.allocation?.[k] ?? 0) * 100)} onChange={(e) => setF({ ...f, allocation: { ...f.allocation, [k]: Math.max(0, +e.target.value) / 100 } })} /></label>)}
      </div>
      {!r && res.isLoading && <><SkChart h={296} label="Calculando projeção…" /><SkTable cols={6} rows={3} /></>}
      {r && (<div className={res.isPlaceholderData ? "refreshing" : undefined}>
        <div className="chartbox" style={{ height: 320 }}><ResponsiveContainer><LineChart data={chart}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="ano" /><YAxis tickFormatter={(v) => `${(v / 1e6).toFixed(1)} mi`} /><Tooltip formatter={(v) => brl(Number(v))} /><Legend />
          {r.scenarios.map((s: any, i: number) => <Line key={s.real_rate} dataKey={`r${i}`} name={`${pct(s.real_rate, 0)} real`} isAnimationActive={false} stroke={[c.ref, c.main, c.up][i % 3]} dot={false} strokeWidth={2} />)}</LineChart></ResponsiveContainer></div>
        <table><thead><tr><th>Retorno real</th><th>Bruto em {r.years.at(-1)}</th><th>Líquido de IR</th><th>Renda líquida/mês a 4% a.a.</th><th>Retirada necessária p/ gasto</th><th>Saldo aos {f.inss_age} (sem INSS antes)</th></tr></thead>
          <tbody>{r.scenarios.map((s: any) => <tr key={s.real_rate}><td>{pct(s.real_rate, 0)}</td><td>{brl(s.final_gross)}</td><td><b>{brl(s.final_net)}</b></td><td className={s.income["0.040"].net >= f.monthly_expense ? "positivo" : "negativo"}>{brl(s.income["0.040"].net)}</td><td>{s.withdrawal_rate_needed ? `${num(s.withdrawal_rate_needed * 100, 1)}% a.a.` : "—"}</td><td>{brl(s.balance_at_inss)}</td></tr>)}</tbody></table>
        <p className="muted">Aos {r.retirement_age} anos faltam {r.scenarios[0].gap_months / 12} anos até a idade do INSS; o saldo acima já desconta saques de {brl(f.monthly_expense)}/mês nesse intervalo.</p>
        {r.monte_carlo && <MonteCarlo mc={r.monte_carlo} expense={f.monthly_expense} />}
      </div>)}
    </>
  );
}

function MonteCarlo({ mc, expense }: { mc: any; expense: number }) {
  const c = useChartColors();
  const data = mc.ages.map((age: number, i: number) => ({ age, p50: mc.p50[i], band: [mc.p10[i], mc.p90[i]] }));
  const tone = (p: number) => (p >= 0.9 ? "positivo" : p >= 0.75 ? undefined : "negativo");
  return (
    <>
      <h3>Monte Carlo: o dinheiro dura até os {mc.end_age}?</h3>
      <p className="sub">{mc.paths.toLocaleString("pt-BR")} futuros possíveis. Tendência de {pct(mc.target_real, 0)} real ao ano; a oscilação vem de {Math.round(mc.history_months / 12)} anos de histórico brasileiro (CDI, Ibovespa e S&P 500 em reais, menos IPCA), sorteados em blocos de 12 meses. Saque fixo de {brl(expense)}/mês a partir dos {mc.retirement_age}, menos o INSS a partir da idade informada.</p>
      <div className="stats">
        <div><span>Chance de durar até os {mc.end_age}</span><b className={tone(mc.prob_success)}>{pct(mc.prob_success, 0)}</b></div>
        {mc.prob_reach_inss != null && <div><span>Chance de chegar ao INSS com saldo</span><b className={tone(mc.prob_reach_inss)}>{pct(mc.prob_reach_inss, 0)}</b></div>}
        <div><span>Gasto mensal com {pct(mc.success_target, 0)} de chance</span><b>{brl(mc.safe_monthly_expense)}</b></div>
        {mc.safe_withdrawal_rate != null && <div><span>Taxa de retirada equivalente</span><b>{num(mc.safe_withdrawal_rate * 100, 1)}% a.a.</b></div>}
        <div><span>Oscilação da carteira</span><b>{pct(mc.volatility, 1)} a.a.</b></div>
        {mc.depletion_age_p10 != null && <div><span>Nos piores 10% que acabam, acaba por volta dos</span><b>{num(mc.depletion_age_p10, 0)} anos</b></div>}
      </div>
      <div className="chartbox" style={{ height: 300 }}><ResponsiveContainer><ComposedChart data={data}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="age" /><YAxis tickFormatter={(v) => `${(v / 1e6).toFixed(1)} mi`} />
        <Tooltip formatter={(v: any) => (Array.isArray(v) ? `${brl(v[0])} a ${brl(v[1])}` : brl(Number(v)))} labelFormatter={(a) => `${a} anos`} /><Legend />
        <Area dataKey="band" name="8 em cada 10 cenários" fill={c.main} fillOpacity={0.18} stroke="none" isAnimationActive={false} />
        <Line dataKey="p50" name="Cenário do meio" stroke={c.main} dot={false} strokeWidth={2} isAnimationActive={false} />
      </ComposedChart></ResponsiveContainer></div>
      <p className="muted">Na aposentadoria, já sem IR: {brl(mc.at_retirement[10])} (1 em 10 abaixo), {brl(mc.at_retirement[50])} (meio), {brl(mc.at_retirement[90])} (1 em 10 acima). Estudos com dados brasileiros desde 1968 apontam taxa segura de retirada perto de 3,5% a 4% a.a. Simulação educativa, não recomendação.</p>
    </>
  );
}
