"""The REST transport: sends one prepared request and reports what came back. No rules live here.

A call is 'sent' when the server answered (any status). What success means is decided by rest_rules,
not here. The request (URL, headers, body) is built by rest_rules.build_request so this module stays
a thin adapter over urllib.
"""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from backend import network_messages

MAX_RESPONSE_BYTES = 2_000_000


@dataclass(frozen=True)
class RestResult:
    sent: bool
    status: int | None
    body: str
    duration_ms: int
    problem: str | None
    headers: dict[str, str] = field(default_factory=dict)
    content_type: str = ""
    size_bytes: int = 0
    detail: str = ""  # the reason of a connection problem, for the person who runs the call (no secrets)


def send(url: str, verb: str, headers: dict[str, str], data: str | None, timeout: float) -> RestResult:
    """One HTTP request. Never raises: a network problem becomes a RestResult with a problem code."""
    encoded = data.encode("utf-8") if data is not None and data != "" else None
    started = time.perf_counter()
    try:
        request = urllib.request.Request(url, data=encoded, method=verb.upper(), headers=dict(headers))
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES)
            return _result(True, response.status, raw, response.headers.items(), started, None)
    except urllib.error.HTTPError as error:  # the server answered with an error status: still a sent call
        try:
            raw = error.read(MAX_RESPONSE_BYTES)
        except (OSError, ValueError, http.client.HTTPException):
            raw = b""
        return _result(True, error.code, raw, error.headers.items() if error.headers else [], started, None)
    except ValueError:
        return _result(False, None, b"", [], started, "invalid_url")
    except urllib.error.URLError as error:
        return _result(False, None, b"", [], started, "connection", _reason(error.reason))
    except http.client.HTTPException as error:  # a malformed or cut-off reply: not a status, so a connection problem
        return _result(False, None, b"", [], started, "connection", _reason(error))
    except (TimeoutError, OSError) as error:
        return _result(False, None, b"", [], started, "connection", _reason(error))


def _reason(error: object) -> str:
    return network_messages.explain(error)


def _result(
    sent: bool,
    status: int | None,
    raw: bytes,
    header_items,
    started: float,
    problem: str | None,
    detail: str = "",
) -> RestResult:
    return RestResult(
        sent=sent,
        status=status,
        body=raw.decode("utf-8-sig", errors="replace"),  # a byte-order mark at the start is not part of the JSON
        duration_ms=int((time.perf_counter() - started) * 1000),
        problem=problem,
        headers={str(name): str(value) for name, value in header_items},
        content_type=next((str(value) for name, value in header_items
                           if str(name).lower() == "content-type"), ""),
        size_bytes=len(raw),
        detail=detail,
    )
