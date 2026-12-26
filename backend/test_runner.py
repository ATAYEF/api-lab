"""Runs saved methods as tests: one call per method with the inputs saved for it. Every call is written to the history.

Only one test batch runs at a time. Manual tests run in a background thread so the page can poll the progress; the
scheduler calls run_jobs directly from its own thread.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from backend import excel_rules, rest_rules
from backend.batch_service import run_batch
from backend.history_store import HistoryStore
from backend.models import BatchOptions, RowResult
from backend.profile_rules import ServiceProfile
from backend.soap_client import SoapClient

logger = logging.getLogger(__name__)


class BusyError(RuntimeError):
    pass


@dataclass(frozen=True)
class TestJob:
    endpoint: str
    operation: str
    title: str
    service: str
    profile: ServiceProfile
    inputs: dict[str, str]
    username: str
    password: str = field(repr=False)
    run_settings: dict[str, str]
    extra_headers: dict[str, str] = field(repr=False)
    timeout: float


@dataclass(frozen=True)
class RestTestJob:
    """The REST mirror of TestJob: the saved definition is sent through the injected caller.

    Both job kinds share the fields the runner and the scheduler read (endpoint, operation, title, service),
    so the orchestration above stays unaware of which world a method belongs to.
    """

    endpoint: str
    operation: str
    title: str
    service: str
    definition: dict = field(repr=False)  # the saved REST method; secrets never reach a log through repr
    timeout: float = 60.0


AnyJob = TestJob | RestTestJob  # the runner and the scheduler accept either kind


class TestRunner:
    def __init__(
        self,
        history: HistoryStore,
        client_factory: Callable[[str, float], Any] = SoapClient,
        rest_caller: Callable[[RestTestJob], RowResult] | None = None,
    ) -> None:
        self._history = history
        self._client_factory = client_factory
        self._rest_caller = rest_caller  # the web layer injects the REST send pipeline here
        self._batch = threading.Lock()  # held for the whole batch: only one batch at a time
        self._state_lock = threading.Lock()  # protects the status dict only
        self._cancel = threading.Event()
        self._status: dict[str, Any] = {
            "running": False, "total": 0, "done": 0, "current": "", "started_at": "", "finished_at": "",
            "ok": 0, "failed": 0,
        }

    def busy(self) -> bool:
        return self._batch.locked()

    def status(self) -> dict[str, Any]:
        with self._state_lock:
            return dict(self._status)

    def cancel(self) -> None:
        self._cancel.set()

    def run_jobs(
        self,
        jobs: Sequence[AnyJob],
        source: str,
        on_result: Callable[[AnyJob, RowResult], None] | None = None,
    ) -> list[tuple[AnyJob, RowResult]]:
        if not self._batch.acquire(blocking=False):
            raise BusyError("a test batch is already running")
        try:
            return self._execute(jobs, source, on_result)
        finally:
            self._batch.release()

    def start_background(self, jobs: Sequence[AnyJob], source: str) -> bool:
        """False when another batch is running. The lock is taken here, so two requests cannot both start."""
        if not self._batch.acquire(blocking=False):
            return False

        def work() -> None:
            try:
                self._execute(jobs, source, None)
            except Exception:
                logger.exception("test batch failed")
            finally:
                self._batch.release()

        threading.Thread(target=work, name="service-tests", daemon=True).start()
        return True

    # ----- internals -----

    def _execute(
        self,
        jobs: Sequence[AnyJob],
        source: str,
        on_result: Callable[[AnyJob, RowResult], None] | None,
    ) -> list[tuple[AnyJob, RowResult]]:
        self._cancel.clear()
        self._set_status(running=True, total=len(jobs), done=0, ok=0, failed=0, current="",
                         started_at=_now(), finished_at="")
        outcomes: list[tuple[TestJob, RowResult]] = []
        for job in jobs:
            if self._cancel.is_set():
                break
            self._set_status(current=job.title or job.operation)
            result = self._call(job)
            self._history.add(_history_record(job, result, source))
            outcomes.append((job, result))
            if on_result is not None:
                on_result(job, result)
            with self._state_lock:
                self._status["done"] += 1
                self._status["ok" if result.http_status == 200 else "failed"] += 1
        self._set_status(running=False, current="", finished_at=_now())
        return outcomes

    def _call(self, job: AnyJob) -> RowResult:
        if isinstance(job, RestTestJob):
            if self._rest_caller is None:
                return RowResult(line=1, values={}, sent=False, success=False, http_status=None, result_code="",
                                 result_message="", result_detail="", problem="invalid_settings",
                                 problem_column=None)
            return self._rest_caller(job)
        row = excel_rules.row_from_values(1, job.inputs, job.profile.columns)
        options = BatchOptions(
            username=job.username,
            password=job.password,
            run_settings=job.run_settings,
            extra_headers=job.extra_headers,
        )
        captured: list[RowResult] = []
        try:
            client = self._client_factory(job.endpoint, job.timeout)
        except ValueError as error:
            return RowResult(line=1, values={}, sent=False, success=False, http_status=None, result_code="",
                             result_message=str(error), result_detail="", problem="invalid_settings",
                             problem_column=None)
        run_batch(
            [row],
            job.profile,
            options,
            client,
            cancel_event=self._cancel,
            on_result=captured.append,
            delay_seconds=0,
        )
        return captured[0]

    def _set_status(self, **values: Any) -> None:
        with self._state_lock:
            self._status.update(values)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _history_record(job: AnyJob, result: RowResult, source: str) -> dict[str, Any]:
    if isinstance(job, RestTestJob):
        # the definition without its secrets; the dashboard filters REST rows by kind
        inputs = rest_rules.strip_secrets(job.definition)
        kind = "rest"
    else:
        inputs = dict(job.inputs)
        kind = ""
    return {
        "at": _now(),
        "endpoint": job.endpoint,
        "operation": job.operation,
        "title": job.title,
        "service": job.service,
        "source": source,
        "inputs": inputs,
        "sent": result.sent,
        "success": result.success,
        "http_status": result.http_status,
        "result_code": result.result_code,
        "result_message": result.result_message,
        "result_detail": result.result_detail,
        "problem": result.problem,
        "duration_ms": result.duration_ms,
        "response": result.payload,
        "kind": kind,
    }
