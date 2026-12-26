"""Pure rules that turn a discovered WSDL operation and a few constant values into a profile document.

Roles are derived from the WSDL instead of being chosen field by field:
- user name and password fields take the credentials from the connection section;
- a field with a constant value always sends that value;
- complex fields are not sent;
- every other field is a value the user provides (manual form or Excel column).
Required-ness comes from the WSDL. The response rules come from the output message when it contains an ErrorCode.
The result is always checked by profile_rules.parse_profile before it is used.
"""

from __future__ import annotations

from typing import Any

from backend.wsdl_rules import DiscoveredField, DiscoveredOperation

_INTEGER_TYPES = frozenset({
    "int", "integer", "long", "short", "byte",
    "unsignedInt", "unsignedLong", "unsignedShort", "unsignedByte",
})


def auto_role(field: DiscoveredField) -> str:
    """Always '': user name and password fields are ordinary parameters, set in the parameter table
    as constants or entered for each run. They are no longer taken from the settings section."""
    return ""


def column_type(field: DiscoveredField) -> str:
    if "national" in field.name.lower():
        return "national_code"
    if field.xsd_type in _INTEGER_TYPES:
        return "positive_integer"
    return "text"


def leaf_paths(field: DiscoveredField) -> list[tuple[DiscoveredField, tuple[DiscoveredField, ...]]]:
    """The simple fields inside a complex field, with the complex fields between them (outermost first)."""
    leaves: list[tuple[DiscoveredField, tuple[DiscoveredField, ...]]] = []
    for child in field.children:
        if child.complex:
            leaves.extend((leaf, (child,) + chain) for leaf, chain in leaf_paths(child))
        else:
            leaves.append((child, ()))
    return leaves


def _own_namespace(field: DiscoveredField, service_namespace: str) -> str | None:
    """None when the element is written in the namespace of the service (the usual case): it needs no mark."""
    return None if field.namespace in (None, service_namespace) else field.namespace


def _child_rows(field: DiscoveredField, prefix: str, depth: int) -> list[dict[str, Any]]:
    """Every field inside a complex field, in order, with the column name it has in the form and the Excel file."""
    rows: list[dict[str, Any]] = []
    for child in field.children:
        name = f"{prefix}.{child.name}"
        rows.append({
            "name": name,
            "element": child.name,
            "xsd_type": child.xsd_type,
            "complex": child.complex,
            "array": child.array,
            "required": child.required,
            "depth": depth,
        })
        if child.complex:
            rows.extend(_child_rows(child, name, depth + 1))
    return rows


def suggest_fields(operation: DiscoveredOperation) -> list[dict[str, Any]]:
    """What the UI needs to show the field table. A complex field lists the inputs it takes from the form or Excel."""
    fields: list[dict[str, Any]] = []
    for field in operation.fields:
        entry: dict[str, Any] = {
            "element": field.name,
            "xsd_type": field.xsd_type,
            "complex": field.complex,
            "array": field.array,
            "required": field.required,
            "auto_role": auto_role(field),
        }
        if field.complex:
            entry["children"] = _child_rows(field, field.name, 1)
        fields.append(entry)
    return fields


# written in the "fixed value" of a field to send the element empty (<Name></Name>) instead of leaving it out: a service
# may treat an element that is missing (null) differently from one that is empty
EMPTY_MARK = "{{EMPTY}}"
NULL_MARK = "{{NULL}}"  # the same for a nil element: <Name xsi:nil="true"/>
_MARK_ROLES = {EMPTY_MARK: "empty", NULL_MARK: "null"}


def plan_entries(operation: DiscoveredOperation, constants: dict[str, str]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for field in operation.fields:
        role = auto_role(field)
        if role:
            entries.append({"element": field.name, "role": role})
            continue
        value = str(constants.get(field.name, "")).strip()
        if value in _MARK_ROLES and not field.complex:
            entries.append({"element": field.name, "role": _MARK_ROLES[value], "ns": _own_namespace(field, operation.namespace)})
        elif value:
            kind = column_type(field)
            entries.append({
                "element": field.name,
                "role": "constant",
                "value": value,
                "column_type": "text" if field.array else kind,
                "required": field.required,
                "unique": kind == "national_code",
                "ns": _own_namespace(field, operation.namespace),
                "multi": field.array,
            })
        elif field.complex:
            leaves = leaf_paths(field)
            if not leaves:
                entries.append({"element": field.name, "role": "empty"})
            for leaf, chain_fields in leaves:
                chain = tuple(item.name for item in chain_fields)
                parts = (field.name,) + chain
                marks = {
                    "ns": _own_namespace(leaf, operation.namespace),
                    "path_ns": [_own_namespace(item, operation.namespace) for item in (field, *chain_fields)],
                }
                column = ".".join(parts + (leaf.name,))
                fixed = str(constants.get(column, "")).strip()
                if fixed in _MARK_ROLES and not leaf.complex:
                    entries.append({"element": leaf.name, "role": _MARK_ROLES[fixed], "path": "/".join(parts), **marks})
                    continue
                if fixed:
                    # a fixed value inside the object: sent every time in a manual run; an Excel run has it as a column
                    entries.append({
                        "element": leaf.name,
                        "role": "constant",
                        "value": fixed,
                        "path": "/".join(parts),
                        "column_type": "text" if leaf.array else column_type(leaf),
                        "required": leaf.required,
                        "multi": leaf.array,
                        **marks,
                    })
                    continue
                entries.append({
                    "element": leaf.name,
                    "role": "column",
                    "column": column,
                    "path": "/".join(parts),
                    "column_type": "text" if leaf.array else column_type(leaf),
                    "required": leaf.required,
                    "unique": False,
                    "multi": leaf.array,  # a list: several values, one element each
                    **marks,
                })
        else:
            kind = column_type(field)
            entries.append({
                "element": field.name,
                "role": "column",
                "column_type": "text" if field.array else kind,
                "required": field.required,
                "unique": kind == "national_code",
                "ns": _own_namespace(field, operation.namespace),
                "multi": field.array,  # a list at the top level: several values, one element each
            })
    return entries


_CODE_NAMES = ("resultcode", "errorcode")
_MESSAGE_NAMES = ("resultmessage", "errordesc")


def result_rules(operation: DiscoveredOperation) -> dict[str, str]:
    """Success is judged by the result code (ResultCode or ErrorCode, value 0) when the output has one;
    otherwise by HTTP status. The message comes from ResultMessage or ErrorDesc."""
    names = {name.lower(): name for name in operation.output_names}
    code = next((names[candidate] for candidate in _CODE_NAMES if candidate in names), "")
    if not code:
        return {}
    message = next((names[candidate] for candidate in _MESSAGE_NAMES if candidate in names), "")
    return {
        "code_element": code,
        "success_value": "0",
        "message_element": message,
        "detail_element": "",
    }


def _write_marks(item: dict[str, Any], entry: dict[str, Any]) -> None:
    """The namespace marks of an element and of the complex elements around it; absent when all are the service's."""
    if entry.get("ns") is not None:
        item["ns"] = entry["ns"]
    marks = entry.get("path_ns")
    if marks and any(mark is not None for mark in marks):
        item["path_ns"] = list(marks)


def build_method(operation: DiscoveredOperation, constants: dict[str, str], title: str) -> dict[str, Any]:
    """The method part of a draft: everything except the service settings (endpoint, transport, headers, credentials)."""
    from backend.profile_rules import METHOD_KEYS

    document = build_document(
        profile_id="method",
        service="",
        endpoint="",
        operation=operation,
        title=title,
        constants=constants,
    )
    method = {key: document[key] for key in METHOD_KEYS}
    method["credentials"] = {
        "username_label": document["credentials"]["username_label"],
        "password_label": document["credentials"]["password_label"],
    }
    return method


def build_document(
    *,
    profile_id: str,
    service: str,
    endpoint: str,
    operation: DiscoveredOperation,
    title: str,
    constants: dict[str, str],
    transport: dict[str, Any] | None = None,
    headers: list[dict[str, Any]] | None = None,
    service_username: str = "",
    service_password: str = "",
) -> dict[str, Any]:
    """Build a profile document. Body order follows the WSDL order of the fields."""
    columns: list[dict[str, Any]] = []
    body: list[dict[str, Any]] = []
    for entry in plan_entries(operation, constants):
        element = entry["element"]
        role = entry["role"]
        if role == "column":
            name = entry.get("column", element)
            columns.append({
                "name": name,
                "type": entry["column_type"],
                "required": entry["required"],
                "unique": entry["unique"],
            })
            item: dict[str, Any] = {"element": element, "source": "column", "ref": name}
            if entry.get("path"):
                item["path"] = entry["path"]
            if entry.get("multi"):
                item["multi"] = True
            _write_marks(item, entry)
            body.append(item)
        elif role == "constant":
            item = {
                "element": element,
                "source": "constant",
                "value": entry["value"],
                "kind": entry.get("column_type", ""),
                "required": entry.get("required", False),
                "unique": entry.get("unique", False),
                "multi": entry.get("multi", False),
            }
            if entry.get("path"):
                item["path"] = entry["path"]
            _write_marks(item, entry)
            body.append(item)
        else:  # username, password, empty, null
            item = {"element": element, "source": role}
            if entry.get("path"):
                item["path"] = entry["path"]
            _write_marks(item, entry)
            body.append(item)

    return {
        "id": profile_id,
        "service": service,
        "title": title or operation.name,
        "endpoint": endpoint,
        "soap_version": operation.soap_version,
        "namespace": operation.namespace,
        "operation": operation.name,
        "soap_action": operation.soap_action,
        "auth": {"type": "none"},
        "transport": transport or {"type": "none", "username": "", "password": ""},
        "headers": headers or [],
        "credentials": {
            "username_label": "نام کاربری",
            "password_label": "رمز عبور",
            "username": service_username,
            "password": service_password,
        },
        "run_settings": [],
        "columns": columns,
        "body": body,
        "result": result_rules(operation),
    }
