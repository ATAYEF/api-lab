"""Pure rules for reading a Postman Collection (v2.1) into saved REST method definitions. No I/O.

Folders become services (grouped by their requests' host, named after the folder); every request becomes
one saved method with its verb, full URL, headers, query parameters, body and authentication. Only what
the editor can represent is kept; anything else produces a warning instead of breaking the import.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from backend import rest_rules

MAX_METHODS = 500


class PostmanError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class PostmanMethod:
    base_url: str
    service_name: str
    operation: str
    title: str
    verb: str
    path: str  # the full URL: a Postman request carries its address itself
    query_params: list[dict[str, str]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    body: dict[str, Any] = field(default_factory=lambda: {"mode": "none", "text": "", "params": []})
    auth: dict[str, str] = field(default_factory=lambda: {"type": "none"})
    # collection and folders above the request: what tells two services of one gateway apart
    group: str = ""


@dataclass(frozen=True)
class PostmanImport:
    title: str
    methods: tuple[PostmanMethod, ...]
    warnings: tuple[str, ...] = ()


def parse_collection(document: object) -> PostmanImport:
    if not isinstance(document, dict):
        raise PostmanError("postman_invalid", "not a map")
    info = document.get("info")
    if not isinstance(info, dict) or not isinstance(document.get("item"), list):
        raise PostmanError("postman_invalid", "not a collection")
    title = str(info.get("name") or "Postman").strip()[:100]
    warnings: list[str] = []
    methods: list[PostmanMethod] = []
    _walk(document.get("item") or [], title, methods, warnings, (title,))
    methods = methods[:MAX_METHODS]
    if len(methods) > MAX_METHODS:
        warnings.append(f"فقط {MAX_METHODS} درخواست اول وارد شد")
    if not methods:
        raise PostmanError("postman_invalid", "no requests")
    return PostmanImport(title=title, methods=tuple(methods), warnings=tuple(warnings))


# ----- internals -----

def _walk(items: list[Any], folder: str, methods: list[PostmanMethod], warnings: list[str],
          trail: tuple[str, ...] = ()) -> None:
    for item in items:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("item"), list):
            name = str(item.get("name") or folder)
            _walk(item["item"], name, methods, warnings, (*trail, name))
            continue
        method = _request(item, folder, warnings, trail)
        if method is not None:
            methods.append(method)


def _request(item: dict[str, Any], folder: str, warnings: list[str], trail: tuple[str, ...] = ()) -> PostmanMethod | None:
    request = item.get("request")
    if not isinstance(request, dict):
        return None
    name = str(item.get("name") or request.get("name") or "request").strip()[:80] or "request"
    verb = str(request.get("method") or "GET").strip().upper()
    url = _url_of(request.get("url"))
    if not url:
        warnings.append(f"{name}: آدرس درخواست خوانده نشد و وارد نشد")
        return None
    parts = urlsplit(url)
    base_url = f"{parts.scheme}://{parts.netloc}"
    query_params = _query_of(request.get("url"), parts)
    headers = _headers_of(request.get("header"))
    body = _body_of(request.get("body"), warnings, name)
    auth = _auth_of(request.get("auth"))
    return PostmanMethod(
        base_url=base_url,
        service_name=folder[:100],
        operation=rest_rules.operation_name(verb, parts.path),
        title=name,
        verb=verb,
        path=url,
        query_params=query_params,
        headers=headers,
        body=body,
        auth=auth,
        group=" / ".join(trail),
    )


def _url_of(raw: object) -> str:
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, dict):
        if isinstance(raw.get("raw"), str):
            return raw["raw"].strip()
        host = raw.get("host")
        path = raw.get("path")
        if isinstance(host, list) and isinstance(path, list):
            return "/".join(str(part) for part in host + path)
    return ""


def _query_of(raw: object, parts) -> list[dict[str, str]]:
    pairs: list[dict[str, str]] = []
    if isinstance(raw, dict) and isinstance(raw.get("query"), list):
        for item in raw["query"]:
            if isinstance(item, dict) and item.get("key"):
                pairs.append({"name": str(item["key"]), "value": str(item.get("value") or "")})
    if not pairs and parts.query:
        from urllib.parse import parse_qsl
        pairs = [{"name": key, "value": value} for key, value in parse_qsl(parts.query)]
    return pairs[:50]


def _headers_of(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    pairs = []
    for item in raw:
        if isinstance(item, dict) and item.get("key"):
            pairs.append({"name": str(item["key"]).strip(), "value": str(item.get("value") or "")})
    return pairs[:50]


def _body_of(raw: object, warnings: list[str], name: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"mode": "none", "text": "", "params": []}
    mode = str(raw.get("mode") or "")
    if mode == "raw":
        options = raw.get("options") if isinstance(raw.get("options"), dict) else {}
        language = str(((options.get("raw") or {}).get("language")) or "")
        text = str(raw.get("raw") or "")
        if language == "json":
            return {"mode": "json", "text": text, "params": []}
        return {"mode": "raw", "text": text, "params": []}
    if mode in ("urlencoded", "formdata"):
        params = []
        fields = raw.get("urlencoded") if mode == "urlencoded" else raw.get("formdata")
        if isinstance(fields, list):
            for item in fields:
                if isinstance(item, dict) and item.get("key"):
                    params.append({"name": str(item["key"]), "value": str(item.get("value") or "")})
        if mode == "formdata" and params:
            warnings.append(f"{name}: بدنه‌ی multipart به فرم urlencoded ساده تبدیل شد")
        return {"mode": "form", "text": "", "params": params[:50]}
    if mode == "graphql":
        warnings.append(f"{name}: بدنه‌ی GraphQL به‌صورت خام وارد شد")
        text = str(raw.get("graphql") or {}) if isinstance(raw.get("graphql"), str) else str((raw.get("graphql") or {}).get("query") or "")
        return {"mode": "raw", "text": text, "params": []}
    return {"mode": "none", "text": "", "params": []}


def _auth_of(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {"type": "none"}
    auth_type = str(raw.get("type") or "")
    data = raw.get(auth_type) if isinstance(raw.get(auth_type), list) else []
    values = {str(item.get("key")): str(item.get("value") or "")
              for item in data if isinstance(item, dict) and item.get("key")}
    if auth_type == "basic":
        return {"type": "basic", "username": values.get("username", ""), "password": values.get("password", "")}
    if auth_type == "bearer":
        return {"type": "bearer", "token": values.get("token", "")}
    if auth_type == "apikey":
        if values.get("in", "header") != "header":
            return {"type": "none"}
        return {"type": "apikey", "header_name": values.get("key", "X-API-Key"),
                "header_value": values.get("value", "")}
    return {"type": "none"}

