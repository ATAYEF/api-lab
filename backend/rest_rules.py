"""Pure REST rules: request validation, request building, response evaluation. No I/O.

The mirror of soap_rules.py: everything here works on plain data in and plain data out, so every
branch is unit-testable without a network, a file, or the web layer. The web layer and the client
adapter call these functions; they never rebuild this logic themselves.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from backend import secret_names

ALLOWED_VERBS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
BODY_MODES = ("none", "json", "form", "raw")
AUTH_TYPES = ("none", "basic", "bearer", "apikey")
FIELD_OPS = ("eq", "ne", "contains", "exists")

READ_ONLY_VERBS = frozenset({"GET", "HEAD"})  # safe to repeat from a scheduler
SECRET_MASK = "•••"  # what the editor shows for a stored secret; it is never a real value

MAX_URL_LENGTH = 2000
MAX_PARAM_COUNT = 50
MAX_BODY_CHARS = 100_000
MAX_RESULT_FIELDS = 20
MAX_AUTH_VALUE_CHARS = 8000  # a token or key value; long JWTs are common

_HEADER_TOKEN = re.compile(r"[A-Za-z0-9-]{1,64}")
# the transport headers the engine always controls; every other name, Authorization and Cookie included, may be typed
# by the user. When an auth type is chosen in the Auth tab, its header is applied after the typed ones and wins.
_TRANSPORT_HEADERS = frozenset({"host", "content-length", "transfer-encoding", "connection"})
_RESERVED_REQUEST_HEADERS = _TRANSPORT_HEADERS
_DEFAULT_STATUS_MIN = 200
_DEFAULT_STATUS_MAX = 299

_MISSING = object()  # a sentinel: the path resolved to nothing


class RestRuleError(ValueError):
    """A definition a user typed is not usable. The code maps to a Persian message in messages.py."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class RestRequest:
    """Everything the transport needs; nothing more. Built only by build_request."""

    url: str
    verb: str
    headers: dict[str, str]
    data: str | None


@dataclass(frozen=True)
class FieldMatch:
    path: str
    op: str
    expected: str
    actual: str
    passed: bool


@dataclass(frozen=True)
class RestOutcome:
    """What the success rules said about one response. Shown as-is by the editor's live preview."""

    success: bool
    status_ok: bool
    result_code: str
    result_message: str
    matches: tuple[FieldMatch, ...] = field(default_factory=tuple)


# ----- definitions: validate and normalize what the user typed -----

def normalize_definition(definition: object) -> dict[str, Any]:
    """The strict path: raises RestRuleError for anything unusable. Used when saving a definition."""
    if not isinstance(definition, dict):
        raise RestRuleError("rest_definition_invalid", "not a map")
    verb = str(definition.get("verb") or "GET").strip().upper()
    if verb not in ALLOWED_VERBS:
        raise RestRuleError("rest_verb_invalid", verb)
    path = _clean_path(str(definition.get("path") or ""))
    base_url = _clean_path(str(definition.get("base_url") or ""))
    clean = {
        "verb": verb,
        "path": path,
        "base_url": base_url,
        "query_params": _normalize_pairs(definition.get("query_params"), "rest_param_invalid"),
        "headers": _normalize_pairs(definition.get("headers"), "rest_header_invalid", reserved=True),
        "body": _normalize_body(definition.get("body")),
        "auth": _normalize_auth(definition.get("auth")),
        "result": _normalize_result(definition.get("result")),
    }
    return clean


def _clean_path(path: str) -> str:
    if any(ord(char) < 32 for char in path):
        raise RestRuleError("rest_url_invalid", "control characters")
    if len(path) > MAX_URL_LENGTH:
        raise RestRuleError("rest_url_invalid", "too long")
    return path.strip()


def _normalize_pairs(raw: object, code: str, reserved: bool = False) -> list[dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_PARAM_COUNT:
        raise RestRuleError(code, "not a list")
    pairs: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise RestRuleError(code, "not a map")
        name = str(item.get("name") or "").strip()
        value = str(item.get("value") or "")
        if not name:
            continue  # an empty row in the editor table is dropped, not an error
        if not _HEADER_TOKEN.fullmatch(name):
            raise RestRuleError(code, name)
        if reserved and name.lower() in _RESERVED_REQUEST_HEADERS:
            raise RestRuleError("rest_header_reserved", name)
        if any(ord(char) < 32 for char in value):
            raise RestRuleError(code, "control characters")
        pairs.append({"name": name, "value": value})
    return pairs


def _normalize_body(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"mode": "none", "text": "", "params": []}
    mode = str(raw.get("mode") or "none")
    if mode not in BODY_MODES:
        raise RestRuleError("rest_body_invalid", mode)
    body: dict[str, Any] = {"mode": mode, "text": "", "params": []}
    if mode in ("json", "raw"):
        text = str(raw.get("text") or "")
        if len(text) > MAX_BODY_CHARS:
            raise RestRuleError("rest_body_invalid", "too long")
        if mode == "json" and text.strip():
            try:
                json.loads(text)
            except ValueError as error:
                raise RestRuleError("rest_body_invalid", str(error)) from error
        body["text"] = text
    if mode == "form":
        body["params"] = _normalize_pairs(raw.get("params"), "rest_body_invalid")
    return body


def _normalize_auth(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {"type": "none"}
    auth_type = str(raw.get("type") or "none")
    if auth_type not in AUTH_TYPES:
        raise RestRuleError("rest_auth_invalid", auth_type)
    auth: dict[str, str] = {"type": auth_type}
    if auth_type == "basic":
        username = str(raw.get("username") or "")
        password = str(raw.get("password") or "")
        if len(username) > 200 or len(password) > 500:
            raise RestRuleError("rest_auth_invalid", "too long")
        auth.update({"username": username, "password": password})
    elif auth_type == "bearer":
        token = str(raw.get("token") or "")
        if len(token) > MAX_AUTH_VALUE_CHARS:
            raise RestRuleError("rest_auth_invalid", "too long")
        auth["token"] = token
    elif auth_type == "apikey":
        header_name = str(raw.get("header_name") or "").strip()
        header_value = str(raw.get("header_value") or "")
        if not _HEADER_TOKEN.fullmatch(header_name) or header_name.lower() in _TRANSPORT_HEADERS:
            raise RestRuleError("rest_header_reserved", header_name or "empty")
        if len(header_value) > MAX_AUTH_VALUE_CHARS or any(ord(char) < 32 for char in header_value):
            raise RestRuleError("rest_auth_invalid", "header value")
        auth.update({"header_name": header_name, "header_value": header_value})
    return auth


def _normalize_result(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"status_min": _DEFAULT_STATUS_MIN, "status_max": _DEFAULT_STATUS_MAX, "fields": []}
    try:
        status_min = int(raw.get("status_min", _DEFAULT_STATUS_MIN))
        status_max = int(raw.get("status_max", _DEFAULT_STATUS_MAX))
    except (TypeError, ValueError) as error:
        raise RestRuleError("rest_result_invalid", "status range") from error
    if not (100 <= status_min <= 599 and 100 <= status_max <= 599 and status_min <= status_max):
        raise RestRuleError("rest_result_invalid", "status range")
    fields_raw = raw.get("fields")
    if not isinstance(fields_raw, list) or len(fields_raw) > MAX_RESULT_FIELDS:
        raise RestRuleError("rest_result_invalid", "fields")
    fields: list[dict[str, str]] = []
    for item in fields_raw:
        if not isinstance(item, dict):
            raise RestRuleError("rest_result_invalid", "field")
        path = str(item.get("path") or "").strip()
        op = str(item.get("op") or "eq")
        value = str(item.get("value") or "")
        if not path or len(path) > 200:
            raise RestRuleError("rest_result_invalid", "path")
        if op not in FIELD_OPS:
            raise RestRuleError("rest_result_invalid", op)
        fields.append({"path": path, "op": op, "value": value})
    return {"status_min": status_min, "status_max": status_max, "fields": fields}


# ----- legacy records: migrate on read, never raise -----

_LEGACY_SECRET_FIELDS = ("rest_username", "rest_password")

def migrate_legacy(method: dict[str, Any]) -> dict[str, Any]:
    """A REST method saved by version 1.2 (flat fields from a SoapUI import) becomes the structured form.

    Lenient by design: stored data must never crash the app, so anything unreadable falls back to a
    safe default instead of raising. A method that is already structured is passed through unchanged.
    """
    if not isinstance(method, dict) or method.get("kind") != "rest":
        return method
    if isinstance(method.get("auth"), dict) and isinstance(method.get("body"), dict):
        method.setdefault("result", {"status_min": _DEFAULT_STATUS_MIN, "status_max": _DEFAULT_STATUS_MAX, "fields": []})
        method.setdefault("query_params", [])
        method.setdefault("headers", [])
        method.setdefault("base_url", "")
        return _mark_read_only(method)
    verb = str(method.get("verb") or "GET").strip().upper()
    if verb not in ALLOWED_VERBS:
        verb = "GET"
    media_type = str(method.get("media_type") or "application/json")
    body_text = str(method.get("body") or "")
    mode = "raw" if body_text else "none"
    if "json" in media_type and body_text:
        mode = "json"
    username = str(method.get("rest_username") or "")
    password = str(method.get("rest_password") or "")
    auth = {"type": "basic", "username": username, "password": password} if (username or password) else {"type": "none"}
    migrated = {
        "operation": method.get("operation", ""),
        "title": method.get("title") or method.get("operation", ""),
        "kind": "rest",
        "verb": verb,
        "path": str(method.get("path") or ""),
        "base_url": "",
        "query_params": [],
        "headers": [],
        "body": {"mode": mode, "text": body_text, "params": []},
        "auth": auth,
        "result": {"status_min": _DEFAULT_STATUS_MIN, "status_max": _DEFAULT_STATUS_MAX, "fields": []},
    }
    for key, value in method.items():  # bookkeeping the store keeps (manual inputs, read-only flag, ...)
        if key not in migrated and key not in ("verb", "path", "body", "media_type", *_LEGACY_SECRET_FIELDS):
            migrated[key] = value
    return _mark_read_only(migrated)


def _mark_read_only(method: dict[str, Any]) -> dict[str, Any]:
    """A GET or HEAD method is safe to schedule; anything else must never be repeated automatically."""
    verb = str(method.get("verb") or "GET").upper()
    if "read_only" not in method:
        method["read_only"] = verb in READ_ONLY_VERBS
    return method


# ----- building the request -----

def build_request(endpoint: str, definition: dict[str, Any]) -> RestRequest:
    """Merge endpoint, path, query params, headers, auth and body into one request. No I/O.

    The definition may be a full URL in 'path' (what the editor sends) or a path relative to the
    service endpoint (what a saved method keeps). Reserved headers are dropped, not trusted.
    """
    verb = str(definition.get("verb") or "GET").upper()
    path = str(definition.get("path") or "")
    base = str(definition.get("base_url") or "") or endpoint or ""
    url = _join_url(base, path)

    query = [(str(pair.get("name", "")), str(pair.get("value", "")))
             for pair in (definition.get("query_params") or []) if str(pair.get("name") or "").strip()]
    if query:
        url = url + ("&" if "?" in url else "?") + urlencode(query)

    headers = {"Accept": "application/json, text/plain, */*"}
    for pair in definition.get("headers") or []:
        name = str(pair.get("name") or "")
        if name and name.lower() not in _RESERVED_REQUEST_HEADERS:
            headers[name] = str(pair.get("value") or "")
    headers.update(_auth_headers(definition.get("auth")))

    body_def = definition.get("body") if isinstance(definition.get("body"), dict) else {}
    data = _body_text(verb, body_def, headers)

    return RestRequest(url=url, verb=verb, headers=headers, data=data)


def _join_url(base: str, path: str) -> str:
    if path.startswith(("http://", "https://")):
        return path
    if not path:
        return base
    return base.rstrip("/") + "/" + path.lstrip("/")


def _auth_headers(auth: object) -> dict[str, str]:
    if not isinstance(auth, dict):
        return {}
    auth_type = auth.get("type")
    if auth_type == "basic":
        username = str(auth.get("username") or "")
        password = str(auth.get("password") or "")
        if username or password:
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            return {"Authorization": f"Basic {token}"}
    elif auth_type == "bearer":
        token = str(auth.get("token") or "")
        if token:
            return {"Authorization": f"Bearer {token}"}
    elif auth_type == "apikey":
        name = str(auth.get("header_name") or "")
        value = str(auth.get("header_value") or "")
        if name and name.lower() not in _TRANSPORT_HEADERS and value:
            return {name: value}
    return {}


def _body_text(verb: str, body: dict[str, Any], headers: dict[str, str]) -> str | None:
    if verb in ("GET", "HEAD"):
        return None
    mode = body.get("mode")
    if mode == "json":
        headers.setdefault("Content-Type", "application/json; charset=utf-8")
        return str(body.get("text") or "")
    if mode == "form":
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        pairs = [(str(p.get("name", "")), str(p.get("value", "")))
                 for p in (body.get("params") or []) if str(p.get("name") or "").strip()]
        return urlencode(pairs)
    if mode == "raw":
        return str(body.get("text") or "")
    return None


# ----- response evaluation -----

def resolve_path(document: object, path: str) -> object:
    """A dotted path into parsed JSON: data.errorCode, items.0.id. Returns _MISSING when it resolves to nothing."""
    current = document
    for segment in path.split("."):
        segment = segment.strip()
        if not segment:
            return _MISSING
        if isinstance(current, dict):
            if segment not in current:
                return _MISSING
            current = current[segment]
        elif isinstance(current, list) and segment.isdigit():
            index = int(segment)
            if index >= len(current):
                return _MISSING
            current = current[index]
        else:
            return _MISSING
    return current


def parse_json(text: str) -> object | None:
    """The parsed body, or None when it is not JSON. Never raises."""
    if not text or not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def evaluate_response(sent: bool, status: int | None, body: str, rules: object) -> RestOutcome:
    """Apply the success rules to one response: the status range first, then every field rule.

    Without any field rule this is the version 1.2 behaviour: 2xx means success.
    """
    result = rules if isinstance(rules, dict) else {}
    try:
        status_min = int(result.get("status_min", _DEFAULT_STATUS_MIN))
        status_max = int(result.get("status_max", _DEFAULT_STATUS_MAX))
    except (TypeError, ValueError):
        status_min, status_max = _DEFAULT_STATUS_MIN, _DEFAULT_STATUS_MAX

    status_ok = sent and status is not None and status_min <= status <= status_max
    fields = [item for item in (result.get("fields") or []) if isinstance(item, dict)]

    if not fields:
        return RestOutcome(
            success=bool(status_ok),
            status_ok=bool(status_ok),
            result_code=str(status) if status is not None else "",
            result_message=f"HTTP {status}" if status is not None else "",
        )

    document = parse_json(body)
    matches: list[FieldMatch] = []
    first_value = ""
    for item in fields:
        path = str(item.get("path") or "")
        op = str(item.get("op") or "eq")
        expected = str(item.get("value") or "")
        actual_raw = resolve_path(document, path) if document is not None else _MISSING
        actual = "" if actual_raw is _MISSING else _to_text(actual_raw)
        if not first_value and actual_raw is not _MISSING:
            first_value = actual
        matches.append(FieldMatch(path=path, op=op, expected=expected, actual=actual,
                                  passed=_op_passed(op, expected, actual_raw, actual)))

    success = bool(status_ok) and all(match.passed for match in matches)
    failed = next((match for match in matches if not match.passed), None)
    message = f"HTTP {status}" if status is not None else ""
    if failed is not None:
        message = _op_describe(failed)
    return RestOutcome(success=success, status_ok=bool(status_ok), result_code=first_value,
                       result_message=message, matches=tuple(matches))


def _op_passed(op: str, expected: str, actual_raw: object, actual: str) -> bool:
    if op == "exists":
        return actual_raw is not _MISSING
    if op == "eq":
        return actual_raw is not _MISSING and actual == expected
    if op == "ne":
        return actual_raw is not _MISSING and actual != expected
    if op == "contains":
        return actual_raw is not _MISSING and expected in actual
    return False


def _op_describe(match: FieldMatch) -> str:
    labels = {"eq": "برابر است با", "ne": "برابر نیست با", "contains": "شامل است", "exists": "موجود است"}
    if match.op == "exists":
        return f"{match.path} پیدا نشد"
    return f"{match.path} = «{match.actual}» اما انتظار {labels.get(match.op, match.op)} «{match.expected}» بود"


def _to_text(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if value is None:
        return ""
    return str(value)


def is_safe_definition_url(url: str) -> bool:
    """Only http(s) URLs are ever called; anything else is refused before the transport sees it."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def strip_secrets(definition: dict[str, Any]) -> dict[str, Any]:
    """The definition with every stored secret replaced by SECRET_MASK. The caller gets a copy."""
    clean = json.loads(json.dumps(definition, ensure_ascii=False))
    auth = clean.get("auth")
    if isinstance(auth, dict):
        for key in secret_names.AUTH_SECRET_FIELDS:
            if auth.get(key):
                auth[key] = SECRET_MASK
    return clean


def keep_stored_secrets(definition: dict[str, Any], stored: object) -> dict[str, Any]:
    """Put the stored secret back where the editor sent a blank field or the mask (the field was not retyped).

    Only when the auth type is the same as the stored one: switching from Basic to a token never reuses a password.
    The definition is changed in place and returned.
    """
    auth = definition.get("auth")
    stored_auth = stored.get("auth") if isinstance(stored, dict) else None
    if not isinstance(auth, dict) or not isinstance(stored_auth, dict):
        return definition
    if auth.get("type") != stored_auth.get("type"):
        return definition
    for key in secret_names.AUTH_SECRET_FIELDS:
        if auth.get(key, "") in ("", SECRET_MASK) and stored_auth.get(key):
            auth[key] = stored_auth[key]
    return definition


# ----- Excel batch: every column of the file becomes a field of the JSON body -----

# the row-number column of the sample file; it is only a counter and is never sent
BATCH_INDEX_COLUMN = "ردیف"


def batch_columns(header: Any) -> list[dict[str, Any]]:
    """The data columns of an uploaded file: every header except the row-number column, all plain text.

    The file defines the fields; nothing about the service is read to decide them.
    """
    columns: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cell in header or []:
        name = "" if cell is None else str(cell).strip()
        if not name or name == BATCH_INDEX_COLUMN:
            continue
        if name in seen:
            raise RestRuleError("duplicate_column", name)
        seen.add(name)
        columns.append({"name": name, "type": "text", "required": False, "unique": False})
    return columns


def build_row_request(endpoint: str, definition: dict[str, Any], values: dict[str, object]) -> RestRequest:
    """The request for one Excel row: the saved method as in a manual call, with the row as its JSON body.

    The row's columns form one JSON object. A JSON object body saved with the method is kept and the row
    values are added to it; a row value with the same name as a saved field replaces that field. The
    endpoint, path, query, headers and authentication are the saved ones and are never read from the file.
    """
    filled = json.loads(json.dumps(definition, ensure_ascii=False))
    if values:
        filled["body"] = _row_body(definition.get("body"), values)
    return build_request(endpoint, filled)


def _row_body(body: object, values: dict[str, object]) -> dict[str, Any]:
    fixed: dict[str, Any] = {}
    if isinstance(body, dict) and body.get("mode") == "json" and str(body.get("text") or "").strip():
        try:
            parsed = json.loads(str(body.get("text")))
        except ValueError as error:
            raise RestRuleError("rest_body_invalid", str(error)) from error
        if not isinstance(parsed, dict):
            raise RestRuleError("batch_body_not_object")
        fixed = parsed
    row = {name: "" if value is None else str(value) for name, value in values.items()}
    return {"mode": "json", "text": json.dumps({**fixed, **row}, ensure_ascii=False), "params": []}


# ----- full call log (the editor's export of one call) -----

_LOG_SECRET_HEADERS = frozenset({"authorization", "proxy-authorization", "cookie", "set-cookie"})
_LOG_SECRET_WORDS = ("password", "passwd", "token", "secret", "apikey", "nationalcode")
_LOG_FORM_SECRET = re.compile(r"(?i)((?:password|passwd|token|secret|api[_-]?key)=)[^&\s]*")


def _is_secret_name(name: str) -> bool:
    key = name.lower().replace("_", "").replace("-", "")
    return name.lower() in _LOG_SECRET_HEADERS or any(word in key for word in _LOG_SECRET_WORDS)


def _mask_json_value(value: Any, is_secret: Callable[[str], bool] = _is_secret_name) -> Any:
    if isinstance(value, dict):
        return {
            key: (SECRET_MASK if is_secret(str(key)) and item not in ("", None)
                  else _mask_json_value(item, is_secret))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_mask_json_value(item, is_secret) for item in value]
    return value


def _is_batch_secret_name(name: str) -> bool:
    """A batch shows the inputs it sent, so national codes stay readable; every other secret is masked."""
    key = name.lower().replace("_", "").replace("-", "")
    return name.lower() in _LOG_SECRET_HEADERS or any(word in key for word in _LOG_SECRET_WORDS if word != "nationalcode")


def batch_inputs(request: "RestRequest") -> tuple[tuple[str, str], ...]:
    """The values that were really sent: every field of the JSON body (dotted names) and every query parameter.

    A secret-looking field is shown as SECRET_MASK; a value that is not a JSON object is shown as one raw value.
    """
    pairs: list[tuple[str, str]] = []
    for name, value in parse_qsl_pairs(request.url):
        pairs.append((f"?{name}", SECRET_MASK if _is_batch_secret_name(name) and value else value))
    text = request.data or ""
    if text:
        try:
            parsed = json.loads(text)
        except ValueError:
            pairs.append(("body", text))
        else:
            pairs.extend(_flatten_json(_mask_json_value(parsed, _is_batch_secret_name)))
    return tuple(pairs)


def parse_qsl_pairs(url: str) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(url).query, keep_blank_values=True)


def _flatten_json(value: Any, prefix: str = "") -> list[tuple[str, str]]:
    if isinstance(value, dict):
        pairs: list[tuple[str, str]] = []
        for key, item in value.items():
            pairs.extend(_flatten_json(item, f"{prefix}.{key}" if prefix else str(key)))
        return pairs
    if isinstance(value, list):
        pairs = []
        for index, item in enumerate(value):
            pairs.extend(_flatten_json(item, f"{prefix}[{index}]"))
        return pairs
    return [(prefix, "" if value is None else (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))]


def describe_batch_request(request: "RestRequest") -> str:
    """One sent request as text: the verb and URL, the headers, and the body. Secrets are masked."""
    lines = [f"{request.verb} {request.url}"]
    for name, value in request.headers.items():
        shown = SECRET_MASK if _is_batch_secret_name(name) and value else value
        lines.append(f"{name}: {shown}")
    text = request.data or ""
    if text:
        try:
            body = json.dumps(_mask_json_value(json.loads(text), _is_batch_secret_name), ensure_ascii=False, indent=2)
        except ValueError:
            body = _LOG_FORM_SECRET.sub(lambda match: match.group(1) + SECRET_MASK, text)
        lines.append("")
        lines.append(body)
    return "\n".join(lines)


def mask_log_headers(headers: dict[str, str]) -> dict[str, str]:
    return {name: (SECRET_MASK if _is_secret_name(name) and value else value) for name, value in headers.items()}


def mask_log_body(text: str | None) -> str:
    """A JSON body loses the value of every secret-looking key; a form or raw body loses secret key=value pairs."""
    if not text:
        return ""
    try:
        parsed = json.loads(text)
    except ValueError:
        return _LOG_FORM_SECRET.sub(lambda match: match.group(1) + SECRET_MASK, text)
    return json.dumps(_mask_json_value(parsed), ensure_ascii=False, indent=2)


def build_call_log(request: RestRequest, result: Any, outcome: RestOutcome, called_at: str) -> dict[str, Any]:
    """The whole record of one call: what was sent, what came back, when, and how long it took.

    Secrets (passwords, tokens, keys, Authorization and Cookie headers, national codes) are replaced with SECRET_MASK.
    The response body is complete, not the shortened copy shown in the editor.
    """
    return {
        "called_at": called_at,
        "duration_ms": result.duration_ms,
        "request": {
            "verb": request.verb,
            "url": request.url,
            "headers": mask_log_headers(request.headers),
            "body": mask_log_body(request.data),
        },
        "response": {
            "sent": result.sent,
            "http_status": result.status,
            "problem": result.problem,
            "detail": result.detail,
            "content_type": result.content_type,
            "size_bytes": result.size_bytes,
            "duration_ms": result.duration_ms,
            "headers": mask_log_headers(dict(result.headers or {})),
            "body": result.body,
        },
        "result": {
            "success": outcome.success,
            "code": outcome.result_code,
            "message": outcome.result_message,
            "matches": [
                {"path": m.path, "op": m.op, "expected": m.expected, "actual": m.actual, "passed": m.passed}
                for m in outcome.matches
            ],
        },
        "note": "رمز، توکن، کلید و هدرهای Authorization و Cookie در این فایل با «•••» جایگزین شده‌اند. پیش از اشتراک‌گذاری بررسی کنید.",
    }


def operation_name(verb: str, path: str) -> str:
    """The name a saved REST method gets when it is imported: the verb and the first parts of the path
    ('GET /users/{id}/orders' -> 'GET_users_id_orders'). The importers of Postman and OpenAPI files share it."""
    segments = [segment for segment in path.split("/") if segment][:4]
    slug = "_".join(segment.replace(":", "").replace("{", "").replace("}", "").replace("-", "_")
                    for segment in segments) or "root"
    return f"{verb.upper()}_{slug}"[:80]
