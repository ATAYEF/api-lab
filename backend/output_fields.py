"""The output fields of a service response, one (name, value) pair per top-level field.

A scalar field keeps its own value (ErrorCode -> "0"). A field whose value is an object or a list is kept
whole as compact JSON, so a long list is one readable cell instead of one column per inner element.
A response that only wraps its content in single-key objects (SOAP envelopes, element wrappers) is read
through those wrappers first, so the real fields are the ones listed. A text that is not JSON is one raw
value named "body".
"""

from __future__ import annotations

import json
from typing import Any

_NO_NAME = "body"


def flatten_outputs(payload: str) -> tuple[tuple[str, str], ...]:
    payload = payload.lstrip("\ufeff")
    if not payload.strip():
        return ()
    try:
        parsed: Any = json.loads(payload)
    except ValueError:
        return ((_NO_NAME, payload),)
    while isinstance(parsed, dict) and len(parsed) == 1 and isinstance(next(iter(parsed.values())), dict):
        parsed = next(iter(parsed.values()))  # an element wrapper: the fields are one level down
    if not isinstance(parsed, dict):
        return ((_NO_NAME, _compact(parsed)),)
    return tuple((str(name), _text(value)) for name, value in parsed.items())


def _text(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return _compact(value)
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
