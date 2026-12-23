// Tipos e conversões do módulo IR. As respostas espelham analyzer/ir/schemas.py.

export type Num = number | "";

export interface DependentForm { tipo: "filho" | "conjuge" | "pai_mae" | "outro"; idade: Num; educacao_anual: Num; saude_anual: Num; renda_tributavel_anual: Num }

export type AssetKind = "casa" | "apartamento" | "terreno" | "veiculo" | "investimento" | "participacao_mei" | "outro";
export interface AssetForm { tipo: AssetKind; valor_pago: Num; financiado: boolean; saldo_devedor: Num }
export const EMPTY_ASSET: AssetForm = { tipo: "casa", valor_pago: "", financiado: false, saldo_devedor: "" };

export const EMPTY_DEPENDENT: DependentForm = { tipo: "filho", idade: "", educacao_anual: "", saude_anual: "", renda_tributavel_anual: "" };

export const EMPTY_FORM = {
  // informativas (não entram na conta, ajudam nos avisos)
  estado_civil: "solteiro" as "solteiro" | "casado" | "uniao_estavel" | "separado" | "viuvo",
  conjuge_renda: "nao" as "nao" | "sim_separado" | "sim_dependente",
  objetivo: "pagar_menos" as "pagar_menos" | "organizar" | "contador",
  dependentes: [] as DependentForm[],
  salario_mensal: "" as Num, meses_trabalhados: 12, inss_mensal: "" as Num, irrf_mensal: "" as Num,
  decimo_terceiro: true, ferias: true, mes_ferias: 1, fgts_saldo: "" as Num, contribui_previdencia_oficial: true,
  outros_tributaveis_anual: "" as Num, irrf_outros_anual: "" as Num,
  mei: { ativo: false, atividade: "servicos", ocupacao: "", cnae: "", receita_anual: "" as Num, das_anual: "" as Num, outras_despesas_anual: "" as Num, escrituracao: false, lucro_contabil_anual: "" as Num },
  saude_titular_anual: "" as Num, plano_saude_cpf_anual: "" as Num, plano_saude_mei_anual: "" as Num, reembolsos_saude_anual: "" as Num,
  educacao_titular_anual: "" as Num, pensao_alimenticia_anual: "" as Num,
  bens: [] as AssetForm[],
  pgbl_anual: "" as Num, horizonte_pgbl: "nao_sei" as "curto" | "medio" | "longo" | "nao_sei", reserva_separada: "nao_sei" as "sim" | "nao" | "nao_sei",
};
export type IrForm = typeof EMPTY_FORM;

const n = (v: Num) => (v === "" ? 0 : v);
const opt = (v: Num) => (v === "" ? null : v);

/** Formulário -> corpo aceito pela API (vazio vira 0; INSS, IR retido e lucro contábil vazios viram "estimar"). */
export function toAnswers(f: IrForm): Record<string, unknown> {
  return {
    ...f,
    dependentes: f.dependentes.map((d) => ({ ...d, idade: opt(d.idade), educacao_anual: n(d.educacao_anual), saude_anual: n(d.saude_anual), renda_tributavel_anual: n(d.renda_tributavel_anual) })),
    salario_mensal: n(f.salario_mensal), inss_mensal: opt(f.inss_mensal), irrf_mensal: opt(f.irrf_mensal), fgts_saldo: opt(f.fgts_saldo),
    outros_tributaveis_anual: n(f.outros_tributaveis_anual), irrf_outros_anual: n(f.irrf_outros_anual),
    mei: { ...f.mei, receita_anual: n(f.mei.receita_anual), das_anual: n(f.mei.das_anual), outras_despesas_anual: n(f.mei.outras_despesas_anual), lucro_contabil_anual: opt(f.mei.lucro_contabil_anual) },
    saude_titular_anual: n(f.saude_titular_anual), plano_saude_cpf_anual: n(f.plano_saude_cpf_anual), plano_saude_mei_anual: n(f.plano_saude_mei_anual), reembolsos_saude_anual: n(f.reembolsos_saude_anual),
    bens: f.bens.map((b) => ({ ...b, valor_pago: n(b.valor_pago), saldo_devedor: b.financiado ? n(b.saldo_devedor) : 0 })),
    educacao_titular_anual: n(f.educacao_titular_anual), pensao_alimenticia_anual: n(f.pensao_alimenticia_anual), pgbl_anual: n(f.pgbl_anual),
  };
}

/** Respostas guardadas -> formulário (0 volta a ser campo vazio, para não poluir a tela). */
export function fromAnswers(a: Record<string, any>): IrForm {
  const blank = (v: unknown): Num => (v == null || v === 0 ? "" : Number(v));
  const out: Record<string, any> = { ...EMPTY_FORM };
  for (const [k, def] of Object.entries(EMPTY_FORM)) {
    if (!(k in a)) continue;
    out[k] = typeof def === "string" && def === "" ? blank(a[k]) : a[k];
  }
  out.mei = { ...EMPTY_FORM.mei, ...(a.mei ?? {}) };
  for (const k of ["receita_anual", "das_anual", "outras_despesas_anual", "lucro_contabil_anual"]) out.mei[k] = blank(out.mei[k]);
  // formato antigo: um valor de plano de saúde e quem pagava
  if (a.plano_saude_anual && !a.plano_saude_cpf_anual && !a.plano_saude_mei_anual) {
    out[a.plano_pago_por === "cnpj" ? "plano_saude_mei_anual" : "plano_saude_cpf_anual"] = blank(a.plano_saude_anual);
  }
  out.bens = (a.bens ?? []).map((b: any) => ({ ...EMPTY_ASSET, ...b, valor_pago: blank(b.valor_pago), saldo_devedor: blank(b.saldo_devedor) }));
  out.dependentes = (a.dependentes ?? []).map((d: any) => ({ ...EMPTY_DEPENDENT, ...d, idade: d.idade ?? "", educacao_anual: blank(d.educacao_anual), saude_anual: blank(d.saude_anual), renda_tributavel_anual: blank(d.renda_tributavel_anual) }));
  return out as IrForm;
}

export interface Line { label: string; valor: number; regra: string | null; nota: string }
export interface Model {
  modelo: string; rendimentos_tributaveis: number; deducoes: number; base: number; imposto_tabela: number; reducao: number;
  imposto_devido: number; ir_retido: number; saldo: number; aliquota_efetiva: number; aliquota_marginal: number; linhas: Line[];
  detalhe_deducoes?: Record<string, number>; pgbl_limite?: number;
}
export interface IrResult {
  year: number; rules_year: number; rules_version: string; melhor: "simplificada" | "completa"; diferenca: number;
  simplificada: Model; completa: Model;
  payroll: { salarios: number; terco_ferias: number; inss_mensal: number; inss_anual: number; inss_estimado: boolean; irrf_mensal: number; irrf_anual: number; irrf_estimado: boolean; decimo_terceiro: null | { bruto: number; inss: number; ir: number } };
  mei: null | { atividade: string; presuncao: number; receita: number; lucro: number; limite_isento: number; isento: number; tributavel: number; escrituracao: boolean; acima_do_limite_mei: boolean };
  pgbl: { disponivel: boolean; motivo?: string; limite: number; aportado: number; falta_para_o_limite: number; empate: number | null; economia_atual: number; economia_no_limite: number; economia_por_real_no_limite: number; curva: { aporte: number; economia: number }[]; resgate: string };
  plano_no_cpf_economizaria: number | null;
  fgts: null | { deposito_mensal: number; depositos_ano: number; base: number; saldo_inicio: number | null; saldo_fim_estimado: number | null };
  projecao_ano: null | {
    meses: { mes: string; salario: number; ferias_terco: number; decimo_terceiro: number; bruto: number; inss: number; irrf: number; liquido: number; fgts: number; mei_lucro: number; total_no_bolso: number }[];
    totais: Record<string, number>; declaracao: { modelo: string; saldo: number; ano_pagamento: number; texto: string }; renda_liquida_ano: number; supoe: string[];
  };
  patrimonio: null | { grupos: { grupo: string; codigo: string; itens: number; valor: number }[]; total: number; dividas_a_declarar: number; limite_obrigatoriedade: number | null; obriga_declarar: boolean };
  avisos: { nivel: "info" | "atencao" | "alerta"; texto: string }[];
  aviso_legal: string; simulation_id: number | null; cached: boolean;
}
export interface Profile { id: number; year: number; label: string; scenario: boolean; step: number; created_at: string; updated_at: string; answers?: Record<string, unknown> }
export interface IrRule {
  year: number; key: string; value: unknown; unit: "pct" | "brl" | "table"; category: string; label: string; legal_basis: string | null;
  source_url: string | null; source_trust: number; evidence: string | null; status: string; note: string | null; auto: boolean;
  updated_at: string; checked_at: string; checked_by: string;
}

export interface Occupation { occupation: string; cnae: string; atividade: string }
export interface Occupations { occupations: Occupation[]; source_url: string; page_modified: string | null; fetched_at: string; total: number }
