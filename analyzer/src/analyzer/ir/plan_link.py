"""Ponte entre o módulo IR e o Plano de Ação: quanto o PGBL economiza de verdade para esta pessoa.

Com um perfil do questionário de IR, usa todas as respostas (INSS, dependentes, saúde, MEI, PGBL já aportado).
Sem perfil, monta um caso mínimo com a renda mensal do plano (salário CLT, INSS estimado, sem outras deduções).
Nos dois casos a economia sai do motor do IR, que já desconta o "empate" com a declaração simplificada.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from analyzer.ir import engine
from analyzer.ir import rules as ir_rules
from analyzer.ir.schemas import Answers


@dataclass
class IrContext:
    source: str                      # perfil | renda
    year: int
    rules_year: int
    rules_version: str
    limit_year: float                # quanto ainda cabe no limite de 12% neste ano
    already: float                   # PGBL já aportado no ano (do perfil)
    break_even: float | None         # aporte a partir do qual a completa vence a simplificada
    best_now: str                    # melhor modelo sem aporte novo
    savings: Callable[[float], float] = field(repr=False)  # aporte novo no ano -> IR a menos
    profile_id: int | None = None
    profile_label: str = ""
    pending: list[str] = field(default_factory=list)
    fgts: dict | None = None         # depósitos do ano e saldo informado (só com perfil, que diz que é CLT)

    def summary(self) -> dict:
        """O que fica guardado no histórico do plano (plan_runs.result) para saber de onde veio a conta."""
        return {"source": self.source, "profile_id": self.profile_id, "profile_label": self.profile_label,
                "year": self.year, "rules_year": self.rules_year, "rules_version": self.rules_version,
                "limit_year": round(self.limit_year, 2), "already": round(self.already, 2),
                "break_even": None if self.break_even is None else round(self.break_even, 2),
                "best_now": self.best_now, "pending": self.pending, "fgts": self.fgts}


def context(answers: Answers, meta: dict, source: str, profile: dict | None = None) -> IrContext:
    v = meta["values"]
    already = answers.pgbl_anual
    full_limit = engine.models(answers, v)["completa"]["pgbl_limite"]
    base = engine.best_tax(answers, v, already)

    def savings(extra: float) -> float:
        return max(0.0, base - engine.best_tax(answers, v, already + max(0.0, extra)))

    p = engine.pgbl_analysis(answers, v)
    m = engine.models(answers, v)
    best = "completa" if m["completa"]["imposto_devido"] < m["simplificada"]["imposto_devido"] else "simplificada"
    return IrContext(source=source, year=answers.year, rules_year=meta["rules_year"], rules_version=meta["version"],
                     limit_year=max(0.0, full_limit - already), already=already,
                     break_even=p.get("empate") if p.get("disponivel") else None, best_now=best, savings=savings,
                     profile_id=profile["id"] if profile else None, profile_label=profile["label"] if profile else "",
                     pending=[x["label"] for x in meta.get("pending", [])],
                     fgts=engine.fgts(answers, v) if source == "perfil" else None)


def from_profile(profile: dict, meta: dict | None = None) -> IrContext:
    a = Answers.model_validate({**profile["answers"], "year": profile["year"]})
    return context(a, meta or ir_rules.load(profile["year"]), "perfil", profile)


def from_income(gross_monthly: float, year: int | None = None, meta: dict | None = None) -> IrContext:
    year = year or date.today().year
    a = Answers(year=year, salario_mensal=gross_monthly)
    return context(a, meta or ir_rules.load(year), "renda")
