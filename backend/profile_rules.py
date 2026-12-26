"""Pure rules for service profiles.

A profile describes one SOAP operation: endpoint, namespace, authentication, input columns, body mapping,
and how the response is judged. No file, network, or UI access happens here. Validation rejects anything
that could produce malformed XML or an unsafe HTTP header, because profile files can be edited by users.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, replace
from typing import Any


class ProfileError(ValueError):
    """The profile document is invalid. The message is a short English reason, shown to the user as-is."""


SOAP_VERSIONS = ("1.1", "1.2")
TRANSPORT_TYPES = ("none", "http_basic")
AUTH_TYPES = ("none", "http_basic", "ws_security", "custom_header")
PASSWORD_TYPES = ("text", "digest")
COLUMN_TYPES = ("national_code", "positive_integer", "text")
SETTING_TYPES = ("integer", "text")
SOURCES = ("column", "run_setting", "username", "password", "constant", "empty", "null")

_PROFILE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_XML_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}")
_HEADER_NAME = re.compile(r"[A-Za-z0-9-]{1,64}")
_NAMESPACE = re.compile(r"(https?://|urn:)[^\s<>\"]+")
_SOAP_ACTION = re.compile(r"[^\s<>\"]+")
_INTEGER = re.compile(r"-?[0-9]{1,9}")
_RESERVED_HEADERS = frozenset(
    {"host", "content-type", "content-length", "soapaction", "authorization", "transfer-encoding"}
)


@dataclass(frozen=True)
class Credentials:
    username_label: str = "نام کاربری"
    password_label: str = "رمز عبور"
    username: str = ""  # the service user name for the body
    password: str = ""  # the service password for the body


@dataclass(frozen=True)
class Transport:
    type: str = "none"
    username: str = ""  # HTTP Basic user name
    password: str = ""  # HTTP Basic password


@dataclass(frozen=True)
class Header:
    name: str
    value: str = ""  # a secret header is stored with an empty value and must be entered for each run
    secret: bool = False


@dataclass(frozen=True)
class Auth:
    type: str = "none"
    header_name: str = ""
    password_type: str = "text"


@dataclass(frozen=True)
class RunSetting:
    name: str
    label: str
    type: str
    default: str


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    required: bool = True
    unique: bool = False


@dataclass(frozen=True)
class BodyField:
    element: str
    source: str
    ref: str = ""
    value: str = ""
    path: str = ""  # the complex elements this element sits in, e.g. "request/StuffPayehID_List"; "" for the top level
    multi: bool = False  # the column may hold several values: one element each
    kind: str = ""  # for a constant: the column type it has in an Excel run ("" in profiles saved before this)
    required: bool = False  # for a constant: the column is required in an Excel run
    unique: bool = False  # for a constant: the column is unique in an Excel run
    ns: str | None = None  # the namespace of the element when it is not the service's ("" = none); None = the service's
    path_ns: tuple[str | None, ...] = ()  # the same for each complex element of `path`


@dataclass(frozen=True)
class ResultSpec:
    code_element: str = ""
    success_value: str = "0"
    message_element: str = ""
    detail_element: str = ""


@dataclass(frozen=True)
class ServiceProfile:
    id: str
    service: str
    title: str
    endpoint: str
    soap_version: str
    namespace: str
    operation: str
    soap_action: str
    auth: Auth
    credentials: Credentials
    run_settings: tuple[RunSetting, ...]
    columns: tuple[Column, ...]
    body: tuple[BodyField, ...]
    result: ResultSpec
    transport: Transport = Transport()
    headers: tuple[Header, ...] = ()

    @property
    def action(self) -> str:
        """SOAPAction value: the explicit one if given, otherwise namespace + operation."""
        return self.soap_action or f"{self.namespace.rstrip('/')}/{self.operation}"



def parse_profile(data: object) -> ServiceProfile:
    doc = _mapping(data, "profile")
    columns = tuple(_column(item) for item in _items(doc, "columns", required=False))
    _unique([column.name for column in columns], "columns")

    settings = tuple(_run_setting(item) for item in _items(doc, "run_settings", required=False))
    _unique([setting.name for setting in settings], "run_settings")
    headers = tuple(_header(item) for item in _items(doc, "headers", required=False))
    _unique([header.name for header in headers], "headers")
    column_names = {column.name for column in columns}
    setting_names = {setting.name for setting in settings}

    body = tuple(_body_field(item, column_names, setting_names) for item in _items(doc, "body"))
    if not body:
        raise ProfileError("بدنه‌ی درخواست باید حداقل یک فیلد داشته باشد")

    endpoint = _text(doc, "endpoint", default="", max_len=2000)
    if endpoint and not endpoint.lower().startswith(("http://", "https://")):
        raise ProfileError("endpoint: must start with http:// or https://")

    return ServiceProfile(
        id=_text(doc, "id", _PROFILE_ID),
        service=_text(doc, "service", default="", max_len=100),
        title=_text(doc, "title", default="", max_len=200),
        endpoint=endpoint,
        soap_version=_choice(doc, "soap_version", SOAP_VERSIONS, default="1.1"),
        namespace=_text(doc, "namespace", _NAMESPACE, max_len=500),
        operation=_text(doc, "operation", _XML_NAME),
        soap_action=_text(doc, "soap_action", _SOAP_ACTION, default="", max_len=500),
        auth=_auth(_mapping(doc.get("auth", {}), "auth")),
        credentials=_credentials(_mapping(doc.get("credentials", {}), "credentials")),
        run_settings=settings,
        columns=columns,
        body=body,
        result=_result(_mapping(doc.get("result", {}), "result")),
        transport=_transport(_mapping(doc.get("transport", {}), "transport")),
        headers=headers,
    )


def to_document(profile: ServiceProfile) -> dict[str, Any]:
    """The JSON-shaped document for a profile (lists, not tuples). parse_profile(to_document(p)) returns an equal profile."""
    return _as_plain(asdict(profile))


def _as_plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _as_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_plain(item) for item in value]
    return value


def _column(item: object) -> Column:
    doc = _mapping(item, "columns item")
    return Column(
        name=_text(doc, "name", _XML_NAME),
        type=_choice(doc, "type", COLUMN_TYPES),
        required=_bool(doc, "required", True),
        unique=_bool(doc, "unique", False),
    )


def _run_setting(item: object) -> RunSetting:
    doc = _mapping(item, "run_settings item")
    name = _text(doc, "name", _XML_NAME)
    setting_type = _choice(doc, "type", SETTING_TYPES)
    raw_default = doc.get("default", "")
    if isinstance(raw_default, bool) or not isinstance(raw_default, (str, int)):
        raise ProfileError(f"run_settings.{name}: default must be text or an integer")
    default = str(raw_default).strip()
    if setting_type == "integer" and not _INTEGER.fullmatch(default):
        raise ProfileError(f"run_settings.{name}: default must be an integer")
    return RunSetting(
        name=name,
        label=_text(doc, "label", default=name, max_len=100),
        type=setting_type,
        default=default,
    )


_MAX_PATH_DEPTH = 3


def _body_field(item: object, column_names: set[str], setting_names: set[str]) -> BodyField:
    doc = _mapping(item, "body item")
    element = _text(doc, "element", _XML_NAME)
    source = _choice(doc, "source", SOURCES)
    ref = ""
    value = ""
    path = ""
    if doc.get("path"):
        parts = str(doc["path"]).split("/")
        if len(parts) > _MAX_PATH_DEPTH or not all(_XML_NAME.fullmatch(part) for part in parts):
            raise ProfileError(f"body.{element}: invalid path '{doc['path']}'")
        path = "/".join(parts)
    ns = _namespace_mark(doc.get("ns"), element)
    path_ns: tuple[str | None, ...] = ()
    if doc.get("path_ns"):  # an empty list (a profile written by to_document) means no marks
        marks = doc["path_ns"]
        if not isinstance(marks, list) or len(marks) != len(path.split("/")) or not path:
            raise ProfileError(f"body.{element}: path_ns must have one entry for each element of the path")
        path_ns = tuple(_namespace_mark(mark, element) for mark in marks)
    multi = _bool(doc, "multi", False)
    if multi and source not in ("column", "constant"):
        raise ProfileError(f"body.{element}: only a column or a fixed value can hold several values")
    kind = str(doc.get("kind", "") or "")
    if kind and kind not in COLUMN_TYPES:
        raise ProfileError(f"body.{element}: unknown column type '{kind}'")
    required = _bool(doc, "required", False)
    unique = _bool(doc, "unique", False)
    if source == "column":
        ref = _text(doc, "ref", _XML_NAME)
        if ref not in column_names:
            raise ProfileError(f"body.{element}: unknown column '{ref}'")
    elif source == "run_setting":
        ref = _text(doc, "ref", _XML_NAME)
        if ref not in setting_names:
            raise ProfileError(f"body.{element}: unknown run setting '{ref}'")
    elif source == "constant":
        value = _text(doc, "value", default="", max_len=20000 if multi else 500)  # a list can hold many values
    return BodyField(
        element=element, source=source, ref=ref, value=value, path=path, multi=multi,
        kind=kind, required=required, unique=unique, ns=ns, path_ns=path_ns,
    )


def _namespace_mark(value: object, element: str) -> str | None:
    """A namespace written in the profile: text without spaces or control characters, or empty for no namespace."""
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 300 or any(ch.isspace() or ord(ch) < 32 for ch in value):
        raise ProfileError(f"body.{element}: invalid namespace")
    return value


def _fallback_kind(name: str) -> str:
    """A profile saved before constants kept their column type: the national code rule by name."""
    return "national_code" if "national" in name.lower() else "text"


def bulk_profile(profile: ServiceProfile) -> ServiceProfile:
    """The method as an Excel run sees it: every parameter is a column in WSDL order, including the ones
    fixed in the table, so each row of the file carries its own value. The table's fixed values are not used."""
    by_name = {column.name: column for column in profile.columns}
    columns: list[Column] = []
    body: list[BodyField] = []
    for item in profile.body:
        if item.source == "column":
            columns.append(by_name[item.ref])
            body.append(item)
        elif item.source == "constant":
            name = ".".join([*item.path.split("/"), item.element]) if item.path else item.element
            kind = item.kind or _fallback_kind(item.element)
            columns.append(Column(name=name, type=kind, required=item.required, unique=item.unique))
            body.append(BodyField(element=item.element, source="column", ref=name, path=item.path, multi=item.multi,
                                  ns=item.ns, path_ns=item.path_ns))
        else:
            body.append(item)
    return replace(profile, columns=tuple(columns), body=tuple(body))


def _auth(doc: dict[str, Any]) -> Auth:
    auth_type = _choice(doc, "type", AUTH_TYPES, default="none")
    header_name = ""
    password_type = "text"
    if auth_type == "custom_header":
        header_name = _text(doc, "header_name", _HEADER_NAME)
        if header_name.lower() in _RESERVED_HEADERS:
            raise ProfileError(f"auth.header_name: '{header_name}' is reserved")
    if auth_type == "ws_security":
        password_type = _choice(doc, "password_type", PASSWORD_TYPES, default="text")
    return Auth(type=auth_type, header_name=header_name, password_type=password_type)


def _credentials(doc: dict[str, Any]) -> Credentials:
    return Credentials(
        username_label=_text(doc, "username_label", default="نام کاربری", max_len=60),
        password_label=_text(doc, "password_label", default="رمز عبور", max_len=60),
        username=_text(doc, "username", default="", max_len=200),
        password=_text(doc, "password", default="", max_len=500),
    )


def _transport(doc: dict[str, Any]) -> Transport:
    return Transport(
        type=_choice(doc, "type", TRANSPORT_TYPES, default="none"),
        username=_text(doc, "username", default="", max_len=200),
        password=_text(doc, "password", default="", max_len=500),
    )


def _header(item: object) -> Header:
    doc = _mapping(item, "headers item")
    name = _text(doc, "name", _HEADER_NAME)
    if name.lower() in _RESERVED_HEADERS:
        raise ProfileError(f"headers: '{name}' is reserved")
    value = _text(doc, "value", default="", max_len=500)
    if any(ord(char) < 32 for char in value):
        raise ProfileError(f"headers.{name}: value contains control characters")
    return Header(name=name, value=value, secret=_bool(doc, "secret", False))


def _result(doc: dict[str, Any]) -> ResultSpec:
    return ResultSpec(
        code_element=_text(doc, "code_element", _XML_NAME, default=""),
        success_value=_text(doc, "success_value", default="0", max_len=100),
        message_element=_text(doc, "message_element", _XML_NAME, default=""),
        detail_element=_text(doc, "detail_element", _XML_NAME, default=""),
    )


def _mapping(value: object, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProfileError(f"{where}: must be an object")
    return value


def _items(doc: dict[str, Any], key: str, required: bool = True) -> list[Any]:
    value = doc.get(key)
    if value is None:
        if required:
            raise ProfileError(f"{key}: required")
        return []
    if not isinstance(value, list):
        raise ProfileError(f"{key}: must be a list")
    return value


def _text(
    doc: dict[str, Any],
    key: str,
    pattern: re.Pattern[str] | None = None,
    *,
    default: str | None = None,
    max_len: int = 200,
) -> str:
    value = doc.get(key)
    if value is None:
        if default is not None:
            return default
        raise ProfileError(f"{key}: required")
    if not isinstance(value, str):
        raise ProfileError(f"{key}: must be text")
    value = value.strip()
    if not value:
        if default is not None:
            return default
        raise ProfileError(f"{key}: required")
    if len(value) > max_len:
        raise ProfileError(f"{key}: too long")
    if pattern is not None and not pattern.fullmatch(value):
        raise ProfileError(f"{key}: invalid format")
    return value


def _choice(doc: dict[str, Any], key: str, allowed: tuple[str, ...], default: str | None = None) -> str:
    value = doc.get(key, default)
    if value not in allowed:
        raise ProfileError(f"{key}: must be one of {', '.join(allowed)}")
    return str(value)


def _bool(doc: dict[str, Any], key: str, default: bool) -> bool:
    value = doc.get(key, default)
    if not isinstance(value, bool):
        raise ProfileError(f"{key}: must be true or false")
    return value


def _unique(names: list[str], where: str) -> None:
    if len(set(names)) != len(names):
        raise ProfileError(f"{where}: names must be unique")


# ----- bundles: one profile holds several services; each service has its own endpoint, settings and methods -----

_BUNDLE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
METHOD_KEYS = (
    "title", "operation", "namespace", "soap_version", "soap_action", "auth",
    "run_settings", "columns", "body", "result",
)


def runtime_id(bundle_id: str, service_index: int, method_index: int) -> str:
    """The id a method has while the application runs: bundle, service position and method position."""
    return f"{bundle_id}-s{service_index}-m{method_index}"


def normalize_endpoint(url: Any) -> str:
    return str(url or "").strip().rstrip("/")


def expand_bundle(data: object) -> list[tuple[str, int, int, ServiceProfile]]:
    """Validate a bundle and return (runtime id, service index, method index, profile) for every method."""
    doc = _mapping(data, "bundle")
    bundle_id = _text(doc, "id", _BUNDLE_ID)
    entries: list[tuple[str, int, int, ServiceProfile]] = []
    for service_index, raw_service in enumerate(_items(doc, "services")):
        where_service = f"services[{service_index}]"
        service = _mapping(raw_service, where_service)
        name = _text(service, "name", default="", max_len=100)
        endpoint = _text(service, "endpoint", default="", max_len=2000)
        if endpoint and not endpoint.lower().startswith(("http://", "https://")):
            raise ProfileError(f"{where_service}.endpoint: must start with http:// or https://")
        credentials = _mapping(service.get("credentials", {}), f"{where_service}.credentials")
        for method_index, raw_method in enumerate(_items(service, "methods", required=False)):
            where = f"{where_service}.methods[{method_index}]"
            method = _mapping(raw_method, where)
            flat = {key: method[key] for key in METHOD_KEYS if key in method}
            flat.update({
                "id": runtime_id(bundle_id, service_index, method_index),
                "service": name or bundle_id,
                "endpoint": endpoint,
                "transport": service.get("transport", {}),
                "headers": service.get("headers", []),
                "credentials": {
                    **_mapping(method.get("credentials", {}), f"{where}.credentials"),
                    "username": credentials.get("username", ""),
                    "password": credentials.get("password", ""),
                },
            })
            try:
                profile = parse_profile(flat)
            except ProfileError as error:
                raise ProfileError(f"{where}: {error}") from error
            entries.append((flat["id"], service_index, method_index, profile))
    return entries


def method_from_profile(profile: ServiceProfile) -> dict[str, Any]:
    """The method part of a flat profile, as stored inside a bundle."""
    return _as_plain({
        "title": profile.title,
        "operation": profile.operation,
        "namespace": profile.namespace,
        "soap_version": profile.soap_version,
        "soap_action": profile.soap_action,
        "auth": asdict(profile.auth),
        "credentials": {
            "username_label": profile.credentials.username_label,
            "password_label": profile.credentials.password_label,
        },
        "run_settings": [asdict(item) for item in profile.run_settings],
        "columns": [asdict(item) for item in profile.columns],
        "body": [asdict(item) for item in profile.body],
        "result": asdict(profile.result),
    })


def flat_to_bundle(data: object) -> dict[str, Any]:
    """Convert a single-method (flat) profile into a bundle with one service and one method."""
    profile = parse_profile(data)
    service = {
        "name": profile.service,
        "endpoint": profile.endpoint,
        "transport": asdict(profile.transport),
        "credentials": {"username": profile.credentials.username, "password": profile.credentials.password},
        "headers": [asdict(header) for header in profile.headers],
        "methods": [method_from_profile(profile)],
    }
    return _as_plain({"id": profile.id, "title": profile.title or profile.operation, "services": [service]})


def is_bundle(data: object) -> bool:
    return isinstance(data, dict) and "services" in data


def locate_method(bundle: dict[str, Any], endpoint: Any, operation: str) -> tuple[int, int] | None:
    key = normalize_endpoint(endpoint)
    for service_index, service in enumerate(bundle.get("services", [])):
        if normalize_endpoint(service.get("endpoint")) != key:
            continue
        for method_index, method in enumerate(service.get("methods", [])):
            if method.get("operation") == operation:
                return service_index, method_index
    return None


def attach_method(bundle: dict[str, Any], service: dict[str, Any], method: dict[str, Any]) -> dict[str, Any]:
    """Put a method under the service with the same endpoint (creating the service if needed).

    The service settings (name, endpoint, transport, credentials, headers) are refreshed from the page;
    a method with the same operation is replaced, otherwise it is added.
    """
    result = copy.deepcopy(bundle)
    key = normalize_endpoint(service.get("endpoint"))
    target = next(
        (item for item in result["services"] if normalize_endpoint(item.get("endpoint")) == key),
        None,
    )
    if target is None:
        target = {"methods": []}
        result["services"].append(target)
    target.update({name: service[name] for name in ("name", "endpoint", "transport", "credentials", "headers") if name in service})
    methods = target.setdefault("methods", [])
    for index, existing in enumerate(methods):
        if existing.get("operation") == method.get("operation"):
            methods[index] = method
            break
    else:
        methods.append(method)
    return result

