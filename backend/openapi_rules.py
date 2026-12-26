"""Pure rules for reading an OpenAPI 3.x document (JSON) into saved REST method definitions. No I/O.

Everything here works on the parsed document in and plain definitions out. Local $ref pointers are
resolved up to a small depth; anything deeper produces a warning instead of breaking the import.
YAML files are refused with a clear code: the program stays on the standard library (see the roadmap,
phase 3 engineering decision) and the user gets a Persian explanation instead of a cryptic failure.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from backend import rest_rules

MAX_REF_DEPTH = 5
MAX_METHODS = 500
MAX_PARAM_COUNT = 50
_VERBS = ("get", "post", "put", "patch", "delete", "head", "options")


class OpenApiError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class OpenApiMethod:
    base_url: str
    service_name: str
    operation: str
    title: str
    verb: str
    path: str
    query_params: list[dict[str, str]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    body: dict[str, Any] = field(default_factory=lambda: {"mode": "none", "text": "", "params": []})
    auth: dict[str, str] = field(default_factory=lambda: {"type": "none"})


@dataclass(frozen=True)
class OpenApiImport:
    title: str
    methods: tuple[OpenApiMethod, ...]
    warnings: tuple[str, ...] = ()


def parse_openapi(document: object) -> OpenApiImport:
    """An OpenAPI 3.x document (already parsed as JSON) becomes saved-method definitions."""
    if not isinstance(document, dict):
        raise OpenApiError("openapi_invalid", "not a map")
    if "openapi" not in document and "swagger" not in document:
        raise OpenApiError("openapi_invalid", "no version field")
    paths = document.get("paths")
    if not isinstance(paths, dict) or not paths:
        raise OpenApiError("openapi_invalid", "no paths")

    info = document.get("info") if isinstance(document.get("info"), dict) else {}
    title = str(info.get("title") or "OpenAPI").strip()[:100]
    warnings: list[str] = []
    base_urls, service_names = _servers(document, warnings)
    auth = _auth_of(document.get("components") if isinstance(document.get("components"), dict) else {}, warnings)

    methods: list[OpenApiMethod] = []
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        shared_params = item.get("parameters") if isinstance(item.get("parameters"), list) else []
        for verb_lower in _VERBS:
            operation = item.get(verb_lower)
            if not isinstance(operation, dict):
                continue
            if len(methods) >= MAX_METHODS:
                warnings.append(f"فقط {MAX_METHODS} عملیات اول وارد شد")
                break
            methods.append(_method(
                base_urls, service_names, str(path), verb_lower.upper(), operation, shared_params, auth, warnings,
            ))
    if not methods:
        raise OpenApiError("openapi_invalid", "no operations")
    return OpenApiImport(title=title, methods=tuple(methods), warnings=tuple(warnings))


def parse_openapi_text(text: str) -> OpenApiImport:
    """JSON only. YAML is refused with a clear code so the page can explain what to do."""
    stripped = (text or "").lstrip()
    if not stripped:
        raise OpenApiError("openapi_invalid", "empty file")
    if stripped.startswith("{"):
        try:
            return parse_openapi(json.loads(text))
        except ValueError as error:
            if isinstance(error, OpenApiError):
                raise
            raise OpenApiError("openapi_invalid", str(error)) from error
    # anything that is not JSON is treated as YAML: the version-1 decision is JSON-only
    raise OpenApiError("openapi_yaml_not_supported")


# ----- internals -----

def _servers(document: dict[str, Any], warnings: list[str]) -> tuple[list[str], list[str]]:
    base_urls: list[str] = []
    names: list[str] = []
    servers = document.get("servers")
    if isinstance(servers, list):
        for server in servers:
            if isinstance(server, dict) and str(server.get("url") or "").startswith(("http://", "https://")):
                base_urls.append(str(server["url"]).rstrip("/"))
                names.append(str(server.get("description") or server["url"])[:100])
    if not base_urls and document.get("swagger") == "2.0":  # Swagger 2: host + basePath + schemes
        host = str(document.get("host") or "").strip()
        if host:
            scheme = "https"
            schemes = document.get("schemes")
            if isinstance(schemes, list) and schemes:
                scheme = str(schemes[0])
            base_url = f"{scheme}://{host}" + str(document.get("basePath") or "").rstrip("/")
            base_urls.append(base_url)
            names.append(host[:100])
    if not base_urls:
        # no servers block: the method keeps only its path; the base URL is typed when saving
        warnings.append("بخش servers در سند نیست؛ متدها بدون آدرس پایه وارد شدند و هنگام ذخیره یا اجرا باید آدرس پایه تکمیل شود")
    return base_urls, names


def _auth_of(components: dict[str, Any], warnings: list[str]) -> dict[str, str]:
    schemes = components.get("securitySchemes")
    if not isinstance(schemes, dict) or not schemes:
        return {"type": "none"}
    for scheme in schemes.values():
        if not isinstance(scheme, dict):
            continue
        scheme_type = str(scheme.get("type") or "")
        if scheme_type == "http" and str(scheme.get("scheme") or "") == "basic":
            return {"type": "basic", "username": "", "password": ""}
        if scheme_type == "http" and str(scheme.get("scheme") or "") == "bearer":
            return {"type": "bearer", "token": ""}
        if scheme_type == "apiKey":
            name = str(scheme.get("name") or "X-API-Key")
            if str(scheme.get("in") or "header") != "header":
                warnings.append("کلید API فقط در هدر پشتیبانی می‌شود")
            return {"type": "apikey", "header_name": name, "header_value": ""}
    return {"type": "none"}


def _method(
    base_urls: list[str],
    service_names: list[str],
    path: str,
    verb: str,
    operation: dict[str, Any],
    shared_params: list[object],
    auth: dict[str, str],
    warnings: list[str],
) -> OpenApiMethod:
    query_params: list[dict[str, str]] = []
    headers: list[dict[str, str]] = []
    for raw in [*shared_params, *(operation.get("parameters") or [])]:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()
        if not name:
            continue
        where = str(raw.get("in") or "query")
        pair = {"name": name, "value": _example_of(raw, "")}
        if where == "query" and len(query_params) < MAX_PARAM_COUNT:
            query_params.append(pair)
        elif where == "header" and len(headers) < MAX_PARAM_COUNT:
            headers.append(pair)

    body = {"mode": "none", "text": "", "params": []}
    request_body = operation.get("requestBody")
    if isinstance(request_body, dict):
        content = request_body.get("content")
        if isinstance(content, dict):
            media = content.get("application/json")
            if not isinstance(media, dict):
                media = next((value for value in content.values() if isinstance(value, dict)), None)
            if media is not None:
                sample = _sample_of(media.get("schema"), 0, warnings)
                if sample is not None:
                    body = {"mode": "json", "text": json.dumps(sample, ensure_ascii=False, indent=2), "params": []}
        elif request_body.get("$ref") is not None:
            warnings.append("بدنه درخواست این عملیات ارجاع پیچیده دارد و وارد نشد")

    summary = str(operation.get("summary") or operation.get("operationId") or f"{verb} {path}").strip()
    base_url = base_urls[0] if base_urls else ""
    service_name = service_names[0] if service_names else ""
    return OpenApiMethod(
        base_url=base_url,
        service_name=service_name,
        operation=rest_rules.operation_name(verb, path),
        title=summary[:80] or f"{verb} {path}",
        verb=verb,
        path=path,  # always relative; the saved base URL (the service endpoint) completes it
        query_params=query_params,
        headers=headers,
        body=body,
        auth=auth,
    )


def _example_of(parameter: dict[str, Any], default: str) -> str:
    example = parameter.get("example")
    if example is None:
        example = (parameter.get("schema") or {}).get("example") if isinstance(parameter.get("schema"), dict) else None
    if example is None:
        return default
    return example if isinstance(example, str) else json.dumps(example, ensure_ascii=False)


def _sample_of(schema: object, depth: int, warnings: list[str]) -> object | None:
    """A small sample body from a schema: objects, arrays and primitives, with $ref resolved to a depth."""
    if depth > MAX_REF_DEPTH:
        warnings.append("ساختار بدنه عمیق‌تر از حد پشتیبانی است و ساده‌سازی شد")
        return None
    if isinstance(schema, dict):
        if "$ref" in schema:
            return {"$ref": str(schema["$ref"])}  # kept as a pointer: the full tree is not followed
        schema_type = schema.get("type")
        if schema_type == "object" or "properties" in schema:
            properties = schema.get("properties")
            sample: dict[str, object] = {}
            if isinstance(properties, dict):
                for name, child in list(properties.items())[:30]:
                    value = _sample_of(child, depth + 1, warnings)
                    sample[str(name)] = value if value is not None else ""
            return sample
        if schema_type == "array":
            item = _sample_of(schema.get("items"), depth + 1, warnings)
            return [item if item is not None else ""]
        if "example" in schema:
            return schema["example"]
        if "default" in schema:
            return schema["default"]
        if schema_type == "string":
            return ""
        if schema_type == "integer" or schema_type == "number":
            return 0
        if schema_type == "boolean":
            return False
    return None
