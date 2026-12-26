"""Thread-safe state of the single REST batch job controlled from the browser.

The mirror of job_state.py for the REST world: instead of a SOAP ServiceProfile it holds the saved REST
method context (endpoint, operation, title, definition) and the columns the Excel file must have.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.job_state import BatchJob
from backend.models import InputRow, RowResult

@dataclass(frozen=True)
class RestJobSnapshot:
    status: str
    error: str
    total: int
    results: tuple[RowResult, ...]
    stopping: bool
    endpoint: str
    operation: str
    title: str
    columns: tuple[dict[str, Any], ...]


class RestJobState(BatchJob):
    worker_name = "rest-batch-worker"

    def __init__(self) -> None:
        super().__init__()
        self._context: dict[str, Any] = {}  # endpoint, operation, title, definition, columns

    def load(self, rows: list[InputRow], context: dict[str, Any]) -> None:
        with self._lock:
            self._take_rows(rows)
            self._context = dict(context)

    def loaded_context(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._context)

    def snapshot(self) -> RestJobSnapshot:
        with self._lock:
            return RestJobSnapshot(
                **self._progress(),
                endpoint=str(self._context.get("endpoint", "")),
                operation=str(self._context.get("operation", "")),
                title=str(self._context.get("title", "")),
                columns=tuple(self._context.get("columns") or ()),
            )
