"""Background thread of the program: runs the due scheduled tests, sends failure and recovery alerts, and sends the
daily summary to Bale. It only works while the program is open. A tick is harmless when there is nothing to do.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from backend import bale_client, dashboard_rules, report_rules
from backend.bale_store import BaleStore
from backend.history_store import HistoryStore
from backend.schedule_store import ScheduleStore
from backend.test_runner import TestJob, TestRunner, BusyError

logger = logging.getLogger(__name__)

POLL_SECONDS = 15


class Scheduler:
    def __init__(
        self,
        schedules: ScheduleStore,
        runner: TestRunner,
        bale: BaleStore,
        history: HistoryStore,
        build_job: Callable[[str, str], TestJob | None],
        is_read_only: Callable[[str, str], bool],
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        send: Callable[[str, str, str], None] = bale_client.send_text,
        poll_seconds: float = POLL_SECONDS,
    ) -> None:
        self._schedules = schedules
        self._runner = runner
        self._bale = bale
        self._history = history
        self._build_job = build_job
        self._is_read_only = is_read_only
        self._now = now
        self._send = send
        self._poll = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                logger.exception("scheduler tick failed")
            self._stop.wait(self._poll)

    def tick(self) -> None:
        now = self._now()
        for schedule in self._schedules.load():
            if not schedule.get("enabled") or _parse(schedule.get("next_run_at", "")) > now:
                continue
            if self._runner.busy():
                break  # a manual batch is running; the due schedule is tried again on the next tick
            self._run_schedule(schedule, now)
        self._daily_summary(now)

    # ----- scheduled runs and alerts -----

    def _run_schedule(self, schedule: dict[str, Any], now: datetime) -> None:
        jobs: list[TestJob] = []
        previous: dict[tuple[str, str], str | None] = {}
        for item in schedule.get("methods", []):
            endpoint, operation = item.get("endpoint", ""), item.get("operation", "")
            if not self._is_read_only(endpoint, operation):
                logger.warning("scheduled method is not read-only; skipped")
                continue
            job = self._build_job(endpoint, operation)
            if job is None:
                logger.warning("scheduled method has no saved inputs; skipped")
                continue
            previous[(endpoint, operation)] = self._history.last_status(endpoint, operation)
            jobs.append(job)
        if jobs:
            try:
                outcomes = self._runner.run_jobs(jobs, "schedule")
            except BusyError:
                return
            for job, result in outcomes:
                self._alert_on_change(job, result.http_status == 200, result.http_status, result, previous)
        next_at = now + timedelta(minutes=int(schedule.get("interval_minutes", 60)))
        self._schedules.mark_ran(schedule["id"], now.isoformat(timespec="seconds"), next_at.isoformat(timespec="seconds"))

    def _alert_on_change(self, job: TestJob, success: bool, status: int | None, result: Any, previous: dict) -> None:
        before = previous.get((job.endpoint, job.operation))
        at = self._now().astimezone().strftime("%Y-%m-%d %H:%M")
        if not success and before != "fail":
            text = report_rules.failure_alert(
                job.title, job.service, at,
                report_rules.describe_result(False, result.problem, result.result_message, status),
            )
            self._broadcast(text)
        elif success and before == "fail":
            self._broadcast(report_rules.recovery_alert(job.title, job.service, at))

    # ----- Bale -----

    def _broadcast(self, text: str) -> int:
        config = self._bale.load()
        token = config.get("token", "")
        recipients = config.get("recipients", [])
        if not token or not recipients:
            logger.info("bale is not configured; message not sent")
            return 0
        sent = 0
        for chat_id in recipients:
            try:
                self._send(token, chat_id, text)
                sent += 1
            except bale_client.BaleError as error:
                logger.warning("bale message not sent: %s", error)
        return sent

    def _daily_summary(self, now: datetime) -> None:
        config = self._bale.load()
        if not config.get("token") or not config.get("recipients"):
            return
        local = now.astimezone()
        if local.strftime("%H:%M") < config.get("daily_time", "08:00"):
            return
        day = local.date().isoformat()
        if config.get("last_summary_day") == day:
            return
        start = (now - timedelta(hours=24)).isoformat(timespec="seconds")
        rows = self._history.in_range(start, now.isoformat(timespec="seconds"))
        text = report_rules.daily_summary(local, dashboard_rules.summarize(rows))
        self._broadcast(text)
        self._bale.mark_summary_sent(day)


def _parse(value: str) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
