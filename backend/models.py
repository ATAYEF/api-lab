"""Typed contracts passed between rules, services, state, and presentation."""

from __future__ import annotations

from dataclasses import dataclass, field


class TransportError(Exception):
    """No usable HTTP response was received (timeout, refused connection, DNS failure)."""


@dataclass(frozen=True)
class InputRow:
    line: int
    values: dict[str, object]
    problem: str | None = None
    problem_column: str | None = None


@dataclass(frozen=True)
class BatchOptions:
    username: str
    password: str = field(repr=False)  # never shown in repr, logs, or files
    run_settings: dict[str, str] = field(default_factory=dict)
    extra_headers: dict[str, str] = field(default_factory=dict, repr=False)  # transport auth, e.g. HTTP Basic


@dataclass(frozen=True)
class ServiceAnswer:
    readable: bool
    code: str
    message: str
    detail: str
    fault: str
    payload: str = ""  # the whole response body as pretty JSON text


@dataclass(frozen=True)
class RowResult:
    line: int
    values: dict[str, str]
    sent: bool
    success: bool
    http_status: int | None
    result_code: str
    result_message: str
    result_detail: str
    problem: str | None
    problem_column: str | None
    payload: str = ""  # the whole response body as pretty JSON text, shown on demand
    duration_ms: int = 0  # time spent waiting for the service
    request: str = ""  # what was sent, secrets masked; empty when the row never left the program
    sent_at: str = ""  # local date and time the request was sent; empty when it was not sent
    inputs: tuple[tuple[str, str], ...] = ()  # the values that were really sent: (name, value), secrets masked
    method: str = ""  # the name of the method that was called
    outputs: tuple[tuple[str, str], ...] = ()  # the output fields of the response: (name, value)


def row_result(
    row: InputRow,
    *,
    sent: bool,
    success: bool = False,
    http_status: int | None = None,
    result_code: str = "",
    result_message: str = "",
    result_detail: str = "",
    problem: str | None = None,
    payload: str = "",
    duration_ms: int = 0,
    request: str = "",
    sent_at: str = "",
    inputs: tuple[tuple[str, str], ...] = (),
    method: str = "",
    outputs: tuple[tuple[str, str], ...] = (),
) -> RowResult:
    """The result of one row, for the SOAP and the REST batch alike. The column of a row's own problem goes with it."""
    return RowResult(
        line=row.line,
        values={name: "" if value is None else str(value) for name, value in row.values.items()},
        sent=sent,
        success=success,
        http_status=http_status,
        result_code=result_code,
        result_message=result_message,
        result_detail=result_detail,
        problem=problem,
        problem_column=row.problem_column if problem is not None and problem == row.problem else None,
        payload=payload,
        duration_ms=duration_ms,
        request=request,
        sent_at=sent_at,
        inputs=inputs,
        method=method,
        outputs=outputs,
    )


def not_sent_result(row: InputRow, problem: str) -> RowResult:
    """A row that was not sent: it had a problem of its own, or the run was stopped."""
    return row_result(row, sent=False, problem=problem)
