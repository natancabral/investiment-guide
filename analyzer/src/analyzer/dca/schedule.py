"""Quando cada plano de compra recorrente roda (funções puras, horário de Brasília).

Diária: todo dia no horário. Semanal: no dia da semana (0 = segunda). Mensal: no dia do mês (1 a 28).
Com o app fechado no horário, o agendamento mais recente roda quando o app voltar se o atraso couber em
`catchup_hours`; os anteriores a ele são pulados (nunca compra vários de uma vez para "tirar o atraso").
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
_SPAN = 62  # dias examinados para frente/para trás: cobre qualquer frequência


def _time(plan: dict) -> time:
    t = plan.get("time_of_day") or time(10, 0)
    return time.fromisoformat(t) if isinstance(t, str) else t


def _matches(plan: dict, d: date) -> bool:
    freq = plan["frequency"]
    if freq == "diaria":
        return True
    if freq == "semanal":
        return d.weekday() == int(plan["day_of_week"])
    if freq == "mensal":
        return d.day == int(plan["day_of_month"])
    raise ValueError(f"frequência desconhecida: {freq}")


def _at(plan: dict, d: date) -> datetime:
    return datetime.combine(d, _time(plan), tzinfo=TZ)


def next_run(plan: dict, after: datetime) -> datetime:
    """Primeiro horário do plano estritamente depois de `after`."""
    start = after.astimezone(TZ).date()
    for i in range(_SPAN):
        d = start + timedelta(days=i)
        if _matches(plan, d) and (at := _at(plan, d)) > after:
            return at
    raise ValueError("plano sem horário nos próximos dias")


def last_due(plan: dict, now: datetime) -> datetime | None:
    """Horário mais recente do plano que já passou (<= now)."""
    start = now.astimezone(TZ).date()
    for i in range(_SPAN):
        d = start - timedelta(days=i)
        if _matches(plan, d) and (at := _at(plan, d)) <= now:
            return at
    return None


def pending(plan: dict, now: datetime) -> tuple[datetime | None, datetime | None, int]:
    """O que fazer com um plano vencido (`next_run_at` <= now).

    Devolve (rodar, pular, perdidos): `rodar` é o horário que deve rodar agora (ou None se o atraso passou de
    `catchup_hours`); `pular` é o horário que fica registrado como pulado (ou None); `perdidos` conta os horários
    que passaram sem rodar, para a mensagem.
    """
    first = plan.get("next_run_at")
    if first is None or first > now:
        return None, None, 0
    latest = last_due(plan, now) or first
    missed = 0
    t = first
    while t < latest:  # horários entre o primeiro vencido e o mais recente
        missed += 1
        t = next_run(plan, t)
    late = now - latest
    if late <= timedelta(hours=int(plan.get("catchup_hours", 48))):
        return latest, (first if missed else None), missed
    return None, latest, missed + 1


def month_start(now: datetime) -> datetime:
    local = now.astimezone(TZ)
    return datetime(local.year, local.month, 1, tzinfo=TZ)
