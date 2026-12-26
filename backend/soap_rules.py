"""Pure SOAP rules: envelope, request and auth headers, WS-Security, and response interpretation. No I/O."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from typing import Any
from datetime import datetime, timezone
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from backend.models import ServiceAnswer
from backend.profile_rules import Auth, ResultSpec, ServiceProfile
from backend.xml_names import local_name

_ENVELOPE_NS = {
    "1.1": "http://schemas.xmlsoap.org/soap/envelope/",
    "1.2": "http://www.w3.org/2003/05/soap-envelope",
}
_WSSE_NS = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
_WSU_NS = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
_PASSWORD_TEXT = (
    "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText"
)
_PASSWORD_DIGEST = (
    "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest"
)
_NONCE_ENCODING = (
    "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary"
)
_AUTO_CODE_NAMES = ("ResultCode", "ErrorCode")
_AUTO_MESSAGE_NAMES = ("ResultMessage", "ErrorDesc")
_TRACKED_TAGS = frozenset({"faultstring", "Text", "Fault", *_AUTO_CODE_NAMES, *_AUTO_MESSAGE_NAMES})


_SECRET_HEADER_NAMES = frozenset({"authorization", "proxy-authorization", "cookie"})
_PASSWORD_ELEMENT = re.compile(r"(<(?:[\w.-]+:)?Password\b[^>]*>)([^<]*)(</(?:[\w.-]+:)?Password>)")


def describe_request(url: str, headers: dict[str, str], envelope: str) -> str:
    """The request as it was sent: the URL, the headers, and the envelope. Passwords and credentials are masked."""
    lines = [f"POST {url}"]
    for name, value in headers.items():
        shown = "•••" if name.lower() in _SECRET_HEADER_NAMES and value else value
        lines.append(f"{name}: {shown}")
    masked = _PASSWORD_ELEMENT.sub(lambda match: match.group(1) + ("•••" if match.group(2) else "") + match.group(3),
                                   envelope)
    return "\n".join(lines) + "\n\n" + masked


def build_envelope(
    profile: ServiceProfile,
    body_values: list[tuple[str, Any]],
    username: str,
    password: str,
    *,
    created: datetime | None = None,
    nonce: bytes | None = None,
) -> str:
    """Element names are validated by the profile rules; values are XML-escaped here.

    A value of None renders a null element (<tns:X xsi:nil="true"/>); an empty string renders an empty element
    (<tns:X/>); any other string renders its escaped text.
    """
    env_ns = _ENVELOPE_NS[profile.soap_version]
    operation = profile.operation
    body = _render_body(body_values)
    header = _security_header(profile.auth, username, password, created, nonce, profile.soap_version)
    return (
        f'<soapenv:Envelope xmlns:soapenv="{env_ns}" xmlns:tns="{_attribute(profile.namespace)}" xmlns:xsi="{_XSI_NS}">'
        f"<soapenv:Header>{header}</soapenv:Header>"
        f"<soapenv:Body><tns:{operation}>{body}</tns:{operation}></soapenv:Body>"
        "</soapenv:Envelope>"
    )


def request_headers(profile: ServiceProfile) -> dict[str, str]:
    """SOAP 1.1 uses SOAPAction; SOAP 1.2 carries the action inside Content-Type."""
    if profile.soap_version == "1.2":
        return {"Content-Type": f'application/soap+xml; charset=utf-8; action="{profile.action}"'}
    return {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{profile.action}"'}


_HEADER_TOKEN = re.compile(r"[A-Za-z0-9-]{1,64}")
_RESERVED_REQUEST_HEADERS = frozenset(
    {"host", "content-type", "content-length", "soapaction", "authorization", "transfer-encoding"}
)


def custom_headers(values: dict[str, str]) -> dict[str, str]:
    """Validate header names and values supplied by the user. Raises ValueError for anything unsafe."""
    checked: dict[str, str] = {}
    for name, value in values.items():
        if not _HEADER_TOKEN.fullmatch(name) or name.lower() in _RESERVED_REQUEST_HEADERS:
            raise ValueError(f"invalid header name: {name}")
        if any(ord(char) < 32 for char in value):
            raise ValueError(f"header value contains control characters: {name}")
        checked[name] = value
    return checked


def auth_headers(auth: Auth, username: str, password: str) -> dict[str, str]:
    """HTTP-level credentials. Raises ValueError when a header value would break the request."""
    if auth.type == "http_basic":
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {token}"}
    if auth.type == "custom_header":
        if any(ord(char) < 32 for char in password):
            raise ValueError("header value contains control characters")
        return {auth.header_name: password}
    return {}


def parse_response(xml_text: str, result: ResultSpec) -> ServiceAnswer:
    try:
        root = ElementTree.fromstring(xml_text.encode("utf-8"))
    except ElementTree.ParseError:
        return ServiceAnswer(readable=False, code="", message="", detail="", fault="")

    wanted = {name for name in (result.code_element, result.message_element, result.detail_element) if name}
    wanted |= _TRACKED_TAGS
    seen: set[str] = set()
    found: dict[str, str] = {}
    for element in root.iter():
        name = local_name(str(element.tag))
        seen.add(name)
        if name in wanted and name not in found:
            found[name] = (element.text or "").strip()

    is_fault = "Fault" in seen
    fault = (found.get("faultstring") or found.get("Text") or "SOAP fault") if is_fault else ""
    payload = _payload_text(root)

    if is_fault:
        readable = True
    elif result.code_element:
        readable = result.code_element in found
    else:
        readable = local_name(str(root.tag)) == "Envelope"

    code_names = (result.code_element,) if result.code_element else _AUTO_CODE_NAMES
    message_names = (result.message_element,) if result.message_element else _AUTO_MESSAGE_NAMES
    code = next((found[name] for name in code_names if name in found), "")
    message = next((found[name] for name in message_names if name in found), "")

    return ServiceAnswer(
        readable=readable,
        code=code,
        message=message,
        detail=found.get(result.detail_element, "") if result.detail_element else "",
        fault=fault,
        payload=payload,
    )


def is_success(answer: ServiceAnswer, result: ResultSpec, http_status: int) -> bool:
    """With a code element, the business code decides (HTTP 200 alone is not enough).
    Without one, success means a 2xx response with no SOAP fault."""
    if not answer.readable or answer.fault:
        return False
    if result.code_element:
        return answer.code == result.success_value
    return 200 <= http_status < 300


_XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"


def qualified(name: str, namespace: str | None) -> str:
    """An element name that carries its own namespace: '{namespace}name'. None keeps the plain name, which is written
    in the namespace of the service; an empty namespace writes the element without any namespace."""
    return name if namespace is None else f"{{{namespace}}}{name}"


def _tag(name: str, counter: list[int]) -> tuple[str, str]:
    """(tag, attributes) for an element name. A name with its own namespace gets a prefix that is declared on it, so
    the request is valid whatever namespaces the data types of the service use."""
    if not name.startswith("{"):
        return f"tns:{name}", ""
    namespace, _, local = name[1:].partition("}")
    if namespace == "":
        return local, ' xmlns=""'
    counter[0] += 1
    prefix = f"ns{counter[0]}"
    return f"{prefix}:{local}", f' xmlns:{prefix}="{_attribute(namespace)}"'


def _element(name: str, value: str | None, counter: list[int]) -> str:
    tag, declare = _tag(name, counter)
    if value is None:
        return f'<{tag}{declare} xsi:nil="true"/>'
    if value == "":
        return f"<{tag}{declare}/>"
    return f"<{tag}{declare}>{escape(value)}</{tag}>"


def _render_body(values: list[tuple[str, Any]], counter: list[int] | None = None) -> str:
    """A list value is a complex element: its children are written inside it."""
    counter = counter if counter is not None else [0]
    parts: list[str] = []
    for name, value in values:
        if isinstance(value, list):
            tag, declare = _tag(name, counter)
            parts.append(f"<{tag}{declare}>{_render_body(value, counter)}</{tag}>")
        else:
            parts.append(_element(name, value, counter))
    return "".join(parts)


def _security_header(
    auth: Auth,
    username: str,
    password: str,
    created: datetime | None,
    nonce: bytes | None,
    soap_version: str,
) -> str:
    if auth.type != "ws_security":
        return ""
    must_understand = "1" if soap_version == "1.1" else "true"
    if auth.password_type == "digest":
        nonce_bytes = nonce if nonce is not None else secrets.token_bytes(16)
        created_text = _utc_timestamp(created or datetime.now(timezone.utc))
        digest = hashlib.sha1(nonce_bytes + created_text.encode("utf-8") + password.encode("utf-8")).digest()
        token = (
            f"<wsse:Username>{escape(username)}</wsse:Username>"
            f'<wsse:Password Type="{_PASSWORD_DIGEST}">{base64.b64encode(digest).decode("ascii")}</wsse:Password>'
            f'<wsse:Nonce EncodingType="{_NONCE_ENCODING}">{base64.b64encode(nonce_bytes).decode("ascii")}</wsse:Nonce>'
            f"<wsu:Created>{created_text}</wsu:Created>"
        )
    else:
        token = (
            f"<wsse:Username>{escape(username)}</wsse:Username>"
            f'<wsse:Password Type="{_PASSWORD_TEXT}">{escape(password)}</wsse:Password>'
        )
    return (
        f'<wsse:Security xmlns:wsse="{_WSSE_NS}" xmlns:wsu="{_WSU_NS}" '
        f'soapenv:mustUnderstand="{must_understand}">'
        f"<wsse:UsernameToken>{token}</wsse:UsernameToken>"
        "</wsse:Security>"
    )


def _utc_timestamp(moment: datetime) -> str:
    moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def _attribute(value: str) -> str:
    return escape(value, {'"': "&quot;"})


_PAYLOAD_MAX_CHARS = 200_000


def _payload_text(root: ElementTree.Element) -> str:
    """The Body content as JSON. Elements that repeat become lists; nested elements become objects."""
    body = next((node for node in root.iter() if local_name(str(node.tag)) == "Body"), root)
    text = json.dumps(_group(list(body)), ensure_ascii=False, indent=2)
    if len(text) > _PAYLOAD_MAX_CHARS:
        text = json.dumps(
            {"truncated": True, "preview": text[:_PAYLOAD_MAX_CHARS]},
            ensure_ascii=False,
            indent=2,
        )
    return text


def _plain(element: ElementTree.Element):
    children = list(element)
    if not children:
        return (element.text or "").strip()
    return _group(children)


def _group(children: list[ElementTree.Element]) -> dict:
    values: dict[str, list] = {}
    for child in children:
        values.setdefault(local_name(str(child.tag)), []).append(_plain(child))
    return {name: (items[0] if len(items) == 1 else items) for name, items in values.items()}

