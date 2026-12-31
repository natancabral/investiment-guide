"""Agenda o ciclo a cada N minutos (configurável) e o resumo diário por cron.

Um vigia roda a cada minuto e reagenda o ciclo se o intervalo mudar na tela Config.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from analyzer.config import analysis_interval_minutes, app_config, collect_interval_minutes
from analyzer.jobs import collect_all, cycle, job_dca, job_digest, job_openfinance, job_orders_sync

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self) -> None:
        self.sched = BackgroundScheduler(timezone="America/Sao_Paulo",
                                         job_defaults={"coalesce": True, "max_instances": 1})
        self.interval = analysis_interval_minutes()
        self.collect_interval = collect_interval_minutes()

    def start(self, run_now: bool = True) -> None:
        # next_run_time=None pausaria o job no APScheduler; só passa o argumento quando for rodar já.
        now = datetime.now(self.sched.timezone)
        # a coleta sai na frente para o primeiro ciclo já ter notícias para ler
        first = {"next_run_time": now} if run_now else {}
        extra = {"next_run_time": now + timedelta(seconds=90)} if run_now else {}
        self.sched.add_job(collect_all, IntervalTrigger(minutes=self.collect_interval), id="collect", **first)
        self.sched.add_job(cycle, IntervalTrigger(minutes=self.interval), id="cycle", **extra)
        self.sched.add_job(job_digest, CronTrigger.from_crontab(app_config()["schedule"]["digest_cron"],
                                                                timezone="America/Sao_Paulo"), id="digest")
        # compras recorrentes: separado do ciclo para não esperar notícias e IA
        self.sched.add_job(job_dca, IntervalTrigger(minutes=5), id="dca",
                           next_run_time=now + timedelta(seconds=30))
        # Open Finance: uma foto da carteira por dia; ordens enviadas: só consulta o estado na corretora
        self.sched.add_job(job_openfinance, CronTrigger(hour=6, minute=30, timezone="America/Sao_Paulo"), id="openfinance")
        self.sched.add_job(job_orders_sync, IntervalTrigger(minutes=10), id="orders_sync")
        self.sched.add_job(self._watch_interval, IntervalTrigger(minutes=1), id="watch")
        self.sched.start()
        log.info("agendador iniciado: ciclo a cada %s min", self.interval)

    def _watch_interval(self) -> None:
        current = analysis_interval_minutes()
        if current != self.interval and current >= 1:
            log.info("intervalo mudou de %s para %s min", self.interval, current)
            self.interval = current
            self.sched.reschedule_job("cycle", trigger=IntervalTrigger(minutes=current))
        collect = collect_interval_minutes()
        if collect != self.collect_interval and collect >= 1:
            self.collect_interval = collect
            self.sched.reschedule_job("collect", trigger=IntervalTrigger(minutes=collect))

    def status(self) -> dict:
        jobs = {j.id: j.next_run_time.isoformat() if j.next_run_time else None for j in self.sched.get_jobs()}
        return {"interval_minutes": self.interval, "next_runs": jobs}

    def trigger(self, job_id: str = "cycle") -> None:
        self.sched.modify_job(job_id, next_run_time=datetime.now(self.sched.timezone))

    def shutdown(self) -> None:
        self.sched.shutdown(wait=False)
