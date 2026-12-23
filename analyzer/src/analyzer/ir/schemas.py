"""Respostas do questionário do IR. Tudo opcional, exceto o ano: o que faltar vira suposição explícita."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = float
Atividade = Literal["servicos", "comercio", "industria", "transporte_cargas", "transporte_passageiros"]


class Dependent(BaseModel):
    model_config = ConfigDict(extra="allow")
    tipo: Literal["filho", "conjuge", "pai_mae", "outro"] = "filho"
    idade: int | None = Field(None, ge=0, le=120)
    educacao_anual: Money = Field(0, ge=0)
    saude_anual: Money = Field(0, ge=0)
    renda_tributavel_anual: Money = Field(0, ge=0)   # entra na declaração de quem declara o dependente


class Mei(BaseModel):
    model_config = ConfigDict(extra="allow")
    ativo: bool = False
    atividade: Atividade = "servicos"
    ocupacao: str = ""
    cnae: str = ""                                   # preenchido ao escolher na lista oficial
    receita_anual: Money = Field(0, ge=0)
    das_anual: Money = Field(0, ge=0)
    outras_despesas_anual: Money = Field(0, ge=0)
    escrituracao: bool = False                       # escrituração contábil (contador com balanço)
    lucro_contabil_anual: Money | None = Field(None, ge=0)


AssetKind = Literal["casa", "apartamento", "terreno", "veiculo", "investimento", "participacao_mei", "outro"]


class Asset(BaseModel):
    """Um bem da ficha Bens e Direitos. Declara-se pelo custo (o que foi pago), não pelo valor de mercado."""
    model_config = ConfigDict(extra="allow")
    tipo: AssetKind = "outro"
    valor_pago: Money = Field(0, ge=0)               # custo de aquisição pago até 31/12 (inclui reformas no imóvel)
    financiado: bool = False
    saldo_devedor: Money = Field(0, ge=0)            # vai em Dívidas e Ônus se passar de R$ 5 mil


class Answers(BaseModel):
    """extra=allow: perguntas só informativas (estado civil, objetivos) ficam guardadas junto."""
    model_config = ConfigDict(extra="allow")
    year: int = Field(ge=2025, le=2035)

    # rendimentos do trabalho com carteira (CLT)
    salario_mensal: Money = Field(0, ge=0)
    meses_trabalhados: int = Field(12, ge=0, le=12)
    inss_mensal: Money | None = Field(None, ge=0)     # do holerite; vazio = estimar pela tabela
    irrf_mensal: Money | None = Field(None, ge=0)     # do holerite; vazio = estimar
    decimo_terceiro: bool = True
    ferias: bool = True
    mes_ferias: int = Field(1, ge=1, le=12)           # mês em que recebe férias + 1/3 (para a projeção mensal)
    fgts_saldo: Money | None = Field(None, ge=0)      # saldo do extrato do FGTS no início do ano (opcional)
    contribui_previdencia_oficial: bool = True        # INSS ou regime próprio (exigido para deduzir PGBL)

    # outras rendas tributáveis (aluguel, autônomo, outro emprego) e o IR já retido nelas
    outros_tributaveis_anual: Money = Field(0, ge=0)
    irrf_outros_anual: Money = Field(0, ge=0)
    mei: Mei = Mei()

    # família e despesas
    dependentes: list[Dependent] = Field(default_factory=list, max_length=20)
    saude_titular_anual: Money = Field(0, ge=0)
    plano_saude_cpf_anual: Money = Field(0, ge=0)      # pago por você (CPF ou desconto em folha): deduz
    plano_saude_mei_anual: Money = Field(0, ge=0)      # pago pela empresa (MEI/CNPJ): não deduz na pessoa física
    # formato antigo (um valor só e quem pagava): convertido no validador abaixo
    plano_saude_anual: Money = Field(0, ge=0)
    plano_pago_por: Literal["cpf", "cnpj"] = "cpf"
    reembolsos_saude_anual: Money = Field(0, ge=0)
    educacao_titular_anual: Money = Field(0, ge=0)
    pensao_alimenticia_anual: Money = Field(0, ge=0)   # judicial ou por escritura
    pgbl_anual: Money = Field(0, ge=0)                 # já aportado no ano

    # patrimônio em 31/12 (ficha Bens e Direitos e obrigatoriedade de declarar)
    bens: list[Asset] = Field(default_factory=list, max_length=60)

    # objetivos: não viram recomendação, só entram nos riscos mostrados
    horizonte_pgbl: Literal["curto", "medio", "longo", "nao_sei"] = "nao_sei"
    reserva_separada: Literal["sim", "nao", "nao_sei"] = "nao_sei"

    @model_validator(mode="after")
    def _legacy_health_plan(self) -> Answers:
        """Respostas salvas antes da divisão CPF/MEI: o valor único vai para o lado de quem pagava."""
        if self.plano_saude_anual and not (self.plano_saude_cpf_anual or self.plano_saude_mei_anual):
            if self.plano_pago_por == "cnpj":
                self.plano_saude_mei_anual = self.plano_saude_anual
            else:
                self.plano_saude_cpf_anual = self.plano_saude_anual
        self.plano_saude_anual = 0
        return self
