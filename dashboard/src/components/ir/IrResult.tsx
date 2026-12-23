import { brl, pct } from "../../api";
import type { IrResult as Result, Model } from "./types";

const NIVEL = { alerta: "negativo", atencao: "running", info: "neutro" } as const;
const ATIVIDADE: Record<string, string> = { servicos: "serviços", comercio: "comércio", industria: "indústria", transporte_cargas: "transporte de cargas", transporte_passageiros: "transporte de passageiros" };

function saldo(v: number) {
  if (Math.abs(v) < 0.5) return <>sem saldo</>;
  return v > 0 ? <span className="negativo">{brl(v, 2)} a pagar</span> : <span className="positivo">{brl(-v, 2)} a restituir</span>;
}

function ModelCard({ m, best }: { m: Model; best: boolean }) {
  return (
    <section>
      <h5>{m.modelo === "simplificada" ? "Declaração simplificada" : "Declaração completa"} {best && <span className="pill positivo">melhor</span>}</h5>
      {m.linhas.map((l) => (
        <div className="kv" key={l.label} title={l.nota || undefined}>
          <span>{l.label}{l.nota && <small> · {l.nota}</small>}</span><b>{brl(l.valor, 2)}</b>
        </div>
      ))}
      <div className="stats">
        <div><span>Saldo</span><b>{saldo(m.saldo)}</b></div>
        <div><span>Alíquota efetiva</span><b>{pct(m.aliquota_efetiva, 1)}</b></div>
        <div><span>Alíquota marginal</span><b>{pct(m.aliquota_marginal, 1)}</b></div>
      </div>
    </section>
  );
}

function PgblCurve({ curva, empate }: { curva: Result["pgbl"]["curva"]; empate: number | null }) {
  const max = Math.max(...curva.map((c) => c.economia), 1);
  return (
    <table><thead><tr><th>Aporte no PGBL no ano</th><th>Economia de IR</th><th style={{ width: "40%" }}></th></tr></thead>
      <tbody>{curva.map((c) => (
        <tr key={c.aporte}><td>{brl(c.aporte)}{empate != null && Math.abs(c.aporte - empate) < 1 && <span className="tag" style={{ marginLeft: 6 }}>empate</span>}</td>
          <td><b>{brl(c.economia)}</b></td><td><div className="bar"><div style={{ width: `${(c.economia / max) * 100}%` }} /></div></td></tr>
      ))}</tbody></table>
  );
}

function YearProjection({ p }: { p: NonNullable<Result["projecao_ano"]> }) {
  const t = p.totais;
  const hasMei = t.mei_lucro > 0;
  const cols: [keyof (typeof p.meses)[number], string][] = [["bruto", "Bruto"], ["inss", "INSS"], ["irrf", "IR retido"], ["liquido", "Líquido"], ["fgts", "FGTS"], ...(hasMei ? [["mei_lucro", "Lucro MEI"], ["total_no_bolso", "No bolso"]] as [keyof (typeof p.meses)[number], string][] : [])];
  return (
    <>
      <h3>Projeção do ano, mês a mês</h3>
      <div className="grid">
        <div className="card"><div className="k">Bruto no ano</div><div className="v">{brl(t.bruto)}</div><div className="d">salário, férias e 13º</div></div>
        <div className="card"><div className="k">Descontos</div><div className="v">{brl(t.inss + t.irrf)}</div><div className="d">INSS {brl(t.inss)} · IR {brl(t.irrf)}</div></div>
        <div className="card"><div className="k">Líquido no ano</div><div className="v">{brl(t.total_no_bolso)}</div><div className="d">{hasMei ? `salário ${brl(t.liquido)} + MEI ${brl(t.mei_lucro)}` : "do salário"}</div></div>
        <div className="card"><div className="k">Acerto na declaração</div><div className="v">{saldo(p.declaracao.saldo)}</div><div className="d">{p.declaracao.texto}</div></div>
        <div className="card"><div className="k">Renda líquida depois do acerto</div><div className="v">{brl(p.renda_liquida_ano)}</div><div className="d">≈ {brl(p.renda_liquida_ano / 12)} por mês</div></div>
      </div>
      <table><thead><tr><th>Mês</th>{cols.map(([, h]) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{p.meses.map((m) => (
          <tr key={m.mes}><td>{m.mes}{m.ferias_terco > 0 && <span className="tag" style={{ marginLeft: 6 }}>férias</span>}{m.decimo_terceiro > 0 && <span className="tag" style={{ marginLeft: 6 }}>13º</span>}</td>
            {cols.map(([k]) => <td key={k} className={k === "liquido" || k === "total_no_bolso" ? undefined : "muted"}>{k === "liquido" || k === "total_no_bolso" ? <b>{brl(m[k] as number)}</b> : brl(m[k] as number)}</td>)}</tr>
        ))}
          <tr><td><b>Total</b></td>{cols.map(([k]) => <td key={k}><b>{brl(t[k as string])}</b></td>)}</tr></tbody></table>
      <p className="muted small">Supõe: {p.supoe.join("; ")}.</p>
    </>
  );
}

export default function IrResult({ r }: { r: Result }) {
  const best = r[r.melhor];
  const p = r.pgbl;
  return (
    <>
      <div className="grid">
        <div className="card"><div className="k">Melhor modelo</div><div className="v">{r.melhor === "completa" ? "Completa" : "Simplificada"}</div><div className="d">{brl(r.diferenca, 2)} a menos de imposto que a outra</div></div>
        <div className="card"><div className="k">Imposto devido no ano</div><div className="v">{brl(best.imposto_devido, 2)}</div><div className="d">alíquota efetiva {pct(best.aliquota_efetiva, 1)}</div></div>
        <div className="card"><div className="k">Na declaração</div><div className="v">{saldo(best.saldo)}</div><div className="d">já descontado o IR retido{r.payroll.irrf_estimado ? " (estimado)" : ""}</div></div>
        <div className="card"><div className="k">Regras usadas</div><div className="v">{r.rules_year}</div><div className="d">{r.cached ? "simulação guardada (nada mudou)" : "calculado agora"}</div></div>
      </div>

      {r.avisos.length > 0 && <div className="card warn"><b>Antes de decidir</b><ul>{r.avisos.map((w) => <li key={w.texto}><span className={`pill ${NIVEL[w.nivel]}`} style={{ marginRight: 6 }}>{w.nivel === "alerta" ? "alerta" : w.nivel === "atencao" ? "atenção" : "info"}</span>{w.texto}</li>)}</ul></div>}

      {r.projecao_ano && <YearProjection p={r.projecao_ano} />}

      <h3>A conta, passo a passo</h3>
      <div className="detail">
        <ModelCard m={r.simplificada} best={r.melhor === "simplificada"} />
        <ModelCard m={r.completa} best={r.melhor === "completa"} />
      </div>

      <h3>PGBL: quanto economiza de verdade</h3>
      {!p.disponivel ? <p className="muted">{p.motivo}</p> : <>
        <div className="grid">
          <div className="card"><div className="k">Limite dedutível (12%)</div><div className="v">{brl(p.limite)}</div><div className="d">já aportado: {brl(p.aportado)}</div></div>
          <div className="card"><div className="k">Aporte de empate</div><div className="v">{p.empate == null ? "não empata" : brl(p.empate)}</div><div className="d">{p.empate === 0 ? "a completa já vale a pena sem PGBL" : "abaixo disso o PGBL não reduz o imposto"}</div></div>
          <div className="card"><div className="k">Economia no limite</div><div className="v">{brl(p.economia_no_limite)}</div><div className="d">{pct(p.economia_por_real_no_limite, 1)} do aporte{p.economia_por_real_no_limite < r.completa.aliquota_marginal - 0.001 ? `, não ${pct(r.completa.aliquota_marginal, 1)}` : " (a alíquota cheia)"}</div></div>
          <div className="card"><div className="k">Falta para o limite</div><div className="v">{brl(p.falta_para_o_limite)}</div><div className="d">aporte até 31/12 para valer no ano</div></div>
        </div>
        <PgblCurve curva={p.curva} empate={p.empate} />
        <p className="muted small">{p.resgate} Compare também taxa de administração e carregamento: taxa alta come a vantagem.</p>
      </>}

      {r.fgts && <>
        <h3>FGTS</h3>
        <div className="grid">
          <div className="card"><div className="k">Depósito por mês</div><div className="v">{brl(r.fgts.deposito_mensal)}</div><div className="d">8% do salário, pago pela empresa</div></div>
          <div className="card"><div className="k">Depósitos no ano</div><div className="v">{brl(r.fgts.depositos_ano)}</div><div className="d">inclui terço de férias e 13º</div></div>
          {r.fgts.saldo_fim_estimado != null && <div className="card"><div className="k">Saldo estimado em 31/12</div><div className="v">{brl(r.fgts.saldo_fim_estimado)}</div><div className="d">de {brl(r.fgts.saldo_inicio ?? 0)} no início, com juros de 3% ao ano</div></div>}
        </div>
        <p className="muted small">Não muda o imposto: o depósito não sai do seu salário, não é tributado e o saque é isento. É seu, mas fica bloqueado até demissão sem justa causa, compra da casa própria, aposentadoria ou outras hipóteses da lei (Lei 8.036/1990).</p>
      </>}

      {r.patrimonio && <>
        <h3>Patrimônio (ficha Bens e Direitos)</h3>
        <table><thead><tr><th>Grupo</th><th>Código do grupo</th><th>Itens</th><th>Pelo custo</th></tr></thead>
          <tbody>{r.patrimonio.grupos.map((g) => <tr key={g.grupo}><td>{g.grupo}</td><td className="muted">{g.codigo}</td><td>{g.itens}</td><td><b>{brl(g.valor)}</b></td></tr>)}
            <tr><td><b>Total</b></td><td></td><td></td><td><b>{brl(r.patrimonio.total)}</b></td></tr></tbody></table>
        <p className="muted small">{r.patrimonio.obriga_declarar ? <b className="negativo">Passa do limite de {brl(r.patrimonio.limite_obrigatoriedade ?? 0)}: só o patrimônio já obriga a declarar. </b>
          : r.patrimonio.limite_obrigatoriedade ? `Abaixo do limite de ${brl(r.patrimonio.limite_obrigatoriedade)} que obriga a declarar só pelo patrimônio. ` : ""}
          {r.patrimonio.dividas_a_declarar > 0 && <>Financiamentos com {brl(r.patrimonio.dividas_a_declarar)} de saldo vão também em Dívidas e Ônus. </>}
          Bens entram pelo custo de aquisição, nunca pelo valor de mercado.</p>
      </>}
      {(r.plano_no_cpf_economizaria != null || r.mei || r.payroll.decimo_terceiro) && <h3>Detalhes</h3>}
      <div className="detail">
        {r.plano_no_cpf_economizaria != null && <section><h5>Plano de saúde pago pelo MEI</h5>
          <div className="kv"><span>Imposto a menos se essa parte fosse paga no seu CPF</span><b>{brl(r.plano_no_cpf_economizaria)}</b></div>
          <p className="small">Hipótese para levar ao contador: pagar o plano pela empresa e pela pessoa física tem efeitos diferentes na contabilidade do MEI.</p></section>}
        {r.mei && <section><h5>MEI ({ATIVIDADE[r.mei.atividade] ?? r.mei.atividade})</h5>
          <div className="kv"><span>Faturamento</span><b>{brl(r.mei.receita)}</b></div>
          <div className="kv"><span>Lucro</span><b>{brl(r.mei.lucro)}</b></div>
          <div className="kv"><span>Limite isento ({pct(r.mei.presuncao, 0)} da receita − DAS)</span><b>{brl(r.mei.limite_isento)}</b></div>
          <div className="kv"><span>Isento (vai em "rendimentos isentos")</span><b>{brl(r.mei.isento)}</b></div>
          <div className="kv"><span>Tributável (soma na declaração)</span><b>{brl(r.mei.tributavel)}</b></div>
          <p className="small">{r.mei.escrituracao ? "Com escrituração contábil, todo o lucro comprovado pode ser isento (LC 123/2006, art. 14, §2º)." : "Sem escrituração, o isento fica limitado à presunção (LC 123/2006, art. 14, §1º)."}</p></section>}
        {r.payroll.decimo_terceiro && <section><h5>13º salário (tributação exclusiva)</h5>
          <div className="kv"><span>Bruto</span><b>{brl(r.payroll.decimo_terceiro.bruto, 2)}</b></div>
          <div className="kv"><span>INSS</span><b>{brl(r.payroll.decimo_terceiro.inss, 2)}</b></div>
          <div className="kv"><span>IR na fonte</span><b>{brl(r.payroll.decimo_terceiro.ir, 2)}</b></div>
          <p className="small">Não entra na base de nenhum dos dois modelos.</p></section>}
      </div>
      <p className="muted small">{r.aviso_legal}</p>
    </>
  );
}
