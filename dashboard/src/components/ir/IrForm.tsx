import type { ReactNode } from "react";
import MoneyInput from "../MoneyInput";
import OccupationPicker from "./OccupationPicker";
import { EMPTY_ASSET, EMPTY_DEPENDENT, type AssetForm, type DependentForm, type IrForm, type Num } from "./types";

export const STEPS = ["Família", "Trabalho com carteira", "Outras rendas e MEI", "Despesas dedutíveis", "Patrimônio", "Previdência e objetivos"];

function Q({ label, help, children, full }: { label: string; help?: string; children: ReactNode; full?: boolean }) {
  return (
    <label className={`f q${full ? " full" : ""}`}>
      <span>{label}</span>{children}
      {help && <small className="muted">{help}</small>}
    </label>
  );
}

function Why({ children }: { children: ReactNode }) {
  return <p className="hint muted small">{children}</p>;
}

function Warn({ children }: { children: ReactNode }) {
  return <div className="card warn full small">{children}</div>;
}

const YES_NO: [string, string][] = [["sim", "Sim"], ["nao", "Não"]];

interface Props { f: IrForm; step: number; onChange: (f: IrForm) => void }

/** Questionário do IR em etapas. Só o salário ou uma renda é necessário; o resto vira suposição explícita. */
export default function IrFormStep({ f, step, onChange }: Props) {
  const set = <K extends keyof IrForm>(k: K, v: IrForm[K]) => onChange({ ...f, [k]: v });
  const setMei = (patch: Partial<IrForm["mei"]>) => onChange({ ...f, mei: { ...f.mei, ...patch } });
  const money = (k: keyof IrForm, label: string, help?: string) => (
    <Q label={label} help={help}><MoneyInput value={f[k] as Num} placeholder="0" onChange={(v) => set(k, v as never)} /></Q>
  );
  const choice = <K extends keyof IrForm>(k: K, label: string, options: [string, string][], help?: string) => (
    <Q label={label} help={help}>
      <select value={String(f[k])} onChange={(e) => {
        const raw = e.target.value;
        set(k, (typeof f[k] === "boolean" ? raw === "sim" : raw) as IrForm[K]);
      }}>{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
    </Q>
  );
  const bool = (k: keyof IrForm, label: string, help?: string) => (
    <Q label={label} help={help}>
      <select value={f[k] ? "sim" : "nao"} onChange={(e) => set(k, (e.target.value === "sim") as never)}>
        {YES_NO.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </Q>
  );
  const setAsset = (i: number, patch: Partial<AssetForm>) =>
    set("bens", f.bens.map((b, j) => (j === i ? { ...b, ...patch } : b)));
  const setDep = (i: number, patch: Partial<DependentForm>) =>
    set("dependentes", f.dependentes.map((d, j) => (j === i ? { ...d, ...patch } : d)));

  if (step === 0) return (
    <div className="form">
      <Why>Dependentes só reduzem o imposto na declaração completa (R$ 2.275,08 cada por ano, mais saúde sem limite e educação até o teto). A renda de quem você declara como dependente passa a somar na sua declaração.</Why>
      {choice("estado_civil", "Estado civil", [["solteiro", "Solteiro(a)"], ["casado", "Casado(a)"], ["uniao_estavel", "União estável"], ["separado", "Separado(a) ou divorciado(a)"], ["viuvo", "Viúvo(a)"]])}
      {(f.estado_civil === "casado" || f.estado_civil === "uniao_estavel") && choice("conjuge_renda", "Seu cônjuge", [
        ["nao", "Não tem renda própria"], ["sim_separado", "Tem renda e declara separado"], ["sim_dependente", "Tem renda e entra como meu dependente"]],
        "Se ele(a) entrar como seu dependente, cadastre abaixo com a renda tributável.")}
      <div className="full">
        <b>Dependentes</b> <span className="muted small">(filhos, cônjuge, pais; sem nome nem CPF)</span>
        {f.dependentes.length === 0 && <p className="muted small">Nenhum dependente. Planeja um filho? Salve este perfil e crie um cenário "com filho" para comparar.</p>}
        {f.dependentes.map((d, i) => (
          <div key={i} className="form" style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid var(--line)" }}>
            <Q label={`Dependente ${i + 1}`}>
              <select value={d.tipo} onChange={(e) => setDep(i, { tipo: e.target.value as DependentForm["tipo"] })}>
                <option value="filho">Filho(a) ou enteado(a)</option><option value="conjuge">Cônjuge ou companheiro(a)</option>
                <option value="pai_mae">Pai, mãe, avós</option><option value="outro">Outro</option>
              </select>
            </Q>
            <Q label="Idade"><input type="number" min={0} max={120} value={d.idade} onChange={(e) => setDep(i, { idade: e.target.value === "" ? "" : +e.target.value })} /></Q>
            <Q label="Educação no ano" help="Escola, faculdade, técnico. Curso livre e idiomas não deduzem."><MoneyInput value={d.educacao_anual} placeholder="0" onChange={(v) => setDep(i, { educacao_anual: v })} /></Q>
            <Q label="Saúde no ano (fora o plano)" help="Consultas, dentista, exames, psicólogo."><MoneyInput value={d.saude_anual} placeholder="0" onChange={(v) => setDep(i, { saude_anual: v })} /></Q>
            <Q label="Renda tributável dele(a) no ano"><MoneyInput value={d.renda_tributavel_anual} placeholder="0" onChange={(v) => setDep(i, { renda_tributavel_anual: v })} /></Q>
            <div><button type="button" className="sec" onClick={() => set("dependentes", f.dependentes.filter((_, j) => j !== i))}>Remover</button></div>
          </div>
        ))}
        <div style={{ marginTop: 8 }}><button type="button" className="sec" onClick={() => set("dependentes", [...f.dependentes, { ...EMPTY_DEPENDENT }])}>+ Adicionar dependente</button></div>
      </div>
      {f.dependentes.some((d) => d.tipo === "filho" && Number(d.idade) > 24) && <Warn>Filho com mais de 24 anos só pode ser dependente se tiver incapacidade física ou mental para o trabalho. Até 24, se estiver em faculdade ou escola técnica; senão, até 21.</Warn>}
    </div>
  );

  if (step === 1) return (
    <div className="form">
      <Why>Use os números do holerite ou do informe de rendimentos do empregador. Sem eles, o app estima INSS e IR retido pelas tabelas oficiais e avisa no resultado.</Why>
      {money("salario_mensal", "Salário bruto mensal (CLT)", "Antes dos descontos. Deixe vazio se não tem carteira assinada.")}
      <Q label="Meses trabalhados no ano"><input type="number" min={0} max={12} value={f.meses_trabalhados} onChange={(e) => set("meses_trabalhados", Math.max(0, Math.min(12, +e.target.value || 0)))} /></Q>
      {money("inss_mensal", "INSS descontado por mês (opcional)", "Vazio: estimar pela tabela do INSS.")}
      {money("irrf_mensal", "IR retido por mês (opcional)", "Vazio: estimar pela tabela mensal e pela redução da Lei 15.270.")}
      {bool("decimo_terceiro", "Recebe 13º salário?", "O 13º tem tributação exclusiva: aparece à parte, fora da declaração.")}
      {bool("ferias", "Tira férias com 1/3 constitucional?", "O terço de férias é tributável e soma na declaração.")}
      {f.ferias && <Q label="Mês em que recebe as férias" help="Só para a projeção mês a mês.">
        <select value={f.mes_ferias} onChange={(e) => set("mes_ferias", +e.target.value)}>
          {["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"].map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
        </select></Q>}
      {money("fgts_saldo", "Saldo do FGTS no início do ano (opcional)", "Do app FGTS. Não muda o imposto; entra no patrimônio e no Plano de Ação.")}
      {bool("contribui_previdencia_oficial", "Contribui para o INSS ou regime próprio?", "Sem isso, o PGBL não pode ser deduzido.")}
    </div>
  );

  if (step === 2) {
    const m = f.mei;
    return (
      <div className="form">
        <Why>Aluguel, trabalho como autônomo, outro emprego e o lucro do MEI. No MEI, uma parte do lucro é isenta (32% da receita em serviços, 8% em comércio e indústria, 16% em transporte de passageiros, menos o DAS); o que passar disso é tributável, a não ser que um contador faça a escrituração contábil e mostre lucro maior.</Why>
        {money("outros_tributaveis_anual", "Outras rendas tributáveis no ano", "Aluguel, autônomo (carnê-leão), outro emprego, pensão recebida.")}
        {money("irrf_outros_anual", "IR já pago sobre essas rendas", "Retido na fonte ou pago no carnê-leão.")}
        <Q label="Tem MEI (microempreendedor individual)?"><select value={m.ativo ? "sim" : "nao"} onChange={(e) => setMei({ ativo: e.target.value === "sim" })}>{YES_NO.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></Q>
        {m.ativo && <>
          <div className="full">
            <span className="f"><b>Ocupação do MEI</b> <span className="muted small">(escolha na lista oficial; o tipo de atividade é preenchido sozinho)</span></span>
            <OccupationPicker value={m.ocupacao} cnae={m.cnae}
              onPick={(o) => setMei({ ocupacao: o.occupation, cnae: o.cnae, atividade: o.atividade })}
              onClear={() => setMei({ ocupacao: "", cnae: "" })} />
          </div>
          <Q label="Tipo de atividade" help="Define a parte isenta do lucro. Vem da ocupação escolhida; mude só se o contador indicar.">
            <select value={m.atividade} onChange={(e) => setMei({ atividade: e.target.value })}>
              <option value="servicos">Serviços (32% isento)</option><option value="comercio">Comércio (8%)</option><option value="industria">Indústria (8%)</option>
              <option value="transporte_cargas">Transporte de cargas (8%)</option><option value="transporte_passageiros">Transporte de passageiros (16%)</option>
            </select></Q>
          <Q label="Faturamento no ano"><MoneyInput value={m.receita_anual} placeholder="0" onChange={(v) => setMei({ receita_anual: v })} /></Q>
          <Q label="DAS pago no ano" help="Só a guia mensal do MEI (cerca de R$ 82 a R$ 87 por mês em 2026)."><MoneyInput value={m.das_anual} placeholder="0" onChange={(v) => setMei({ das_anual: v })} /></Q>
          <Q label="Outras despesas da empresa no ano" help="Contador, insumos, ferramentas."><MoneyInput value={m.outras_despesas_anual} placeholder="0" onChange={(v) => setMei({ outras_despesas_anual: v })} /></Q>
          <Q label="Tem escrituração contábil (balanço feito por contador)?"><select value={m.escrituracao ? "sim" : "nao"} onChange={(e) => setMei({ escrituracao: e.target.value === "sim" })}>{YES_NO.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></Q>
          {m.escrituracao && <Q label="Lucro contábil do ano" help="Do balanço. Vazio: faturamento menos despesas."><MoneyInput value={m.lucro_contabil_anual} placeholder="0" onChange={(v) => setMei({ lucro_contabil_anual: v })} /></Q>}
          {Number(m.receita_anual) > 81000 && <Warn><b>Faturamento acima de R$ 81 mil</b>, o limite do MEI. Procure um contador: pode haver desenquadramento e imposto a mais.</Warn>}
          {Number(m.das_anual) > 87.05 * 12 * 1.5 && <Warn>DAS de {Number(m.das_anual).toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 })} no ano parece alto. Se incluiu outras despesas, coloque-as no campo abaixo: <b>só o DAS reduz a parte isenta</b> do lucro.</Warn>}
        </>}
      </div>
    );
  }

  if (step === 3) return (
    <div className="form">
      <Why>Saúde não tem limite, mas exige recibo com CPF ou CNPJ do prestador e só vale para você e seus dependentes. Educação tem teto de R$ 3.561,50 por pessoa no ano, e só ensino formal entra.</Why>
      {money("saude_titular_anual", "Suas despesas de saúde no ano (fora o plano)", "Consultas, dentista, exames, psicólogo, fisioterapia.")}
      {money("plano_saude_cpf_anual", "Plano de saúde pago no seu CPF, no ano", "Boleto no seu nome ou desconto em folha. Este deduz.")}
      {money("plano_saude_mei_anual", "Plano de saúde pago pelo MEI (CNPJ), no ano", "Não deduz na pessoa física. Fica separado para a comparação.")}
      {money("reembolsos_saude_anual", "Reembolsos recebidos do plano", "São descontados da dedução de saúde.")}
      {money("educacao_titular_anual", "Sua educação no ano", "Faculdade, pós, técnico. Idiomas e cursos livres não deduzem.")}
      {money("pensao_alimenticia_anual", "Pensão alimentícia paga no ano", "Só a fixada por decisão judicial ou escritura pública.")}
      {Number(f.plano_saude_mei_anual) > 0 && <Warn>A parte paga pelo MEI <b>não deduz</b> na sua declaração. O resultado mostra quanto mudaria se ela fosse paga no CPF. Essa troca é decisão para validar com o contador.</Warn>}
    </div>
  );

  if (step === 4) {
    const total = f.bens.reduce((t, b) => t + Number(b.valor_pago || 0), 0);
    return (
      <div className="form">
        <Why>Na ficha Bens e Direitos tudo vai pelo <b>custo</b>: o que você pagou até 31/12, não o valor de mercado. Imóvel financiado entra só com as parcelas já pagas (mais a entrada e reformas com nota); o saldo devedor acima de R$ 5 mil vai em Dívidas e Ônus. Patrimônio acima do limite obriga a declarar mesmo sem renda.</Why>
        <div className="full">
          {f.bens.length === 0 && <p className="muted small">Nenhum bem informado. Casa, terreno, carro, investimentos e a participação no MEI entram aqui.</p>}
          {f.bens.map((b, i) => (
            <div key={i} className="form" style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid var(--line)" }}>
              <Q label={`Bem ${i + 1}`}>
                <select value={b.tipo} onChange={(e) => setAsset(i, { tipo: e.target.value as AssetForm["tipo"] })}>
                  <option value="casa">Casa</option><option value="apartamento">Apartamento</option><option value="terreno">Terreno</option>
                  <option value="veiculo">Carro, moto ou outro veículo</option><option value="investimento">Investimentos (renda fixa, ações, FIIs, cripto, exterior)</option>
                  <option value="participacao_mei">Participação no MEI</option><option value="outro">Outro bem</option>
                </select>
              </Q>
              <Q label="Quanto você pagou até 31/12" help={b.tipo === "investimento" ? "Custo de compra, não o saldo atual." : "Entrada, parcelas pagas e reformas com nota."}>
                <MoneyInput value={b.valor_pago} placeholder="0" onChange={(v) => setAsset(i, { valor_pago: v })} /></Q>
              {["casa", "apartamento", "terreno", "veiculo"].includes(b.tipo) && <Q label="É financiado?">
                <select value={b.financiado ? "sim" : "nao"} onChange={(e) => setAsset(i, { financiado: e.target.value === "sim" })}>{YES_NO.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></Q>}
              {b.financiado && <Q label="Saldo devedor em 31/12"><MoneyInput value={b.saldo_devedor} placeholder="0" onChange={(v) => setAsset(i, { saldo_devedor: v })} /></Q>}
              <div><button type="button" className="sec" onClick={() => set("bens", f.bens.filter((_, j) => j !== i))}>Remover</button></div>
            </div>
          ))}
          <div className="row" style={{ marginTop: 8 }}>
            <button type="button" className="sec" onClick={() => set("bens", [...f.bens, { ...EMPTY_ASSET }])}>+ Adicionar bem</button>
            {total > 0 && <span className="muted small">Total pelo custo: {total.toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 })}</span>}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="form">
      <Why>O PGBL deduz até 12% da renda tributável, só na declaração completa e para quem contribui ao INSS. É adiamento, não isenção: no resgate o IR incide sobre o valor total. O aporte precisa cair até 31/12 para valer no ano.</Why>
      {money("pgbl_anual", "Já aportou em PGBL neste ano? Quanto?", "VGBL não deduz: não some aqui.")}
      {choice("horizonte_pgbl", "Em quanto tempo você poderia precisar desse dinheiro?", [["nao_sei", "Não sei"], ["curto", "Menos de 2 anos"], ["medio", "De 2 a 10 anos"], ["longo", "Mais de 10 anos"]],
        "Não muda a conta. Entra nos riscos mostrados no resultado.")}
      {choice("reserva_separada", "Tem reserva de emergência separada desse dinheiro?", [["nao_sei", "Não sei"], ["sim", "Sim"], ["nao", "Não"]])}
      {choice("objetivo", "O que você quer com esta simulação?", [["pagar_menos", "Pagar menos imposto este ano"], ["organizar", "Me organizar para o próximo ano"], ["contador", "Saber se preciso de contador"]])}
      {f.horizonte_pgbl === "curto" && <Warn>Resgate de PGBL em menos de 2 anos paga 35% sobre o total na tabela regressiva. A economia de hoje pode virar prejuízo.</Warn>}
    </div>
  );
}
