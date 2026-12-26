"""Application orchestration: sends each valid row once, in order, and reports each outcome."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from backend import clock, soap_rules
from backend.models import BatchOptions, InputRow, RowResult, TransportError, not_sent_result, row_result
from backend.output_fields import flatten_outputs
from backend.profile_rules import ServiceProfile
from backend.xml_names import local_name

logger = logging.getLogger(__name__)


class Transport(Protocol):
    def post(self, envelope: str, headers: dict[str, str]) -> tuple[int, str]: ...


def run_batch(
    rows: Sequence[InputRow],
    profile: ServiceProfile,
    options: BatchOptions,
    transport: Transport,
    *,
    cancel_event: threading.Event,
    on_result: Callable[[RowResult], None],
    delay_seconds: float,
) -> list[RowResult]:
    """Send rows sequentially. Rows that are not sent still get a result, so the output covers every line."""
    headers = {
        **soap_rules.request_headers(profile),
        **options.extra_headers,
        **soap_rules.auth_headers(profile.auth, options.username, options.password),
    }
    results: list[RowResult] = []
    last_index = len(rows) - 1
    try:
        for index, row in enumerate(rows):
            if cancel_event.is_set():
                result = not_sent_result(row, "cancelled")
            elif row.problem is not None:
                result = not_sent_result(row, row.problem)
            else:
                result = _send(row, profile, options, headers, transport)
                if delay_seconds > 0 and index < last_index:
                    cancel_event.wait(delay_seconds)  # wakes early when the user stops the run
            results.append(result)
            on_result(result)
            logger.info(
                "line=%s sent=%s success=%s result_code=%s problem=%s",
                result.line, result.sent, result.success, result.result_code, result.problem,
            )
    finally:
        close = getattr(transport, "close", None)  # the reused connection of the batch is released at the end
        if callable(close):
            close()
    return results


def _send(
    row: InputRow,
    profile: ServiceProfile,
    options: BatchOptions,
    headers: dict[str, str],
    transport: Transport,
) -> RowResult:
    body_values = _body_values(profile, row, options)
    envelope = soap_rules.build_envelope(profile, body_values, options.username, options.password)
    inputs = flatten_inputs(body_values)
    request_text = soap_rules.describe_request(str(getattr(transport, "url", "")), headers, envelope)
    sent_at = clock.local_now()
    started = time.perf_counter()
    try:
        status, body = transport.post(envelope, headers)
    except TransportError as error:
        # The request may have reached the server before the failure, so the outcome is unknown.
        elapsed = int((time.perf_counter() - started) * 1000)
        return row_result(row, sent=True, problem="transport_error", result_message=str(error), duration_ms=elapsed,
                       request=request_text, sent_at=sent_at, method=profile.operation)
    elapsed = int((time.perf_counter() - started) * 1000)

    answer = soap_rules.parse_response(body, profile.result)
    if not answer.readable:
        return row_result(row, sent=True, http_status=status, problem="invalid_xml", duration_ms=elapsed,
                       request=request_text, sent_at=sent_at, method=profile.operation)
    return row_result(
        row,
        sent=True,
        success=soap_rules.is_success(answer, profile.result, status),
        http_status=status,
        result_code=answer.code,
        result_message=answer.fault or answer.message,
        result_detail=answer.detail,
        payload=answer.payload,
        duration_ms=elapsed,
        request=request_text,
        sent_at=sent_at,
        inputs=inputs,
        method=profile.operation,
        outputs=flatten_outputs(answer.payload),
    )


def flatten_inputs(values: list[tuple[str, Any]], prefix: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    """The values that were really sent, one (path, value) pair per element; a password is never shown."""
    pairs: list[tuple[str, str]] = []
    for qualified_name, value in values:
        name = local_name(qualified_name)
        path = prefix + (name,)
        if isinstance(value, list):
            pairs.extend(flatten_inputs(value, path))
        else:
            shown = "•••" if "password" in name.lower() and value else ("null" if value is None else str(value))
            pairs.append(("/".join(path), shown))
    return tuple(pairs)


_SEPARATORS = re.compile(r"[,;\u060c\n]+")  # comma, semicolon, Persian comma, new line


def _body_values(profile: ServiceProfile, row: InputRow, options: BatchOptions) -> list[tuple[str, Any]]:
    """The body as (element, value) pairs. An element inside a complex element is nested in a list under it:
    (element, [children...]). A column marked multi gives one element per value."""
    values: list[tuple[str, Any]] = []
    groups: dict[tuple[str, ...], list[tuple[str, Any]]] = {}

    def children_of(path: tuple[str, ...], marks: tuple[str | None, ...] = ()) -> list[tuple[str, Any]]:
        if not path:
            return values
        if path not in groups:
            group: list[tuple[str, Any]] = []
            parent_marks = marks[:-1]
            children_of(path[:-1], parent_marks).append((soap_rules.qualified(path[-1], marks[-1] if marks else None), group))
            groups[path] = group
        return groups[path]

    for field in profile.body:
        path = tuple(field.path.split("/")) if field.path else ()
        marks = field.path_ns if len(field.path_ns) == len(path) else (None,) * len(path)
        name = soap_rules.qualified(field.element, field.ns)
        if field.source == "column":
            raw = row.values.get(field.ref)
            value: str | None = "" if raw is None else str(raw)
            if value == "":
                # a field that was not filled in, required or optional, is not sent at all
                continue
            if field.multi:
                for item in (part.strip() for part in _SEPARATORS.split(value)):
                    if item:
                        children_of(path, marks).append((name, item))
                continue
        elif field.source == "run_setting":
            value = options.run_settings.get(field.ref, "")
        elif field.source == "username":
            value = options.username
        elif field.source == "password":
            value = options.password
        elif field.source == "constant":
            value = field.value
            if field.multi:  # a list with a fixed value: "a, b" is two elements, as in a column
                for item in (part.strip() for part in _SEPARATORS.split(value)):
                    if item:
                        children_of(path, marks).append((name, item))
                continue
        else:  # "empty": an empty element; "null": a nil element (xsi:nil), as the profile asks for
            value = None if field.source == "null" else ""
        children_of(path, marks).append((name, value))
    return values

