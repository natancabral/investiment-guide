"""Simulação anual do IRPF: declaração simplificada x completa, com a conta passo a passo.

Funções puras: recebem as respostas e os valores das regras (dict de ir/rules.py) e não tocam no banco.
Cada linha do resultado diz qual regra usou, para a tela mostrar a fonte. Estimativa educacional:
não substitui o programa da Receita nem o contador.
"""

from __future__ import annotations

from analyzer.ir.schemas import Answers

TI_WORDS = ("program", "software", "desenvolv", "sistema", "tecnologia", "ti ", "dados", "web", "app")


def brl(v: float, digits: int = 2) -> str:
    """R$ 1.234,56 (formato brasileiro, para textos de aviso)."""
    s = f"{v:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def r2(v: float) -> float:
    return round(v + 0.0, 2)


# --- tabelas -----------------------------------------------------------------------------------------

def progressive(base: float, table: list[dict]) -> float:
    """Imposto pela tabela progressiva (alíquota da faixa menos a parcela a deduzir)."""
    if base <= 0:
        return 0.0
    for row in table:
        if row["ate"] is None or base <= row["ate"]:
            return max(0.0, base * row["aliquota"] - row["deduzir"])
    return 0.0


def reduction(income: float, red: dict | None) -> float:
    """Redução da Lei 15.270/2025 (mensal ou anual), antes do limite do imposto calculado."""
    if not red or income > red["limite"]:
        return 0.0
    if income <= red["ate"]:
        return red["maximo"]
    return max(0.0, red["a"] - red["b"] * income)


def tax_after_reduction(base: float, income: float, table: list[dict], red: dict | None) -> float:
    gross = progressive(base, table)
    return max(0.0, gross - min(reduction(income, red), gross))


def inss_employee(salary: float, table: list[dict]) -> float:
    """INSS progressivo do empregado: cada faixa paga a própria alíquota, até o teto."""
    total, floor = 0.0, 0.0
    for row in table:
        top = row["ate"]
        if salary <= floor:
            break
        total += (min(salary, top) - floor) * row["aliquota"]
        floor = top
    return total


# --- partes da conta ---------------------------------------------------------------------------------

def mei_split(a: Answers, v: dict) -> dict | None:
    """Lucro do MEI: parcela isenta (presunção x receita - DAS, ou todo o lucro com escrituração) e tributável."""
    m = a.mei
    if not m.ativo or m.receita_anual <= 0:
        return None
    pct = v["mei_presuncao"][m.atividade]
    lucro = (m.lucro_contabil_anual if m.escrituracao and m.lucro_contabil_anual is not None
             else m.receita_anual - m.das_anual - m.outras_despesas_anual)
    lucro = max(0.0, lucro)
    presumido = max(0.0, pct * m.receita_anual - m.das_anual)
    isento = lucro if m.escrituracao else min(lucro, presumido)
    return {"atividade": m.atividade, "presuncao": pct, "receita": r2(m.receita_anual), "lucro": r2(lucro),
            "limite_isento": r2(presumido), "isento": r2(isento), "tributavel": r2(lucro - isento),
            "escrituracao": m.escrituracao, "acima_do_limite_mei": m.receita_anual > v["mei_limite"]}


def payroll(a: Answers, v: dict) -> dict:
    """Salário, férias, INSS e IR retido no ano (do holerite ou estimados), e o 13º (tributação exclusiva)."""
    s, months = a.salario_mensal, a.meses_trabalhados
    inss_table = v["inss_tabela"]
    third = s / 3 if a.ferias and s > 0 and months > 0 else 0.0
    inss_est = a.inss_mensal is None
    inss_m = inss_employee(s, inss_table) if inss_est else a.inss_mensal
    inss_third = inss_employee(s + third, inss_table) - inss_employee(s, inss_table) if third else 0.0
    n_dep = len(a.dependentes)
    dep_m = v["dependente_mensal"] * n_dep
    pensao_m = a.pensao_alimenticia_anual / 12

    def irrf_month(gross: float, inss: float) -> float:
        # na fonte vale o maior: deduções legais ou o desconto simplificado mensal
        base = gross - max(inss + dep_m + pensao_m, v["desconto_simplificado_mensal"])
        return tax_after_reduction(base, gross, v["tabela_mensal"], v.get("reducao_mensal"))

    irrf_est = a.irrf_mensal is None
    irrf_m = irrf_month(s, inss_m) if irrf_est else a.irrf_mensal
    irrf_third = irrf_month(s + third, inss_m + inss_third) - irrf_month(s, inss_m) if third else 0.0
    thirteenth = None
    if a.decimo_terceiro and s > 0 and months > 0:
        g13 = s * months / 12
        i13 = inss_employee(g13, inss_table)
        base13 = g13 - i13 - dep_m - pensao_m
        thirteenth = {"bruto": r2(g13), "inss": r2(i13),
                      "ir": r2(tax_after_reduction(base13, g13, v["tabela_mensal"], v.get("reducao_mensal")))}
    return {
        "salarios": r2(s * months), "terco_ferias": r2(third), "inss_mensal": r2(inss_m),
        "inss_anual": r2(inss_m * months + inss_third), "inss_estimado": inss_est,
        "irrf_mensal": r2(irrf_m), "irrf_anual": r2(irrf_m * months + irrf_third), "irrf_estimado": irrf_est,
        "decimo_terceiro": thirteenth,
    }


def _line(label: str, value: float, rule: str | None = None, note: str = "") -> dict:
    return {"label": label, "valor": r2(value), "regra": rule, "nota": note}


def _health(a: Answers, plano_no_cpf: bool) -> float:
    """Saúde dedutível. plano_no_cpf=True testa a hipótese de a parte paga pelo MEI passar para o CPF."""
    plano = a.plano_saude_cpf_anual + (a.plano_saude_mei_anual if plano_no_cpf else 0.0)
    total = a.saude_titular_anual + plano + sum(d.saude_anual for d in a.dependentes)
    return max(0.0, total - a.reembolsos_saude_anual)


def _education(a: Answers, v: dict) -> float:
    teto = v["educacao_teto"]
    return min(a.educacao_titular_anual, teto) + sum(min(d.educacao_anual, teto) for d in a.dependentes)


def models(a: Answers, v: dict, pgbl: float | None = None, plano_no_cpf: bool | None = None) -> dict:
    """As duas declarações. pgbl e plano_no_cpf permitem testar cenários sem mexer nas respostas."""
    pay = payroll(a, v)
    mei = mei_split(a, v)
    mei_trib = mei["tributavel"] if mei else 0.0
    own = pay["salarios"] + pay["terco_ferias"] + a.outros_tributaveis_anual + mei_trib
    dep_income = sum(d.renda_tributavel_anual for d in a.dependentes)
    irrf = pay["irrf_anual"] + a.irrf_outros_anual
    table, red = v["tabela_anual"], v.get("reducao_anual")

    # simplificada: dependentes não trazem dedução, então ficam de fora (e a renda deles também)
    desconto = min(v["desconto_simplificado_pct"] * own, v["desconto_simplificado_teto"])
    base_s = max(0.0, own - desconto)
    tax_s = tax_after_reduction(base_s, own, table, red)

    trib_c = own + dep_income
    pgbl_value = a.pgbl_anual if pgbl is None else pgbl
    pgbl_limit = v["pgbl_pct"] * trib_c if a.contribui_previdencia_oficial else 0.0
    pgbl_ded = min(pgbl_value, pgbl_limit)
    no_cpf = bool(plano_no_cpf)
    ded = {
        "inss": pay["inss_anual"],
        "dependentes": v["dependente_anual"] * len(a.dependentes),
        "saude": _health(a, no_cpf),
        "educacao": _education(a, v),
        "pgbl": pgbl_ded,
        "pensao": a.pensao_alimenticia_anual,
    }
    total_ded = sum(ded.values())
    base_c = max(0.0, trib_c - total_ded)
    tax_c = tax_after_reduction(base_c, trib_c, table, red)

    def marginal(base: float, income: float) -> float:
        return (tax_after_reduction(base + 1000, income, table, red) - tax_after_reduction(base, income, table, red)) / 1000

    simp = {
        "modelo": "simplificada", "rendimentos_tributaveis": r2(own), "deducoes": r2(desconto), "base": r2(base_s),
        "imposto_tabela": r2(progressive(base_s, table)), "reducao": r2(progressive(base_s, table) - tax_s),
        "imposto_devido": r2(tax_s), "ir_retido": r2(irrf), "saldo": r2(tax_s - irrf),
        "aliquota_efetiva": round(tax_s / own, 4) if own else 0.0, "aliquota_marginal": marginal(base_s, own),
        "linhas": [
            _line("Rendimentos tributáveis", own),
            _line("Desconto simplificado (20%, até o teto)", -desconto, "desconto_simplificado_teto"),
            _line("Base de cálculo", base_s),
            _line("Imposto pela tabela anual", progressive(base_s, table), "tabela_anual"),
            _line("Redução da Lei 15.270/2025", -(progressive(base_s, table) - tax_s), "reducao_anual"),
            _line("Imposto devido", tax_s),
            _line("IR já retido na fonte", -irrf),
        ],
    }
    comp = {
        "modelo": "completa", "rendimentos_tributaveis": r2(trib_c), "deducoes": r2(total_ded),
        "detalhe_deducoes": {k: r2(x) for k, x in ded.items()}, "base": r2(base_c),
        "imposto_tabela": r2(progressive(base_c, table)), "reducao": r2(progressive(base_c, table) - tax_c),
        "imposto_devido": r2(tax_c), "ir_retido": r2(irrf), "saldo": r2(tax_c - irrf),
        "aliquota_efetiva": round(tax_c / trib_c, 4) if trib_c else 0.0,
        "aliquota_marginal": marginal(base_c, trib_c), "pgbl_limite": r2(pgbl_limit),
        "linhas": [
            _line("Rendimentos tributáveis", trib_c, note="inclui a renda dos dependentes" if dep_income else ""),
            _line("INSS", -ded["inss"], "inss_tabela" if pay["inss_estimado"] else None,
                  "estimado pela tabela" if pay["inss_estimado"] else "informado"),
            _line(f"Dependentes ({len(a.dependentes)})", -ded["dependentes"], "dependente_anual"),
            _line("Saúde", -ded["saude"], None, "sem limite; recibos com CPF/CNPJ do prestador; só o plano pago no CPF"),
            _line("Educação (limite por pessoa)", -ded["educacao"], "educacao_teto"),
            _line("PGBL (até 12% dos rendimentos tributáveis)", -ded["pgbl"], "pgbl_pct"),
            _line("Pensão alimentícia", -ded["pensao"]),
            _line("Base de cálculo", base_c),
            _line("Imposto pela tabela anual", progressive(base_c, table), "tabela_anual"),
            _line("Redução da Lei 15.270/2025", -(progressive(base_c, table) - tax_c), "reducao_anual"),
            _line("Imposto devido", tax_c),
            _line("IR já retido na fonte", -irrf),
        ],
    }
    for m in (simp, comp):  # linhas zeradas só poluem a conta
        m["linhas"] = [x for x in m["linhas"] if x["valor"] != 0 or x["label"] in ("Imposto devido", "Base de cálculo")]
    return {"payroll": pay, "mei": mei, "simplificada": simp, "completa": comp}


def best_tax(a: Answers, v: dict, pgbl: float | None = None, plano_no_cpf: bool | None = None) -> float:
    m = models(a, v, pgbl, plano_no_cpf)
    return min(m["simplificada"]["imposto_devido"], m["completa"]["imposto_devido"])


def pgbl_analysis(a: Answers, v: dict) -> dict:
    """Quanto o PGBL economiza de verdade: os primeiros reais só empatam a completa com a simplificada."""
    limit = models(a, v)["completa"]["pgbl_limite"]
    if limit <= 0:
        return {"disponivel": False, "motivo": "sem contribuição ao INSS ou sem renda tributável, o PGBL não deduz"}
    base = best_tax(a, v, 0)

    def completa(p: float) -> float:
        return models(a, v, p)["completa"]["imposto_devido"]

    simp = models(a, v, 0)["simplificada"]["imposto_devido"]
    if completa(0) <= simp:
        empate = 0.0
    elif completa(limit) > simp:
        empate = None
    else:
        lo, hi = 0.0, limit
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if completa(mid) > simp else (lo, mid)
        empate = hi
    steps = sorted({r2(limit * i / 10) for i in range(11)} | ({r2(empate)} if empate else set()))
    curva = [{"aporte": p, "economia": r2(base - best_tax(a, v, p))} for p in steps]
    no_teto = base - best_tax(a, v, limit)
    atual = base - best_tax(a, v, min(a.pgbl_anual, limit))
    return {
        "disponivel": True, "limite": r2(limit), "aportado": r2(a.pgbl_anual),
        "falta_para_o_limite": r2(max(0.0, limit - a.pgbl_anual)), "empate": None if empate is None else r2(empate),
        "economia_atual": r2(atual), "economia_no_limite": r2(no_teto),
        "economia_por_real_no_limite": round(no_teto / limit, 4) if limit else 0.0,
        "curva": curva,
        "resgate": "Na tabela regressiva o IR no resgate incide sobre o valor TOTAL: 35% até 2 anos, caindo 5 p.p. a "
                   "cada 2 anos, até 10% depois de 10 anos. A dedução adia o imposto; não é isenção.",
    }


ASSET_GROUP = {"casa": ("Imóveis", "01"), "apartamento": ("Imóveis", "01"), "terreno": ("Imóveis", "01"),
               "veiculo": ("Bens móveis (veículos)", "02"), "participacao_mei": ("Participações societárias", "03"),
               "investimento": ("Aplicações, fundos e cripto", "04/07/08"), "outro": ("Outros bens", "99")}
DEBT_MIN = 5000.0  # dívidas até R$ 5 mil em 31/12 não precisam ser declaradas


def assets(a: Answers, v: dict) -> dict | None:
    """Resumo da ficha Bens e Direitos (pelo custo) e se o patrimônio obriga a declarar."""
    if not a.bens:
        return None
    groups: dict[str, dict] = {}
    for b in a.bens:
        name, code = ASSET_GROUP[b.tipo]
        g = groups.setdefault(name, {"grupo": name, "codigo": code, "itens": 0, "valor": 0.0})
        g["itens"] += 1
        g["valor"] += b.valor_pago
    total = sum(b.valor_pago for b in a.bens)
    debts = sum(b.saldo_devedor for b in a.bens if b.financiado and b.saldo_devedor > DEBT_MIN)
    limit = v.get("obrigatoriedade_bens")
    return {"grupos": [{**g, "valor": r2(g["valor"])} for g in groups.values()], "total": r2(total),
            "dividas_a_declarar": r2(debts), "limite_obrigatoriedade": limit,
            "obriga_declarar": bool(limit and total > limit)}


MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def fgts(a: Answers, v: dict) -> dict | None:
    """Depósitos do FGTS no ano (8% sobre salário, terço de férias e 13º) e saldo estimado no fim do ano.
    Não muda o imposto: é patrimônio isento, bloqueado até as hipóteses de saque."""
    s, months = a.salario_mensal, a.meses_trabalhados
    if s <= 0 or months <= 0:
        return None
    pay = payroll(a, v)
    thirteenth = pay["decimo_terceiro"]["bruto"] if pay["decimo_terceiro"] else 0.0
    base = pay["salarios"] + pay["terco_ferias"] + thirteenth
    deposits = v["fgts_pct"] * base
    start = a.fgts_saldo
    # juros de 3% ao ano (a TR, perto de zero, fica de fora): saldo inicial o ano todo, depósitos em média meio ano
    end = None if start is None else start * (1 + v["fgts_juros"]) + deposits * (1 + v["fgts_juros"] / 2)
    return {"deposito_mensal": r2(v["fgts_pct"] * s), "depositos_ano": r2(deposits), "base": r2(base),
            "saldo_inicio": None if start is None else r2(start), "saldo_fim_estimado": None if end is None else r2(end)}


def year_projection(a: Answers, v: dict, best: dict) -> dict | None:
    """O ano mês a mês: salário, férias, 13º (1ª parcela em novembro sem descontos, 2ª em dezembro com INSS e IR),
    INSS, IR retido, líquido e FGTS; o lucro do MEI dividido pelos meses; e o acerto da declaração no ano seguinte."""
    s, months = a.salario_mensal, a.meses_trabalhados
    mei = mei_split(a, v)
    if (s <= 0 or months <= 0) and not mei:
        return None
    table = v["inss_tabela"]
    dep_m = v["dependente_mensal"] * len(a.dependentes)
    pensao_m = a.pensao_alimenticia_anual / 12

    def irrf(gross: float, inss: float) -> float:
        base = gross - max(inss + dep_m + pensao_m, v["desconto_simplificado_mensal"])
        return tax_after_reduction(base, gross, v["tabela_mensal"], v.get("reducao_mensal"))

    pay = payroll(a, v)
    inss_m, irrf_m = pay["inss_mensal"], pay["irrf_mensal"]
    vac_month = min(a.mes_ferias, months) if months else 0
    g13 = s * months / 12 if a.decimo_terceiro and s > 0 and months > 0 else 0.0
    mei_month = (mei["lucro"] / 12) if mei else 0.0
    rows = []
    for i in range(1, 13):
        salary = s if i <= months else 0.0
        third = s / 3 if a.ferias and salary and i == vac_month else 0.0
        inss = inss_m if salary else 0.0
        tax = irrf_m if salary else 0.0
        if third:  # o mês de férias paga INSS e IR também sobre o terço
            inss += inss_employee(s + third, table) - inss_employee(s, table)
            tax += irrf(s + third, inss_employee(s + third, table)) - irrf(s, inss_employee(s, table))
        d13 = inss13 = irrf13 = 0.0
        if g13 and i == 11:
            d13 = g13 / 2
        if g13 and i == 12:
            d13 = g13 / 2
            inss13 = inss_employee(g13, table)
            irrf13 = tax_after_reduction(g13 - inss13 - dep_m - pensao_m, g13, v["tabela_mensal"], v.get("reducao_mensal"))
        gross = salary + third + d13
        net = gross - inss - tax - inss13 - irrf13
        rows.append({"mes": MONTHS[i - 1], "salario": r2(salary), "ferias_terco": r2(third), "decimo_terceiro": r2(d13),
                     "bruto": r2(gross), "inss": r2(inss + inss13), "irrf": r2(tax + irrf13), "liquido": r2(net),
                     "fgts": r2(v["fgts_pct"] * gross), "mei_lucro": r2(mei_month), "total_no_bolso": r2(net + mei_month)})
    keys = ["salario", "ferias_terco", "decimo_terceiro", "bruto", "inss", "irrf", "liquido", "fgts", "mei_lucro", "total_no_bolso"]
    totals = {k: r2(sum(r[k] for r in rows)) for k in keys}
    saldo = best["saldo"]
    return {
        "meses": rows, "totais": totals,
        "declaracao": {"modelo": best["modelo"], "saldo": r2(saldo), "ano_pagamento": a.year + 1,
                       "texto": (f"a pagar até o fim de maio de {a.year + 1} (dá para parcelar)" if saldo > 0.5
                                 else f"a restituir a partir de maio de {a.year + 1}" if saldo < -0.5 else "sem saldo")},
        "renda_liquida_ano": r2(totals["total_no_bolso"] - saldo),
        "supoe": [f"Salário igual nos {months} primeiros meses" if months else "Sem salário com carteira",
                  "13º: 1ª parcela em novembro, sem descontos; 2ª em dezembro, com INSS e IR do 13º inteiro",
                  "Lucro do MEI dividido igualmente pelos 12 meses (sem IR na fonte)",
                  "Não inclui vale-transporte, vale-refeição, plano descontado em folha nem outros descontos do holerite"],
    }


def warnings(a: Answers, v: dict, m: dict, meta: dict) -> list[dict]:
    out: list[dict] = []

    def add(level: str, text: str) -> None:
        out.append({"nivel": level, "texto": text})

    if meta.get("fallback"):
        add("atencao", f"As regras de {meta['year']} ainda não estão no app; a conta usa as de {meta['rules_year']}.")
    for p in meta.get("pending", []):
        add("atencao", f"Regra pendente de confirmação na fonte oficial: {p['label']}.")
    pay, mei = m["payroll"], m["mei"]
    if pay["inss_estimado"] and a.salario_mensal:
        add("info", "INSS estimado pela tabela. Use o valor do holerite ou do informe de rendimentos para mais precisão.")
    if pay["irrf_estimado"] and a.salario_mensal:
        add("info", "IR retido estimado. O valor certo está no informe de rendimentos do empregador.")
    if pay["decimo_terceiro"]:
        add("info", "O 13º tem tributação exclusiva na fonte: não entra na base da simplificada nem da completa.")
    if a.plano_saude_mei_anual:
        add("atencao", f"{brl(a.plano_saude_mei_anual, 0)} de plano de saúde pagos pelo MEI não deduzem na sua "
                       "declaração de pessoa física; só a parte paga no CPF entra. Mudar quem paga é decisão para "
                       "validar com o contador.")
    if a.pgbl_anual and not a.contribui_previdencia_oficial:
        add("alerta", "Sem contribuição ao INSS (ou regime próprio) o PGBL não pode ser deduzido.")
    if a.pgbl_anual > m["completa"]["pgbl_limite"] > 0:
        add("info", "O PGBL aportado passou de 12% da renda tributável: o excedente não deduz neste ano.")
    if any(d.renda_tributavel_anual for d in a.dependentes):
        add("info", "A renda dos dependentes entra na sua declaração completa e pode aumentar o imposto.")
    if mei:
        if mei["acima_do_limite_mei"]:
            add("alerta", "O faturamento do MEI passou do limite anual. Procure o contador: pode haver desenquadramento.")
        das_max = v.get("mei_das_mensal_max")
        if das_max and a.mei.das_anual > das_max * 12 * 1.5:
            add("atencao", f"O DAS informado ({brl(a.mei.das_anual, 0)} no ano) parece alto: o DAS do MEI não passa de "
                           f"{brl(das_max)} por mês. Se incluiu outras despesas, mova-as para 'Outras despesas': só o "
                           "DAS reduz a parte isenta do lucro.")
        if not mei["escrituracao"] and mei["tributavel"] > 0:
            add("atencao", "Sem escrituração contábil, só a parte presumida do lucro do MEI é isenta; o restante "
                           "entra como rendimento tributável. Com balanço feito por contador, a parte isenta pode ser maior.")
        allowed = meta.get("mei_ocupacao_permitida")
        if allowed is False:
            add("alerta", f"A ocupação \"{a.mei.ocupacao}\" não está na lista oficial de ocupações permitidas ao MEI "
                          "(Anexo XI da Resolução CGSN 140/2018). Procure o contador: pode haver desenquadramento.")
        elif allowed is None and any(w in (a.mei.ocupacao or "").lower() + " " for w in TI_WORDS):
            add("atencao", "Várias atividades de tecnologia (como desenvolvimento de software) não são permitidas no MEI. "
                           "Confira sua ocupação na lista oficial do Portal do Empreendedor.")
    if a.mei.ativo and not a.salario_mensal:
        add("info", "Só com MEI não há FGTS: ele vale para quem tem carteira assinada.")
    pat = assets(a, v)
    if pat and pat["obriga_declarar"]:
        add("alerta", f"Bens somando {brl(pat['total'], 0)} (pelo custo) passam de {brl(pat['limite_obrigatoriedade'], 0)}: "
                      "só isso já obriga a entregar a declaração.")
    if any(b.tipo == "participacao_mei" for b in a.bens) and not a.mei.ativo:
        add("info", "Você informou participação em MEI, mas não preencheu a renda do MEI na etapa de outras rendas.")
    total_income = m["completa"]["rendimentos_tributaveis"] + (mei["isento"] if mei else 0)
    if total_income > v.get("irpfm_limite", 600000):
        add("alerta", "Renda anual acima de R$ 600 mil: pode haver tributação mínima (IRPFM). O app ainda não calcula.")
    return out


def simulate(a: Answers, v: dict, meta: dict | None = None) -> dict:
    meta = meta or {}
    m = models(a, v)
    s, c = m["simplificada"], m["completa"]
    best = "completa" if c["imposto_devido"] < s["imposto_devido"] else "simplificada"
    health_cpf = None
    if a.plano_saude_mei_anual:
        health_cpf = r2(best_tax(a, v) - best_tax(a, v, plano_no_cpf=True))
    return {
        "year": a.year, "rules_year": meta.get("rules_year", a.year), "rules_version": meta.get("version"),
        "melhor": best, "diferenca": r2(abs(s["imposto_devido"] - c["imposto_devido"])),
        "simplificada": s, "completa": c, "payroll": m["payroll"], "mei": m["mei"],
        "pgbl": pgbl_analysis(a, v),
        "patrimonio": assets(a, v),
        "fgts": fgts(a, v),
        "projecao_ano": year_projection(a, v, s if best == "simplificada" else c),
        "plano_no_cpf_economizaria": health_cpf,
        "avisos": warnings(a, v, m, meta),
        "aviso_legal": "Simulação educacional. Não substitui o programa da Receita, o contador nem é recomendação "
                       "de investimento.",
    }
