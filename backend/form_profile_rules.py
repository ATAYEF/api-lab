"""Pure rules for form profiles: a saved state of the SOAP or REST form.

A profile keeps everything the form shows (connection, selected method, values, headers, REST request). Secrets
(passwords, tokens, key values, headers that carry credentials) are split out of the state so that the adapter can
store them sealed. Nothing here touches the network, the file system or the UI.
"""

from __future__ import annotations

import copy
import json
import unicodedata
from typing import Any

from backend import secret_names
from backend.rest_rules import SECRET_MASK

SOAP = "soap"
REST = "rest"
KINDS = (SOAP, REST)

MAX_NAME = 100
MAX_STATE_BYTES = 1_000_000
MAX_ITEMS = 200
MAX_MEMORY = 100  # methods whose last inputs one profile remembers

_REST_AUTH_KEYS = ("username", "password", "token", "header_name", "header_value", "type")


class FormProfileError(ValueError):
    """A rule was broken. The code is shown to the user through messages.text."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def clean_kind(kind: object) -> str:
    text = str(kind or "")
    if text not in KINDS:
        raise FormProfileError("form_profile_kind_invalid")
    return text


# Persian writes half-spaces (ZWNJ) and joiners inside words; they are format characters, not control characters
_ALLOWED_FORMAT_CHARS = frozenset({"\u200c", "\u200d"})


def _is_control(ch: str) -> bool:
    category = unicodedata.category(ch)
    if category == "Cf":
        return ch not in _ALLOWED_FORMAT_CHARS
    return category in ("Cc", "Cs", "Co", "Cn")


def clean_name(name: object) -> str:
    text = unicodedata.normalize("NFC", str(name or "")).strip()
    if not text or len(text) > MAX_NAME or any(_is_control(ch) for ch in text):
        raise FormProfileError("form_profile_name_required")
    return text


def same_name(first: str, second: str) -> bool:
    return first.casefold() == second.casefold()


def normalize_state(kind: str, raw: object) -> dict[str, Any]:
    """Keeps only the keys the form uses and checks their types and sizes. Unknown keys are dropped."""
    if not isinstance(raw, dict):
        raise FormProfileError("form_profile_invalid", "state")
    clean = _soap_state if kind == SOAP else _rest_state
    state = clean(raw)
    if len(json.dumps(state, ensure_ascii=False)) > MAX_STATE_BYTES:
        raise FormProfileError("form_profile_invalid", "too large")
    memory = raw.get("memory")
    if isinstance(memory, dict) and memory:
        # the last inputs of every method, oldest first; the oldest give way when the profile gets too large
        kept = {
            _text(key, 2500): clean(entry) for key, entry in list(memory.items())[-MAX_MEMORY:] if isinstance(entry, dict)
        }
        state["memory"] = kept
        while kept and len(json.dumps(state, ensure_ascii=False)) > MAX_STATE_BYTES:
            del kept[next(iter(kept))]
    return state


def split(kind: str, state: dict[str, Any], previous: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    """Returns (public state, secrets). The public state has the secret places emptied; secrets maps place -> value.

    A value equal to the editor's mask keeps the value that was stored before, because the mask is only what a
    saved method shows, not a real secret.
    """
    public = copy.deepcopy(state)
    secrets: dict[str, str] = {}
    for key, entry in public.get("memory", {}).items():
        prefix = f"mem.{key}."
        public["memory"][key], found = split(kind, entry, _Remembered(previous, prefix))
        secrets.update({prefix + place: value for place, value in found.items()})
    if kind == SOAP:
        _take(secrets, "soap.password", public, "transportPassword", previous)
        for group, prefix in (("runtimeHeaders", "soap.runtime"), ("draftHeaders", "soap.draft")):
            for index, header in enumerate(public.get(group, [])):
                if _is_secret_header(header):
                    _take(secrets, f"{prefix}.{index}", header, "value", previous)
    else:
        definition = public["definition"]
        for key in secret_names.AUTH_SECRET_FIELDS:
            if key in definition["auth"]:
                _take(secrets, f"rest.auth.{key}", definition["auth"], key, previous)
        for group in ("query_params", "headers"):
            for index, pair in enumerate(definition[group]):
                if secret_names.is_sensitive_name(pair["name"]):
                    _take(secrets, f"rest.{group}.{index}", pair, "value", previous)
        for index, pair in enumerate(definition["body"]["params"]):
            if secret_names.is_sensitive_name(pair["name"]):
                _take(secrets, f"rest.body.{index}", pair, "value", previous)
    return public, {key: value for key, value in secrets.items() if value}


def merge(kind: str, public: dict[str, Any], secrets: dict[str, str]) -> dict[str, Any]:
    """The state the form needs: the public state with its secret places filled back in."""
    state = copy.deepcopy(public)
    for key, entry in state.get("memory", {}).items():
        prefix = f"mem.{key}."
        own = {place[len(prefix):]: value for place, value in secrets.items() if place.startswith(prefix)}
        state["memory"][key] = merge(kind, entry, own)
    if kind == SOAP:
        state["transportPassword"] = secrets.get("soap.password", "")
        for group, prefix in (("runtimeHeaders", "soap.runtime"), ("draftHeaders", "soap.draft")):
            for index, header in enumerate(state.get(group, [])):
                if _is_secret_header(header):
                    header["value"] = secrets.get(f"{prefix}.{index}", "")
    else:
        definition = state["definition"]
        for key in secret_names.AUTH_SECRET_FIELDS:
            if key in definition["auth"]:
                definition["auth"][key] = secrets.get(f"rest.auth.{key}", "")
        for group in ("query_params", "headers"):
            for index, pair in enumerate(definition[group]):
                if secret_names.is_sensitive_name(pair["name"]):
                    pair["value"] = secrets.get(f"rest.{group}.{index}", "")
        for index, pair in enumerate(definition["body"]["params"]):
            if secret_names.is_sensitive_name(pair["name"]):
                pair["value"] = secrets.get(f"rest.body.{index}", "")
    return state


def empty_state(kind: str) -> dict[str, Any]:
    """A new profile starts blank: the form is cleared, only the name is kept."""
    if kind == SOAP:
        return normalize_state(SOAP, {})
    return normalize_state(REST, {})


# ----- helpers -----


class _Remembered:
    """The stored secrets of one remembered method. A mask with nothing stored stays a mask: it stands for the
    secret of the saved method, which the server fills in when the request is sent."""

    def __init__(self, previous: dict[str, str], prefix: str) -> None:
        self._previous, self._prefix = previous, prefix

    def get(self, key: str, default: str = "") -> str:
        return self._previous.get(self._prefix + key) or SECRET_MASK


def _is_secret_header(header: dict[str, Any]) -> bool:
    return bool(header.get("secret")) or secret_names.is_sensitive_name(header.get("name", ""))


def _take(secrets: dict[str, str], key: str, container: dict[str, Any], field: str, previous: dict[str, str]) -> None:
    value = _text(container.get(field), 5000)
    if value == SECRET_MASK:
        value = previous.get(key, "")
    secrets[key] = value
    container[field] = ""


def _text(value: object, limit: int) -> str:
    text = "" if value is None else str(value)
    if len(text) > limit:
        raise FormProfileError("form_profile_invalid", "text is too long")
    return text


def _items(value: object) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise FormProfileError("form_profile_invalid", "list")
    return value


def _mapping(value: object) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > MAX_ITEMS:
        raise FormProfileError("form_profile_invalid", "mapping")
    return value


def _pair(item: object) -> dict[str, str]:
    if not isinstance(item, dict):
        raise FormProfileError("form_profile_invalid", "pair")
    return {"name": _text(item.get("name"), 200), "value": _text(item.get("value"), 5000)}


def _pairs(value: object) -> list[dict[str, str]]:
    return [_pair(item) for item in _items(value)]


def _header(item: object) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise FormProfileError("form_profile_invalid", "header")
    return {
        "name": _text(item.get("name"), 200),
        "value": _text(item.get("value"), 5000),
        "secret": bool(item.get("secret")),
    }


def _int(value: object, default: int) -> int:
    try:
        return max(0, min(999, int(value)))
    except (TypeError, ValueError):
        return default


def _soap_state(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "endpoint": _text(raw.get("endpoint"), 2000),
        "authType": "http_basic" if raw.get("authType") == "http_basic" else "none",
        "transportUser": _text(raw.get("transportUser"), 500),
        "transportPassword": _text(raw.get("transportPassword"), 1000),
        "timeout": _text(raw.get("timeout") if raw.get("timeout") is not None else "30", 10),
        "runtimeHeaders": [_header(item) for item in _items(raw.get("runtimeHeaders"))],
        "operation": _text(raw.get("operation"), 200),
        "constants": {
            _text(name, 200): _text(value, 5000) for name, value in _mapping(raw.get("constants")).items()
        },
        "draftHeaders": [_header(item) for item in _items(raw.get("draftHeaders"))],
        "mode": "bulk" if raw.get("mode") == "bulk" else "manual",
    }


def _rest_state(raw: dict[str, Any]) -> dict[str, Any]:
    definition = raw.get("definition") if isinstance(raw.get("definition"), dict) else {}
    body = definition.get("body") if isinstance(definition.get("body"), dict) else {}
    auth_raw = definition.get("auth") if isinstance(definition.get("auth"), dict) else {}
    result = definition.get("result") if isinstance(definition.get("result"), dict) else {}
    auth = {key: _text(auth_raw.get(key), 5000) for key in _REST_AUTH_KEYS if key in auth_raw}
    auth["type"] = _text(auth_raw.get("type") or "none", 20)
    return {
        "title": _text(raw.get("title"), 200),
        "definition": {
            "verb": _text(definition.get("verb") or "GET", 10),
            "path": _text(definition.get("path"), 4000),
            "query_params": _pairs(definition.get("query_params")),
            "headers": _pairs(definition.get("headers")),
            "body": {
                "mode": _text(body.get("mode") or "none", 10),
                "text": _text(body.get("text"), 200_000),
                "params": _pairs(body.get("params")),
            },
            "auth": auth,
            "result": {
                "status_min": _int(result.get("status_min"), 200),
                "status_max": _int(result.get("status_max"), 299),
                "fields": [
                    {
                        "path": _text(rule.get("path"), 300),
                        "op": _text(rule.get("op"), 20),
                        "value": _text(rule.get("value"), 1000),
                    }
                    for rule in _items(result.get("fields"))
                    if isinstance(rule, dict)
                ],
            },
        },
    }


# ----- the picture that stands for a profile (the chosen avatar; "user" is the default) -----

AVATARS = ("user", "engineer_m", "engineer_f", "engineer_h", "ai", "neural", "chip", "code", "database", "cloud", "bug", "gear", "lab", "planet", "rocket", "shield", "bolt", "leaf", "star", "cube", "compass", "globe", "flame", "moon")
DEFAULT_AVATAR = "user"


def clean_avatar(avatar: object) -> str:
    value = str(avatar or DEFAULT_AVATAR)
    if value not in AVATARS:
        raise FormProfileError("form_profile_avatar_invalid")
    return value
