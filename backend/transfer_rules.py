"""Pure rules for export and import: the export file format, its checks, and the reading of SoapUI project files.

Nothing here touches the stores or the network. The web layer collects the data and writes it; this module decides
what a file must look like and what can be read from it.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from typing import Any

from backend.xml_names import local_name

# the identifier of export files; kept unchanged so files exported before the rename still import
FORMAT = "API testing tool"
VERSION = 1
SECRET_WARNING = "این فایل رمزهای ذخیره‌شده، هدرهای محرمانه و نام‌کاربری/رمز پروفایل‌ها را دارد. آن را محرمانه نگه دارید."


class TransferError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


# ----- the application's export file -----

def check_app_document(document: object) -> None:
    """Raises TransferError when the document is not an export of this application in a version it can read."""
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise TransferError("import_not_app")
    if document.get("version") != VERSION:
        raise TransferError("import_version", str(document.get("version")))
    for key in ("bundles", "services"):
        if not isinstance(document.get(key, []), list):
            raise TransferError("import_invalid", key)
    for service in document.get("services", []):
        if not isinstance(service, dict) or not str(service.get("endpoint") or "").strip():
            raise TransferError("import_invalid", "service endpoint")
        if not isinstance(service.get("methods", []), list):
            raise TransferError("import_invalid", "methods")
        for method in service.get("methods", []):
            if not isinstance(method, dict) or not str(method.get("operation") or "").strip():
                raise TransferError("import_invalid", "method operation")


def filter_bundle(bundle: dict[str, Any], endpoint_key: str, operation: str | None) -> dict[str, Any] | None:
    """The part of a profile bundle that belongs to one service (and to one method when operation is given)."""
    from backend.profile_rules import normalize_endpoint

    services = []
    for service in bundle.get("services", []):
        if normalize_endpoint(service.get("endpoint")) != endpoint_key:
            continue
        methods = [
            method for method in service.get("methods", [])
            if operation is None or method.get("operation") == operation
        ]
        if methods:
            services.append({**service, "methods": methods})
    if not services:
        return None
    return {"id": bundle.get("id", ""), "title": bundle.get("title", ""), "services": services}


# ----- SoapUI project files -----

@dataclass(frozen=True)
class SoapUiOperation:
    endpoint: str
    definition: str
    operation: str
    sample: dict[str, str] = field(default_factory=dict, compare=False)
    soap_version: str = field(default="", compare=False)  # '1.1' or '1.2', from the interface's binding
    auth_basic: bool = field(default=False, compare=False)  # the request's authentication is HTTP Basic
    username: str = field(default="", compare=False, repr=False)
    password: str = field(default="", compare=False, repr=False)


@dataclass(frozen=True)
class SoapUiRestOperation:
    endpoint: str
    verb: str
    path: str
    name: str
    body: str = field(default="", compare=False, repr=False)
    username: str = field(default="", compare=False, repr=False)
    password: str = field(default="", compare=False, repr=False)
    media_type: str = "application/json"


@dataclass(frozen=True)
class SoapUiProject:
    name: str
    operations: tuple[SoapUiOperation, ...]
    warnings: tuple[str, ...] = ()
    rest_operations: tuple[SoapUiRestOperation, ...] = ()


SOAP_ENDPOINT_MARKER = "11endpoint"  # the SOAP 1.1 endpoint of a service in SoapUI, e.g. ...HttpsSoap11Endpoint


def is_imported_endpoint(endpoint: str) -> bool:
    """Only the https address of the SOAP 1.1 endpoint is imported from a SoapUI project."""
    text = endpoint.strip().lower()
    return text.startswith("https://") and SOAP_ENDPOINT_MARKER in text


def select_soap_operations(operations: tuple[SoapUiOperation, ...]) -> tuple[tuple[SoapUiOperation, ...], int]:
    """The operations whose endpoint is https and SOAP 1.1, and how many were left out."""
    kept = tuple(item for item in operations if is_imported_endpoint(item.endpoint))
    return kept, len(operations) - len(kept)


def parse_soapui_project(text: str) -> SoapUiProject:
    """Reads a SoapUI project: each interface's WSDL, each operation, its endpoint and the values of its first request.

    The value of a request is the text of its leaf elements (the placeholder '?' is an empty value).
    Namespaces are ignored: only local element names are used.
    """
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise TransferError("import_invalid", "DOCTYPE is not allowed")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise TransferError("import_invalid", str(error)) from error
    if local_name(root.tag) != "soapui-project":
        raise TransferError("import_not_soapui")

    operations: list[SoapUiOperation] = []
    rest_operations: list[SoapUiRestOperation] = []
    warnings: list[str] = []
    for interface in root.iter():
        if local_name(interface.tag) != "interface":
            continue
        if _is_rest(interface):
            rest_operations.extend(_rest_operations(interface))
            continue
        if not interface.get("definition"):
            continue
        definition = interface.get("definition", "")
        fallback = _text_of_first(interface, "endpoint") or definition.split("?")[0]
        soap_version = _soap_version_of(interface.get("soapVersion", ""))
        for operation in [child for child in interface if local_name(child.tag) == "operation"]:
            name = operation.get("name", "")
            if not name:
                continue
            call = next((child for child in operation if local_name(child.tag) == "call"), None)
            endpoint = (_text_of_first(call, "endpoint") if call is not None else "") or fallback
            request_text = _text_of_first(call, "request") if call is not None else ""
            if not request_text:
                warnings.append(f"{name}: درخواست نمونه‌ای در فایل نیست")
            sample = envelope_values(request_text) if request_text else {}
            auth_basic, username, password = _basic_credentials(call)
            operations.append(SoapUiOperation(
                endpoint=endpoint,
                definition=definition,
                operation=name,
                sample=sample,
                soap_version=soap_version,
                auth_basic=auth_basic,
                username=username,
                password=password,
            ))
    return SoapUiProject(
        name=root.get("name", "") or "پروژه‌ی SoapUI",
        operations=tuple(operations),
        warnings=tuple(warnings),
        rest_operations=tuple(rest_operations),
    )


def _basic_credentials(call: ElementTree.Element | None) -> tuple[bool, str, str]:
    """The HTTP Basic user and password of a request. Only an authentication type that says Basic counts: a user
    name with 'No Authorization' is sent in the body, not as HTTP authentication."""
    if call is None:
        return False, "", ""
    credentials = next((item for item in call.iter() if local_name(item.tag) == "credentials"), None)
    if credentials is None:
        return False, "", ""
    auth_type = _text_of_first(credentials, "authType")
    if "basic" not in auth_type.lower():
        return False, "", ""
    return True, _text_of_first(credentials, "username"), _raw_text_of_first(credentials, "password")


def _soap_version_of(value: str) -> str:
    """SoapUI writes the version as '1_1' or '1_2'; the WSDL reader uses '1.1' and '1.2'."""
    return {"1_1": "1.1", "1_2": "1.2"}.get(value.strip(), "")


def _is_rest(interface: ElementTree.Element) -> bool:
    if interface.get("type", "") == "rest":
        return True
    return any(key.endswith("}type") and value.endswith("RestService") for key, value in interface.attrib.items())


def _rest_operations(interface: ElementTree.Element) -> list[SoapUiRestOperation]:
    """Every method of every resource: its verb, path, endpoint, body, Basic credentials and media type."""
    base = _text_of_first(interface, "endpoint")
    found: list[SoapUiRestOperation] = []
    for resource in interface.iter():
        if local_name(resource.tag) != "resource":
            continue
        path = resource.get("path", "")
        for method in [child for child in resource if local_name(child.tag) == "method"]:
            verb = (method.get("method") or "GET").upper()
            request = next((child for child in method if local_name(child.tag) == "request"), None)
            endpoint = (_text_of_first(request, "endpoint") if request is not None else "") or base
            # SoapUI keeps the body in a nested request element; an empty one means no body
            body_element = next((child for child in request if local_name(child.tag) == "request"), None) if request is not None else None
            body_source = body_element if body_element is not None else request
            body = ((body_source.text or "") if body_source is not None else "").strip()
            username = password = ""
            media_type = "application/json"
            if request is not None:
                media_type = request.get("mediaType") or media_type
                credentials = next((item for item in request.iter() if local_name(item.tag) == "credentials"), None)
                if credentials is not None:
                    username = _text_of_first(credentials, "username")
                    password = _raw_text_of_first(credentials, "password")  # a password's spaces are kept
            found.append(SoapUiRestOperation(
                endpoint=endpoint,
                verb=verb,
                path=path,
                name=method.get("name", "") or f"{verb} {path}",
                body=body,
                username=username,
                password=password,
                media_type=media_type,
            ))
    return found


def envelope_values(xml_text: str) -> dict[str, str]:
    """Leaf values of the operation element inside a SOAP envelope, keyed by local element name (first occurrence)."""
    try:
        root = ElementTree.fromstring(xml_text.strip())
    except ElementTree.ParseError:
        return {}
    body = next((element for element in root.iter() if local_name(element.tag) == "Body"), None)
    if body is None:
        return {}
    wrapper = next(iter(body), None)
    if wrapper is None:
        return {}
    values: dict[str, str] = {}
    for leaf in wrapper.iter():
        if leaf is wrapper or len(leaf):
            continue
        name = local_name(leaf.tag)
        if name in values:
            continue
        text = (leaf.text or "").strip()
        values[name] = "" if text == "?" else text
    return values


def _raw_text_of_first(parent: ElementTree.Element | None, name: str) -> str:
    if parent is None:
        return ""
    for element in parent.iter():
        if local_name(element.tag) == name:
            return element.text or ""
    return ""


def _text_of_first(parent: ElementTree.Element | None, name: str) -> str:
    if parent is None:
        return ""
    for element in parent.iter():
        if local_name(element.tag) == name and (element.text or "").strip():
            return (element.text or "").strip()
    return ""
