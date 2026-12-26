"""Application orchestration for a REST batch: sends each valid Excel row once, in order, and reports each outcome.

The mirror of batch_service.py for the REST world: the file's columns are read by the shared excel_rules,
each row becomes the JSON body of the saved method (rest_rules.build_row_request), and the send goes through
rest_client.send. Nothing here knows about SOAP.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence

from backend import clock, excel_rules, rest_client, rest_rules
from backend.models import InputRow, RowResult, not_sent_result, row_result
from backend.output_fields import flatten_outputs

logger = logging.getLogger(__name__)


def run_rest_batch(
    rows: Sequence[InputRow],
    endpoint: str,
    definition: dict,
    timeout: float,
    *,
    cancel_event: threading.Event,
    on_result: Callable[[RowResult], None],
    delay_seconds: float,
    method_name: str = "",
) -> list[RowResult]:
    """Send rows sequentially. Rows that are not sent still get a result, so the output covers every line."""
    results: list[RowResult] = []
    last_index = len(rows) - 1
    for index, row in enumerate(rows):
        if cancel_event.is_set():
            result = not_sent_result(row, "cancelled")
        elif row.problem is not None:
            result = not_sent_result(row, row.problem)
        else:
            result = _send(row, endpoint, definition, timeout, method_name)
            if delay_seconds > 0 and index < last_index:
                cancel_event.wait(delay_seconds)  # wakes early when the user stops the run
        results.append(result)
        on_result(result)
        logger.info(
            "line=%s sent=%s success=%s result_code=%s problem=%s",
            result.line, result.sent, result.success, result.result_code, result.problem,
        )
    return results


def _send(row: InputRow, endpoint: str, definition: dict, timeout: float, method_name: str = "") -> RowResult:
    try:
        request = rest_rules.build_row_request(endpoint, definition, row.values)
    except rest_rules.RestRuleError as error:
        return row_result(row, sent=False, problem=error.code)
    if not rest_rules.is_safe_definition_url(request.url):
        return row_result(row, sent=False, problem="invalid_url")
    request_text = rest_rules.describe_batch_request(request)
    inputs = rest_rules.batch_inputs(request)
    sent_at = clock.local_now()
    started = time.perf_counter()
    result = rest_client.send(request.url, request.verb, request.headers, request.data, timeout)
    elapsed = int((time.perf_counter() - started) * 1000)
    if not result.sent:
        return row_result(row, sent=True, problem=result.problem, duration_ms=elapsed,
                       request=request_text, sent_at=sent_at, method=method_name)
    outcome = rest_rules.evaluate_response(result.sent, result.status, result.body, definition.get("result"))
    return row_result(
        row,
        sent=True,
        success=outcome.success,
        http_status=result.status,
        result_code=outcome.result_code,
        result_message=outcome.result_message,
        payload=result.body,
        duration_ms=elapsed,
        request=request_text,
        sent_at=sent_at,
        inputs=inputs,
        method=method_name,
        outputs=flatten_outputs(result.body),
    )

