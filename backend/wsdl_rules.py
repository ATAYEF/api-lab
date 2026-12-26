"""Pure WSDL rules: read the service, its operations, SOAP version, and input fields from a WSDL document.

No network or file access happens here. The input is the WSDL text; the output is plain data.
Supports document/literal wrappers (the usual ASMX layout) and simple rpc-style parts.
"""

from __future__ import annotations

import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from xml.etree import ElementTree
from backend.xml_names import local_name

WSDL_NS = "http://schemas.xmlsoap.org/wsdl/"
SOAP11_NS = "http://schemas.xmlsoap.org/wsdl/soap/"
SOAP12_NS = "http://schemas.xmlsoap.org/wsdl/soap12/"
XSD_NS = "http://www.w3.org/2001/XMLSchema"

_BUILTIN_TYPES = frozenset({
    "string", "int", "integer", "long", "short", "byte", "decimal", "double", "float",
    "boolean", "dateTime", "date", "time", "base64Binary", "hexBinary", "guid",
    "unsignedInt", "unsignedLong", "unsignedShort", "unsignedByte", "anyURI", "duration",
})


_MAX_TREE_DEPTH = 8  # deeper nesting is not shown; the help document would not be readable


class WsdlError(ValueError):
    """The document is not a usable WSDL. The message is a short English reason."""


_MAX_INPUT_DEPTH = 2  # fields inside a complex input, and the fields inside those

@dataclass(frozen=True)
class DiscoveredField:
    name: str
    xsd_type: str
    complex: bool
    array: bool
    required: bool = True  # minOccurs != 0 in the WSDL
    children: tuple["DiscoveredField", ...] = ()  # the fields inside a complex field, up to two levels down
    namespace: str | None = None  # the namespace the element is written in; "" none; None unknown (the service namespace)


@dataclass(frozen=True)
class OutputNode:
    """One element of a response, with the elements nested under it (the structure the help document shows)."""
    name: str
    xsd_type: str
    complex: bool
    array: bool
    children: tuple["OutputNode", ...] = ()


@dataclass(frozen=True)
class DiscoveredOperation:
    name: str
    soap_action: str
    namespace: str
    soap_version: str
    fields: tuple[DiscoveredField, ...]
    output_names: tuple[str, ...] = ()  # every element name in the output message, nested ones included
    output_tree: tuple[OutputNode, ...] = ()  # the response structure, root element first


@dataclass(frozen=True)
class DiscoveredService:
    name: str
    target_namespace: str
    endpoint: str
    operations: tuple[DiscoveredOperation, ...]  # one entry per operation name (the first binding wins)
    all_operations: tuple[DiscoveredOperation, ...] = ()  # every binding: the same name may appear for SOAP 1.1 and 1.2
    schema_notes: tuple[str, ...] = ()  # the schema files the WSDL imports that could not be read, and why


_MAX_EXTERNAL_SCHEMAS = 10  # schemas read from xs:import / xs:include; more than this is not followed


def parse_wsdl(xml_text: str, base_url: str = "", fetch_schema: Callable[[str], str] | None = None) -> DiscoveredService:
    """Read a WSDL. Types defined in other XSD files are read too when fetch_schema is given: only files on the
    same host as base_url are followed, and a file that cannot be read is skipped."""
    try:
        root = ElementTree.fromstring(xml_text.encode("utf-8"))
    except ElementTree.ParseError as error:
        raise WsdlError("the document is not valid XML") from error
    if local_name(root.tag) != "definitions":
        raise WsdlError("the root element must be definitions")

    target = root.get("targetNamespace", "")
    schema = _Schema(root)
    notes: list[str] = []
    if fetch_schema is not None and base_url:
        notes = _load_external_schemas(root, schema, base_url, fetch_schema)
    messages = {node.get("name", ""): node for node in root.findall(_q(WSDL_NS, "message"))}
    port_types = {node.get("name", ""): node for node in root.findall(_q(WSDL_NS, "portType"))}

    service = root.find(_q(WSDL_NS, "service"))
    service_name = service.get("name", "") if service is not None else ""
    endpoint = _endpoint(service)

    operations: list[DiscoveredOperation] = []
    all_operations: list[DiscoveredOperation] = []
    seen_pairs: set[tuple[str, str]] = set()
    for binding in root.findall(_q(WSDL_NS, "binding")):
        version = _soap_version(binding)
        if version is None:
            continue
        port_type = port_types.get(local_name(binding.get("type", "")))
        if port_type is None:
            continue
        for operation in binding.findall(_q(WSDL_NS, "operation")):
            name = operation.get("name", "")
            if not name or (name, version) in seen_pairs:
                continue
            port_operation = _port_operation(port_type, name)
            if port_operation is None:
                continue
            seen_pairs.add((name, version))
            input_node = port_operation.find(_q(WSDL_NS, "input"))
            message_name = local_name(input_node.get("message", "")) if input_node is not None else ""
            output_node = port_operation.find(_q(WSDL_NS, "output"))
            output_name = local_name(output_node.get("message", "")) if output_node is not None else ""
            entry = (
                DiscoveredOperation(
                    name=name,
                    soap_action=_soap_action(operation),
                    namespace=target,
                    soap_version=version,
                    fields=_message_fields(messages.get(message_name), schema),
                    output_names=_message_names(messages.get(output_name), schema),
                    output_tree=_message_tree(messages.get(output_name), schema),
                )
            )
            all_operations.append(entry)
            if name not in {item.name for item in operations}:
                operations.append(entry)

    if not operations:
        raise WsdlError("no SOAP operations were found")
    return DiscoveredService(
        name=service_name,
        target_namespace=target,
        endpoint=endpoint,
        operations=tuple(operations),
        all_operations=tuple(all_operations),
        schema_notes=tuple(notes),
    )


def _soap_version(binding: ElementTree.Element) -> str | None:
    for child in binding:
        if child.tag == _q(SOAP11_NS, "binding"):
            return "1.1"
        if child.tag == _q(SOAP12_NS, "binding"):
            return "1.2"
    return None


def _soap_action(operation: ElementTree.Element) -> str:
    for child in operation:
        if local_name(child.tag) == "operation" and child.tag in (_q(SOAP11_NS, "operation"), _q(SOAP12_NS, "operation")):
            return child.get("soapAction", "")
    return ""


def _endpoint(service: ElementTree.Element | None) -> str:
    if service is None:
        return ""
    for port in service.findall(_q(WSDL_NS, "port")):
        for child in port:
            if child.tag in (_q(SOAP11_NS, "address"), _q(SOAP12_NS, "address")):
                return child.get("location", "")
    return ""


def _port_operation(port_type: ElementTree.Element, name: str) -> ElementTree.Element | None:
    for operation in port_type.findall(_q(WSDL_NS, "operation")):
        if operation.get("name") == name:
            return operation
    return None


def _message_names(message: ElementTree.Element | None, schema: "_Schema") -> tuple[str, ...]:
    if message is None:
        return ()
    parts = message.findall(_q(WSDL_NS, "part"))
    if parts and all(part.get("element") for part in parts):
        element = schema.elements.get(local_name(parts[0].get("element", "")))
        return schema.descendant_names(element) if element is not None else ()
    return tuple(part.get("name", "") for part in parts if part.get("name"))


def _message_tree(message: ElementTree.Element | None, schema: "_Schema") -> tuple[OutputNode, ...]:
    if message is None:
        return ()
    parts = message.findall(_q(WSDL_NS, "part"))
    if parts and all(part.get("element") for part in parts):
        element = schema.elements.get(local_name(parts[0].get("element", "")))
        root = schema.output_node(element) if element is not None else None
        return (root,) if root is not None else ()
    # rpc style: each part is a direct output value
    nodes = []
    for part in parts:
        if not part.get("name"):
            continue
        type_name = local_name(part.get("type", ""))
        nodes.append(OutputNode(
            name=part.get("name", ""),
            xsd_type=type_name or "anyType",
            complex=not _is_simple_type(type_name, schema),
            array=False,
        ))
    return tuple(nodes)


def _message_fields(message: ElementTree.Element | None, schema: "_Schema") -> tuple[DiscoveredField, ...]:
    if message is None:
        return ()
    parts = message.findall(_q(WSDL_NS, "part"))
    if parts and all(part.get("element") for part in parts):
        element = schema.elements.get(local_name(parts[0].get("element", "")))
        return schema.particles(element) if element is not None else ()
    # rpc style: each part is a direct input parameter
    return tuple(
        DiscoveredField(
            name=part.get("name", ""),
            xsd_type=local_name(part.get("type", "")),
            complex=not _is_simple_type(local_name(part.get("type", "")), schema),
            array=False,
        )
        for part in parts
        if part.get("name")
    )


def _load_external_schemas(
    root: ElementTree.Element,
    schema: "_Schema",
    base_url: str,
    fetch_schema: Callable[[str], str],
) -> list[str]:
    """Follow xs:import and xs:include to other XSD files on the same host, up to a few levels deep.
    Returns a note for every file that was not read."""
    notes: list[str] = []
    base = urllib.parse.urlsplit(base_url)
    types = root.find(_q(WSDL_NS, "types"))
    if types is None:
        return notes
    pending: list[tuple[ElementTree.Element, str]] = [(node, base_url) for node in types.findall(_q(XSD_NS, "schema"))]
    loaded: set[str] = set()
    while pending and len(loaded) < _MAX_EXTERNAL_SCHEMAS:
        node, node_base = pending.pop(0)
        for reference in node:
            if reference.tag not in (_q(XSD_NS, "import"), _q(XSD_NS, "include")):
                continue
            location = reference.get("schemaLocation", "")
            if not location:
                continue
            url = urllib.parse.urljoin(node_base, location)
            parts = urllib.parse.urlsplit(url)
            if url in loaded:
                continue
            if (parts.scheme, parts.netloc) != (base.scheme, base.netloc):
                notes.append(f"{location}: روی میزبان دیگری است و خوانده نشد")
                continue
            loaded.add(url)
            if len(loaded) > _MAX_EXTERNAL_SCHEMAS:
                notes.append(f"{location}: بیش از حد مجاز فایل وارد شده؛ خوانده نشد")
                break
            try:
                external = ElementTree.fromstring(fetch_schema(url).encode("utf-8"))
            except Exception as error:  # an optional part: the WSDL is still usable without it
                notes.append(f"{location}: خوانده نشد ({error})")
                continue
            if external.tag != _q(XSD_NS, "schema"):
                notes.append(f"{location}: فایل XSD معتبر نیست")
                continue
            inherited = node.get("targetNamespace", "") if reference.tag == _q(XSD_NS, "include") else ""
            schema.index_schema(external, overwrite=False, inherit_target=inherited)
            pending.append((external, url))
    return notes


class _Schema:
    """Index of global elements, complex types, and simple types from every embedded XSD schema."""

    def __init__(self, root: ElementTree.Element) -> None:
        self.elements: dict[str, ElementTree.Element] = {}
        self.complex_types: dict[str, ElementTree.Element] = {}
        self.simple_types: set[str] = set()
        self._info: dict[int, tuple[str, bool]] = {}  # node -> (target namespace, local elements are qualified)
        self._roots: list[ElementTree.Element] = []  # keeps the nodes of `_info` alive
        types = root.find(_q(WSDL_NS, "types"))
        if types is None:
            return
        for schema in types.findall(_q(XSD_NS, "schema")):
            self.index_schema(schema)

    def index_schema(self, schema: ElementTree.Element, overwrite: bool = True, inherit_target: str = "") -> None:
        """Add the global declarations of one XSD schema. Without overwrite, a name already known is kept
        (a file read through an import never replaces a declaration of the WSDL itself)."""
        target = schema.get("targetNamespace") or inherit_target  # a file included without a namespace takes the includer's
        qualified = schema.get("elementFormDefault", "unqualified") == "qualified"
        self._roots.append(schema)
        for inner in schema.iter():
            self._info[id(inner)] = (target, qualified)
        for node in schema:
            name = node.get("name", "")
            if not name:
                continue
            if node.tag == _q(XSD_NS, "element"):
                if overwrite or name not in self.elements:
                    self.elements[name] = node
            elif node.tag == _q(XSD_NS, "complexType"):
                if overwrite or name not in self.complex_types:
                    self.complex_types[name] = node
            elif node.tag == _q(XSD_NS, "simpleType"):
                self.simple_types.add(name)

    def namespace_of(self, node: ElementTree.Element) -> str | None:
        """The namespace an element is written in: a reference or a global element takes the namespace of its schema,
        a local element only when the schema (or the element itself) says it is qualified."""
        reference = node.get("ref")
        if reference:
            subject = self.elements.get(local_name(reference))
            info = self._info.get(id(subject)) if subject is not None else None
            return info[0] if info else None
        info = self._info.get(id(node))
        if info is None:
            return None
        target, qualified = info
        if node.get("form"):
            qualified = node.get("form") == "qualified"
        if self.elements.get(node.get("name", "")) is node:
            return target
        return target if qualified else ""

    def particles(self, element: ElementTree.Element) -> tuple[DiscoveredField, ...]:
        """The child fields of a global element, following inline or named complex types."""
        inline = element.find(_q(XSD_NS, "complexType"))
        if inline is not None:
            return self._fields_of(inline)
        type_name = local_name(element.get("type", ""))
        named = self.complex_types.get(type_name)
        return self._fields_of(named) if named is not None else ()

    def _fields_of(self, complex_type: ElementTree.Element, depth: int = 0) -> tuple[DiscoveredField, ...]:
        fields: list[DiscoveredField] = []
        for child in _element_children(complex_type, self):
            field = self._field(child, depth)
            if field is not None:
                fields.append(field)
        return tuple(fields)

    def descendant_names(self, element: ElementTree.Element, depth: int = 0) -> tuple[str, ...]:
        """Names of all elements below a global element, following named complex types (depth-limited)."""
        if depth > 6:
            return ()
        complex_node = element.find(_q(XSD_NS, "complexType"))
        if complex_node is None:
            complex_node = self.complex_types.get(local_name(element.get("type", "")))
        if complex_node is None:
            return ()
        names: list[str] = []
        for child in _element_children(complex_node, self):
            name = child.get("name") or local_name(child.get("ref", ""))
            if name:
                names.append(name)
                names.extend(self.descendant_names(child, depth + 1))
        return tuple(names)

    def output_node(self, node: ElementTree.Element, depth: int = 0) -> OutputNode | None:
        """The element with its nested elements. A ref is followed to its global declaration; depth is limited."""
        own_name = node.get("name") or local_name(node.get("ref", ""))
        subject = self.elements.get(local_name(node.get("ref", ""))) if node.get("ref") else None
        typed = self._field(subject if subject is not None else node)
        if not own_name or typed is None:
            return None
        children: list[OutputNode] = []
        if typed.complex and depth < _MAX_TREE_DEPTH:
            source = subject if subject is not None else node
            complex_node = source.find(_q(XSD_NS, "complexType"))
            if complex_node is None:
                complex_node = self.complex_types.get(local_name(source.get("type", "")))
            if complex_node is not None:
                for child in _element_children(complex_node, self):
                    if child.get("name") or child.get("ref"):
                        built = self.output_node(child, depth + 1)
                        if built is not None:
                            children.append(built)
        return OutputNode(
            name=own_name,
            xsd_type=typed.xsd_type,
            complex=typed.complex,
            array=typed.array,
            children=tuple(children),
        )

    def _field(self, node: ElementTree.Element, depth: int = 0) -> DiscoveredField | None:
        name = node.get("name") or local_name(node.get("ref", ""))
        if not name:
            return None
        # an element that refers to a global one takes its type from there
        subject = self.elements.get(local_name(node.get("ref", ""))) if node.get("ref") else None
        typed = subject if subject is not None else node
        type_name = local_name(typed.get("type", ""))
        if typed.find(_q(XSD_NS, "complexType")) is not None:
            is_complex = True
        elif not type_name:
            is_complex = False
        else:
            is_complex = not _is_simple_type(type_name, self)
        max_occurs = node.get("maxOccurs", "1")
        is_array = max_occurs == "unbounded" or (max_occurs.isdigit() and int(max_occurs) > 1)
        is_required = node.get("minOccurs", "1") != "0"
        children: tuple[DiscoveredField, ...] = ()
        if is_complex and depth < _MAX_INPUT_DEPTH:
            complex_node = typed.find(_q(XSD_NS, "complexType"))
            if complex_node is None:
                complex_node = self.complex_types.get(type_name)
            if complex_node is not None:
                children = self._fields_of(complex_node, depth + 1)
        return DiscoveredField(
            name=name,
            xsd_type=type_name or "anyType",
            complex=is_complex,
            array=is_array,
            required=is_required,
            children=children,
            namespace=self.namespace_of(node),
        )


def _element_children(node: ElementTree.Element, schema: "_Schema", seen: frozenset[int] = frozenset()):
    """Element declarations inside a complex type, looking through sequence, all, and choice groups.
    A type that extends another one (complexContent/extension) has the base type's elements first."""
    for child in node:
        if child.tag in (_q(XSD_NS, "sequence"), _q(XSD_NS, "all"), _q(XSD_NS, "choice")):
            yield from _element_children(child, schema, seen)
        elif child.tag == _q(XSD_NS, "element"):
            yield child
        elif child.tag == _q(XSD_NS, "complexContent"):
            for derivation in child:
                if derivation.tag == _q(XSD_NS, "extension"):
                    base = schema.complex_types.get(local_name(derivation.get("base", "")))
                    if base is not None and base is not node and id(base) not in seen:
                        yield from _element_children(base, schema, seen | {id(node)})
                    yield from _element_children(derivation, schema, seen)
                elif derivation.tag == _q(XSD_NS, "restriction"):
                    yield from _element_children(derivation, schema, seen)


def _is_simple_type(type_name: str, schema: _Schema) -> bool:
    return type_name in _BUILTIN_TYPES or type_name in schema.simple_types


def _q(namespace: str, tag: str) -> str:
    return f"{{{namespace}}}{tag}"

