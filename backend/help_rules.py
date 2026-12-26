"""Pure rules for the method help document: what it shows, how types read in Persian, what a saved help may hold.

No file, network, or UI access happens here. The Word layout is in help_docx.py; the saved texts are in help_store.py.
"""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any

from backend.profile_rules import ServiceProfile
from backend.wsdl_rules import OutputNode

MAX_TEXT = 2000
MAX_LABEL = 200
MAX_CODE = 50
MAX_CODE_MESSAGE = 500
MAX_CODES = 100
MAX_OUTPUT_ENTRIES = 2000
MAX_NODES = 2000  # a stored response structure larger than this is not kept

_INTEGER_TYPES = frozenset({
    "int", "integer", "long", "short", "byte", "decimal", "double", "float",
    "unsignedInt", "unsignedLong", "unsignedShort", "unsignedByte",
})
_DATE_TYPES = frozenset({"dateTime", "date", "time"})


class HelpError(ValueError):
    """A help request that cannot be used; the code is shown to the user through messages.py."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


# ----- types -----

def simple_type_label(xsd_type: str) -> str:
    if xsd_type in _INTEGER_TYPES:
        return "عددی"
    if xsd_type == "boolean":
        return "بولین"
    if xsd_type in _DATE_TYPES:
        return "تاریخ/زمان"
    return "رشته‌ای"


def output_type_label(node: OutputNode) -> str:
    """Persian type of a response element, in the words the sample uses (object, list, object/list)."""
    if node.complex:
        if node.array or any(child.array for child in node.children):
            return "ابجکت/لیست"
        return "ابجکت"
    if node.array:
        return "لیست " + simple_type_label(node.xsd_type)
    return simple_type_label(node.xsd_type)


def input_type_label(column_type: str) -> str:
    return "عددی" if column_type == "positive_integer" else "رشته‌ای"


def setting_type_label(setting_type: str) -> str:
    return "عددی" if setting_type == "integer" else "رشته‌ای"


# ----- saved texts -----

def clean_help(raw: object) -> dict[str, Any]:
    """Validate and normalize the help texts sent by the page. Raises HelpError on a wrong shape."""
    if not isinstance(raw, dict):
        raise HelpError("help_invalid", "payload")
    service = raw.get("service", {})
    if not isinstance(service, dict):
        raise HelpError("help_invalid", "service")
    inputs = raw.get("inputs", {})
    if not isinstance(inputs, dict):
        raise HelpError("help_invalid", "inputs")
    outputs = raw.get("outputs", {})
    if not isinstance(outputs, dict) or len(outputs) > MAX_OUTPUT_ENTRIES:
        raise HelpError("help_invalid", "outputs")
    codes = raw.get("codes", [])
    if not isinstance(codes, list) or len(codes) > MAX_CODES:
        raise HelpError("help_invalid", "codes")

    clean_inputs: dict[str, dict[str, Any]] = {}
    for name, item in inputs.items():
        if not isinstance(name, str) or not isinstance(item, dict):
            raise HelpError("help_invalid", "inputs")
        entry: dict[str, Any] = {
            "label": _text(item.get("label"), MAX_LABEL),
            "description": _text(item.get("description"), MAX_TEXT, single_line=False),
        }
        if isinstance(item.get("required"), bool):  # the user's own choice; without it the WSDL or the profile decides
            entry["required"] = item["required"]
        clean_inputs[name] = entry

    clean_outputs: dict[str, str] = {}
    for path, description in outputs.items():
        if not isinstance(path, str):
            raise HelpError("help_invalid", "outputs")
        text = _text(description, MAX_TEXT, single_line=False)
        if text:
            clean_outputs[path] = text

    clean_codes: list[dict[str, str]] = []
    for item in codes:
        if not isinstance(item, dict):
            raise HelpError("help_invalid", "codes")
        code = _text(item.get("code"), MAX_CODE)
        if not code:
            continue  # a row without a code is ignored
        clean_codes.append({"code": code, "message": _text(item.get("message"), MAX_CODE_MESSAGE)})

    return {
        "service": {
            "title": _text(service.get("title"), MAX_LABEL),
            "description": _text(service.get("description"), MAX_TEXT, single_line=False),
        },
        "inputs": clean_inputs,
        "outputs": clean_outputs,
        "codes": clean_codes,
    }


def clean_label(raw: object) -> str:
    """The Persian name of one input, as typed in the parameter table. Raises HelpError when it is not text."""
    return _text(raw, MAX_LABEL)


def _text(value: object, limit: int, single_line: bool = True) -> str:
    """Labels and codes are one line; descriptions keep their line breaks."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise HelpError("help_invalid", "text")
    if single_line:
        return " ".join(value.split())[:limit]
    return value.strip()[:limit]


# ----- response structure as plain data (for the help store) -----

def tree_to_dicts(nodes: tuple[OutputNode, ...]) -> list[dict[str, Any]]:
    return [_node_to_dict(node) for node in nodes]


def tree_from_dicts(data: object) -> tuple[OutputNode, ...]:
    """Read a stored structure. Anything unexpected raises HelpError; the caller then treats it as missing."""
    if not isinstance(data, list):
        raise HelpError("help_invalid", "tree")
    counter = [0]
    return tuple(_node_from_dict(item, 0, counter) for item in data)


def _node_to_dict(node: OutputNode) -> dict[str, Any]:
    return {
        "name": node.name,
        "type": node.xsd_type,
        "complex": node.complex,
        "array": node.array,
        "children": [_node_to_dict(child) for child in node.children],
    }


def _node_from_dict(item: object, depth: int, counter: list[int]) -> OutputNode:
    counter[0] += 1
    if counter[0] > MAX_NODES or depth > 12 or not isinstance(item, dict):
        raise HelpError("help_invalid", "tree")
    name, xsd_type = item.get("name"), item.get("type")
    complex_flag, array_flag = item.get("complex"), item.get("array")
    children = item.get("children", [])
    if (not isinstance(name, str) or not name or not isinstance(xsd_type, str)
            or not isinstance(complex_flag, bool) or not isinstance(array_flag, bool) or not isinstance(children, list)):
        raise HelpError("help_invalid", "tree")
    return OutputNode(
        name=name,
        xsd_type=xsd_type,
        complex=complex_flag,
        array=array_flag,
        children=tuple(_node_from_dict(child, depth + 1, counter) for child in children),
    )


# ----- the document model -----

def tree_with_sample(nodes: tuple[OutputNode, ...], payload: str) -> tuple[OutputNode, ...]:
    """Adds the fields a real response (JSON) has and the WSDL structure does not. Nothing is removed."""
    try:
        sample = json.loads(payload.lstrip("\ufeff"))
    except ValueError:
        return nodes
    if not isinstance(sample, dict):
        return nodes
    budget = [MAX_NODES - len(output_entries(nodes))]

    def merge(current: tuple[OutputNode, ...], values: list[dict], depth: int) -> tuple[OutputNode, ...]:
        by_name = {node.name: node for node in current}
        names = list(by_name)
        for value in values:
            for name in value:
                if name and not name.startswith(("@", "#")) and name not in names:
                    names.append(name)
        merged = []
        for name in names:
            found = [value[name] for value in values if name in value]
            node = by_name.get(name)
            if node is None:
                if budget[0] <= 0:
                    continue
                budget[0] -= 1
            items = [item for entry in found for item in (entry if isinstance(entry, list) else [entry])]
            objects = [item for item in items if isinstance(item, dict)]
            is_list = any(isinstance(entry, list) for entry in found)
            children = node.children if node else ()
            if objects and depth < 10:
                children = merge(children, objects, depth + 1)
            if node is None:
                first = next((item for item in items if item is not None), "")
                kind = ("boolean" if isinstance(first, bool) else "int" if isinstance(first, int)
                        else "decimal" if isinstance(first, float) else "string")
                node = OutputNode(name=name, xsd_type=kind, complex=bool(objects), array=is_list, children=children)
            else:
                node = replace(node, complex=node.complex or bool(objects),
                               array=node.array or is_list, children=children)
            merged.append(node)
        return tuple(merged)

    return merge(nodes, [sample], 0)


def output_entries(nodes: tuple[OutputNode, ...]) -> list[dict[str, Any]]:
    """Every response element in order, with its path ('Root/Result/Field') used as the key of its description."""
    entries: list[dict[str, Any]] = []

    def walk(node: OutputNode, parent_path: str, depth: int) -> None:
        path = f"{parent_path}/{node.name}" if parent_path else node.name
        entries.append({"path": path, "name": node.name, "type": output_type_label(node), "depth": depth})
        for child in node.children:
            walk(child, path, depth + 1)

    for node in nodes:
        walk(node, "", 0)
    return entries


def structure_lines(nodes: tuple[OutputNode, ...]) -> list[str]:
    """The response as a tree of text lines, like the sample's 'ساختار خروجی'."""
    lines: list[str] = []

    def walk(node: OutputNode, prefix: str, connector: str, child_prefix: str) -> None:
        lines.append(f"{prefix}{connector}{node.name}")
        for index, child in enumerate(node.children):
            last = index == len(node.children) - 1
            walk(child, child_prefix, "└── " if last else "├── ", child_prefix + ("    " if last else "│   "))

    for node in nodes:
        walk(node, "", "", "")
    return lines


def output_sections(nodes: tuple[OutputNode, ...]) -> list[dict[str, Any]]:
    """One table per element that has children: its children with their types and descriptions key."""
    sections: list[dict[str, Any]] = []

    def walk(node: OutputNode, parent_path: str, depth: int) -> None:
        path = f"{parent_path}/{node.name}" if parent_path else node.name
        if node.children:
            if depth == 0:
                title = "عنصر ریشه پاسخ"
            elif depth == 1:
                title = "اطلاعات کلاس اصلی"
            elif node.array:
                title = "لیست اطلاعات درخواست شده"
            else:
                title = "اطلاعات"
            sections.append({
                "title": f"{title} {node.name}",
                "rows": [
                    {"name": child.name, "type": output_type_label(child), "path": f"{path}/{child.name}"}
                    for child in node.children
                ],
            })
        for child in node.children:
            walk(child, path, depth + 1)

    for node in nodes:
        walk(node, "", 0)
    return sections


def fields_from_profile(profile: ServiceProfile) -> list[dict[str, Any]]:
    """Inputs of a saved profile: its columns, then its run settings (with their Persian labels).

    A column named 'request.ActivityType' belongs to the object 'request': the object is listed first, as a row
    without inputs of its own, and the column below it, indented."""
    fields: list[dict[str, Any]] = []
    listed: set[str] = set()
    for column in profile.columns:
        parts = column.name.split(".")
        for depth in range(1, len(parts)):
            ancestor = ".".join(parts[:depth])
            if ancestor not in listed:
                listed.add(ancestor)
                fields.append({"name": ancestor, "type": "ابجکت", "required": False, "label": "",
                               "parent": True, "depth": depth - 1})
        listed.add(column.name)
        fields.append({"name": column.name, "type": input_type_label(column.type), "required": column.required,
                       "label": "", "parent": False, "depth": len(parts) - 1})
    fields += [
        {"name": setting.name, "type": setting_type_label(setting.type), "required": False, "label": setting.label,
         "parent": False, "depth": 0}
        for setting in profile.run_settings
    ]
    return fields


def fields_from_wsdl(operation: Any) -> list[dict[str, Any]]:
    """Inputs of an operation read from the WSDL: the element names, their types and whether they are required.

    The fields inside an object are listed under it, with the same dotted names as the profile columns."""
    rows: list[dict[str, Any]] = []

    def add(field: Any, prefix: str, depth: int) -> None:
        name = f"{prefix}.{field.name}" if prefix else field.name
        if field.complex:
            rows.append({"name": name, "type": "ابجکت", "required": field.required, "label": "",
                         "parent": True, "depth": depth})
            for child in field.children:
                add(child, name, depth + 1)
        else:
            rows.append({"name": name, "type": simple_type_label(field.xsd_type), "required": field.required,
                         "label": "", "parent": False, "depth": depth})

    for field in operation.fields:
        add(field, "", 0)
    return rows


def fields_from_names(names: list[str]) -> list[dict[str, Any]]:
    """Inputs known only by name (a saved method's values, or names the user has labelled before)."""
    return [{"name": name, "type": "رشته‌ای", "required": False, "label": ""} for name in names]


def build_document(
    profile: ServiceProfile,
    service: dict[str, str],
    method: dict[str, Any],
    tree: tuple[OutputNode, ...] | None,
) -> dict[str, Any]:
    """The document of a saved profile (the inputs come from its columns and run settings)."""
    return build_document_from_fields(
        endpoint=profile.endpoint,
        operation=profile.operation,
        title=service.get("title") or profile.service or profile.title,
        fields=fields_from_profile(profile),
        service=service,
        method=method,
        tree=tree,
        default_code=profile.result.success_value,
    )


def build_document_from_fields(
    *,
    endpoint: str,
    operation: str,
    title: str,
    fields: list[dict[str, Any]],
    service: dict[str, str],
    method: dict[str, Any],
    tree: tuple[OutputNode, ...] | None,
    default_code: str,
) -> dict[str, Any]:
    """Everything the Word file shows, as plain data. method holds 'inputs', 'outputs' and 'codes' from the store."""
    saved_inputs = method.get("inputs", {})
    input_rows = []
    for field in fields:
        saved = saved_inputs.get(field["name"], {})
        input_rows.append({
            "name": field["name"],
            "label": saved.get("label") or field.get("label", ""),
            "type": field["type"],
            "required": bool(saved["required"]) if "required" in saved else bool(field.get("required")),
            "description": saved.get("description", ""),
            "parent": bool(field.get("parent")),
            "depth": int(field.get("depth", 0)),
        })
    saved_codes = method.get("codes", [])
    codes = saved_codes if saved_codes else (
        [{"code": default_code, "message": "اجرای موفق"}] if default_code else []
    )
    outputs = method.get("outputs", {})
    nodes = tree or ()
    return {
        "heading": f"راهنمای سرویس {service.get('title') or title}",
        "endpoint": endpoint,
        "operation": operation,
        "service_description": service.get("description", ""),
        "inputs": input_rows,
        "tree_missing": tree is None,
        "structure": structure_lines(nodes),
        "sections": [
            {
                "title": section["title"],
                "rows": [
                    {"name": row["name"], "type": row["type"], "description": outputs.get(row["path"], "")}
                    for row in section["rows"]
                ],
            }
            for section in output_sections(nodes)
        ],
        "codes": codes,
    }
