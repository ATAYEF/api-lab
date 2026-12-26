"""Thread-safe state of the single batch job controlled from the browser."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.models import InputRow, RowResult
from backend.profile_rules import ServiceProfile

logger = logging.getLogger(__name__)

IDLE = "idle"
LOADED = "loaded"
RUNNING = "running"
FINISHED = "finished"
FAILED = "failed"


class BusyError(RuntimeError):
    """A batch is running, so the requested change is refused."""


class NotLoadedError(RuntimeError):
    """There are no rows to send."""


@dataclass(frozen=True)
class JobSnapshot:
    status: str
    error: str
    total: int
    results: tuple[RowResult, ...]
    stopping: bool
    profile: ServiceProfile | None


class BatchJob:
    """What every batch job has in common: its rows and results, the stop request, and one worker thread that runs the
    work. The SOAP job (JobState) and the REST job (RestJobState) add what they send and what they show."""

    worker_name = "batch-worker"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._status = IDLE
        self._rows: list[InputRow] = []
        self._results: list[RowResult] = []
        self._error = ""
        self._worker: threading.Thread | None = None

    @property
    def cancel_event(self) -> threading.Event:
        return self._cancel

    def loaded_rows(self) -> list[InputRow]:
        with self._lock:
            return list(self._rows)

    def start(self, work: Callable[[list[InputRow]], Any]) -> None:
        with self._lock:
            if self._status == RUNNING:
                raise BusyError()
            if not self._rows:
                raise NotLoadedError()
            self._results = []
            self._error = ""
            self._cancel.clear()
            self._status = RUNNING
            self._worker = threading.Thread(
                target=self._run,
                args=(work, list(self._rows)),
                name=self.worker_name,
                daemon=True,
            )
            self._worker.start()

    def record(self, result: RowResult) -> None:
        with self._lock:
            self._results.append(result)

    def request_stop(self) -> None:
        self._cancel.set()

    def join(self, timeout: float) -> None:
        worker = self._worker
        if worker is not None:
            worker.join(timeout)

    # ----- for the two kinds of job; the caller holds the lock -----

    def _take_rows(self, rows: list[InputRow]) -> None:
        """A new set of rows replaces the old ones. A running job cannot be replaced."""
        if self._status == RUNNING:
            raise BusyError()
        self._rows = list(rows)
        self._results = []
        self._error = ""
        self._status = LOADED

    def _progress(self) -> dict[str, Any]:
        return {
            "status": self._status,
            "error": self._error,
            "total": len(self._rows),
            "results": tuple(self._results),
            "stopping": self._status == RUNNING and self._cancel.is_set(),
        }

    def _run(self, work: Callable[[list[InputRow]], Any], rows: list[InputRow]) -> None:
        try:
            work(rows)
        except Exception:
            logger.exception("%s failed", self.worker_name)
            self._finish(FAILED, "unexpected_error")
        else:
            self._finish(FINISHED, "")

    def _finish(self, status: str, error: str) -> None:
        with self._lock:
            self._status = status
            self._error = error


class JobState(BatchJob):
    def __init__(self) -> None:
        super().__init__()
        self._profile: ServiceProfile | None = None

    def load(self, rows: list[InputRow], profile: ServiceProfile) -> None:
        with self._lock:
            self._take_rows(rows)
            self._profile = profile

    def loaded_profile(self) -> ServiceProfile | None:
        with self._lock:
            return self._profile

    def snapshot(self) -> JobSnapshot:
        with self._lock:
            return JobSnapshot(**self._progress(), profile=self._profile)
