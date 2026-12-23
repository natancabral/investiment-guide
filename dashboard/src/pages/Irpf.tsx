import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, post } from "../api";
import ExportMenu from "../components/ExportMenu";
import IrFormStep, { STEPS } from "../components/ir/IrForm";
import IrResult from "../components/ir/IrResult";
import IrRules from "../components/ir/IrRules";
import { EMPTY_FORM, fromAnswers, toAnswers, type IrForm, type IrResult as Result, type Profile } from "../components/ir/types";

const TABS: [string, string][] = [["questionario", "Questionário"], ["resultado", "Simulação"], ["regras", "Regras e fontes"]];
const store = {
  get: <T,>(k: string, fallback: T): T => { try { const v = localStorage.getItem(k); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; } },
  set: (k: string, v: unknown) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sem armazenamento: só não lembra */ } },
  del: (k: string) => { try { localStorage.removeItem(k); } catch { /* idem */ } },
};
const draftKey = (y: number) => `ir:draft:${y}`;
const profileKey = (y: number) => `ir:profile:${y}`;
const patch = <T,>(path: string, body: unknown) =>
  api<T>(path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/** Módulo IR: questionário (rascunho no navegador, definitivo no banco), simulação e regras com fonte. */
export default function Irpf() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some(([id]) => id === params.get("aba")) ? params.get("aba")! : "questionario";
  const go = (id: string) => setParams({ aba: id });
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: thisYear + 2 - 2025 }, (_, i) => 2025 + i);
  const [year, setYear] = useState<number>(() => store.get("ir:year", thisYear));
  const [profileId, setProfileId] = useState<number | null>(() => store.get(profileKey(year), null));
  const [f, setF] = useState<IrForm>(() => ({ ...EMPTY_FORM, ...store.get(draftKey(year), {}) }));
  const [step, setStep] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [resultFor, setResultFor] = useState("");  // respostas usadas na simulação mostrada
  const [scenarioName, setScenarioName] = useState("");
  const page = useRef<HTMLDivElement>(null);

  const profiles = useQuery({ queryKey: ["ir-profiles", year], queryFn: () => api<Profile[]>(`/ir/profiles?year=${year}`) });
  const current = profiles.data?.find((p) => p.id === profileId) ?? null;

  // perfil escolhido: carrega as respostas guardadas no banco; sem perfil, volta ao rascunho do navegador
  useEffect(() => {
    let alive = true;
    setResult(null);
    if (profileId == null) { setF({ ...EMPTY_FORM, ...store.get(draftKey(year), {}) }); setStep(0); setDirty(false); return; }
    api<Profile>(`/ir/profiles/${profileId}`).then((p) => {
      if (!alive) return;
      if (p.year !== year) { setProfileId(null); return; }
      setF(fromAnswers(p.answers ?? {})); setStep(Math.min(p.step, STEPS.length - 1)); setDirty(false);
    }).catch(() => alive && setProfileId(null));
    return () => { alive = false; };
  }, [profileId, year]);

  useEffect(() => { store.set("ir:year", year); }, [year]);
  useEffect(() => { if (profileId == null) store.del(profileKey(year)); else store.set(profileKey(year), profileId); }, [profileId, year]);

  const change = (nf: IrForm) => { setF(nf); setDirty(true); store.set(draftKey(year), nf); };
  const pickYear = (y: number) => { setYear(y); setProfileId(store.get(profileKey(y), null)); };

  const save = useMutation({
    mutationFn: async (): Promise<number> => {
      const answers = toAnswers(f);
      if (profileId != null) { await patch<Profile>(`/ir/profiles/${profileId}`, { answers, step }); return profileId; }
      const p = await post<Profile>("/ir/profiles", { year, label: `${year}: minha declaração`, answers, step });
      setProfileId(p.id);
      return p.id;
    },
    onSuccess: () => { setDirty(false); qc.invalidateQueries({ queryKey: ["ir-profiles", year] }); },
  });
  const simulate = useMutation({
    mutationFn: async (persist: boolean) => {
      setResultFor(JSON.stringify(toAnswers(f)));
      if (!persist) return post<Result>("/ir/simulate", { year, answers: toAnswers(f) });
      const id = await save.mutateAsync();
      return post<Result>("/ir/simulate", { profile_id: id });
    },
    onSuccess: (r) => { setResult(r); go("resultado"); page.current?.scrollIntoView({ behavior: "smooth" }); },
  });
  const duplicate = useMutation({
    mutationFn: async () => {
      const id = await save.mutateAsync();
      return post<Profile>(`/ir/profiles/${id}/duplicate`, { label: scenarioName.trim() || `${year}: cenário` });
    },
    onSuccess: (p) => { setScenarioName(""); qc.invalidateQueries({ queryKey: ["ir-profiles", year] }); setProfileId(p.id); go("questionario"); },
  });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/ir/profiles/${id}`, { method: "DELETE" }),
    onSuccess: () => { setProfileId(null); qc.invalidateQueries({ queryKey: ["ir-profiles", year] }); },
  });
  const rename = useMutation({
    mutationFn: (label: string) => patch(`/ir/profiles/${profileId}`, { label }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ir-profiles", year] }),
  });
  const err = save.error ?? simulate.error ?? duplicate.error ?? remove.error;
  const hasIncome = Number(f.salario_mensal) > 0 || Number(f.outros_tributaveis_anual) > 0 || (f.mei.ativo && Number(f.mei.receita_anual) > 0);

  return (
    <div ref={page}>
      <div className="page-head"><h2>Imposto de Renda</h2><div className="row">
        {tab === "resultado" && result && <ExportMenu target={page} name={`irpf-${year}`} />}</div></div>
      <p className="sub">Simplificada ou completa? PGBL compensa? Responda como responderia ao seu contador e veja a conta passo a passo, com a fonte oficial de cada número. Nada sai do seu computador: as respostas ficam no navegador e no banco local, sem CPF.</p>

      <div className="card row" style={{ alignItems: "end" }}>
        <label className="f">Ano-calendário
          <select value={year} onChange={(e) => pickYear(+e.target.value)}>{years.map((y) => <option key={y} value={y}>{y}{y === thisYear ? " (este ano)" : ""}</option>)}</select>
        </label>
        <label className="f">Perfil
          <select value={profileId ?? ""} onChange={(e) => setProfileId(e.target.value === "" ? null : +e.target.value)}>
            <option value="">Rascunho (não salvo)</option>
            {profiles.data?.map((p) => <option key={p.id} value={p.id}>{p.label || `Perfil ${p.id}`}{p.scenario ? " · cenário" : ""}</option>)}
          </select>
        </label>
        {current && <label className="f">Nome<input defaultValue={current.label} key={current.id} maxLength={120} onBlur={(e) => e.target.value !== current.label && rename.mutate(e.target.value)} /></label>}
        <label className="f">Novo cenário<input value={scenarioName} maxLength={120} placeholder={`ex.: ${year + 1} com filho`} onChange={(e) => setScenarioName(e.target.value)} /></label>
        <button type="button" className="sec" disabled={duplicate.isPending || !hasIncome} onClick={() => duplicate.mutate()} title="Salva o perfil atual e cria uma cópia para testar outra situação">Criar cenário</button>
        {current && <button type="button" className="sec" onClick={() => window.confirm(`Apagar "${current.label}" e as simulações dele?`) && remove.mutate(current.id)}>Apagar perfil</button>}
        <span className="muted small">{dirty ? "Alterações só no navegador." : profileId ? "Salvo no banco." : ""}</span>
      </div>

      <div className="pills" style={{ marginBottom: 12 }} role="tablist">
        {TABS.map(([id, label]) => <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? "on" : ""} onClick={() => go(id)}>{label}</button>)}
      </div>
      {err && <p className="err">{(err as Error).message}</p>}

      {tab === "questionario" && <form className="card" onSubmit={(e) => { e.preventDefault(); simulate.mutate(true); }}>
        <div className="pills" style={{ marginBottom: 12 }}>
          {STEPS.map((s, i) => <button key={s} type="button" className={step === i ? "on" : ""} onClick={() => setStep(i)}>{i + 1}. {s}</button>)}
        </div>
        <IrFormStep f={f} step={step} onChange={change} />
        <div className="row">
          {step > 0 && <button type="button" className="sec" onClick={() => setStep(step - 1)}>Voltar</button>}
          {step < STEPS.length - 1 && <button type="button" className="sec" onClick={() => { setStep(step + 1); if (profileId != null && dirty) save.mutate(); }}>Próxima etapa</button>}
          <button disabled={simulate.isPending || !hasIncome}>{simulate.isPending ? "Calculando…" : "Salvar e simular"}</button>
          <button type="button" className="sec" disabled={simulate.isPending || !hasIncome} onClick={() => simulate.mutate(false)}>Simular sem salvar</button>
          {!hasIncome && <span className="muted small">Informe um salário, outra renda ou o faturamento do MEI.</span>}
        </div>
      </form>}

      {tab === "resultado" && (result ? <>
        {resultFor !== JSON.stringify(toAnswers(f)) && <div className="card warn">Você mudou respostas depois desta simulação. <button type="button" className="link" onClick={() => simulate.mutate(profileId != null)}>Simular de novo</button></div>}
        <IrResult r={result} />
      </> : <div className="card">Nenhuma simulação ainda. <button type="button" className="link" disabled={!hasIncome || simulate.isPending} onClick={() => (hasIncome ? simulate.mutate(profileId != null) : go("questionario"))}>{hasIncome ? "Simular agora" : "Responder o questionário"}</button></div>)}

      {tab === "regras" && <IrRules year={year} />}
    </div>
  );
}
