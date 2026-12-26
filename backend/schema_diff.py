"""What a service's WSDL describes, kept as a small snapshot, and the difference between two snapshots.

A snapshot is {method: {"inputs": {path: shape}, "outputs": {path: shape}}}. A path is the dotted name of a field
("request.ActivityType"); a shape is its type, with "[]" after it for an array and "?" for an optional input.
The snapshot is stored with the service, so "به‌روزرسانی سرویس" can say what changed since the last read, also after
the program was closed and opened again. No network and no file here: the rules only.
"""

from __future__ import annotations

from typing import Any

from backend.wsdl_rules import DiscoveredField, DiscoveredService, OutputNode


def snapshot(service: DiscoveredService) -> dict[str, dict[str, dict[str, str]]]:
    """The inputs and outputs of every method of a service, in the order of the WSDL."""
    return {
        operation.name: {
            "inputs": _input_paths(operation.fields, ""),
            "outputs": _output_paths(operation.output_tree, ""),
        }
        for operation in service.operations
    }


def _input_paths(fields: tuple[DiscoveredField, ...], prefix: str) -> dict[str, str]:
    paths: dict[str, str] = {}
    for field in fields:
        path = f"{prefix}{field.name}"
        paths[path] = f"{field.xsd_type}{'[]' if field.array else ''}{'' if field.required else '?'}"
        paths.update(_input_paths(field.children, f"{path}."))
    return paths


def _output_paths(nodes: tuple[OutputNode, ...], prefix: str) -> dict[str, str]:
    paths: dict[str, str] = {}
    for node in nodes:
        path = f"{prefix}{node.name}"
        paths[path] = f"{node.xsd_type}{'[]' if node.array else ''}"
        paths.update(_output_paths(node.children, f"{path}."))
    return paths


def is_snapshot(value: object) -> bool:
    """True for something compare() can read. A stored value that was damaged or edited by hand is not one."""
    return isinstance(value, dict) and all(
        isinstance(name, str) and isinstance(parts, dict) for name, parts in value.items()
    )


def compare(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """What changed from the old snapshot to the new one.

    added / removed: the methods the service has now and had not, and the ones it had and has not.
    changed: for each method present in both, the inputs and the outputs that were added, removed or given another
    shape; a method whose inputs and outputs are the same is not listed.
    """
    changed = []
    for name, parts in new.items():
        if name not in old:
            continue
        inputs = _compare_paths(old[name].get("inputs"), parts.get("inputs"))
        outputs = _compare_paths(old[name].get("outputs"), parts.get("outputs"))
        if inputs or outputs:
            changed.append({"operation": name, "inputs": inputs, "outputs": outputs})
    return {
        "added": [name for name in new if name not in old],
        "removed": [name for name in old if name not in new],
        "changed": changed,
    }


def _compare_paths(old: object, new: object) -> dict[str, list] | None:
    """None when nothing differs, so a method with the same inputs shows no empty part."""
    before = old if isinstance(old, dict) else {}
    after = new if isinstance(new, dict) else {}
    added = [path for path in after if path not in before]
    removed = [path for path in before if path not in after]
    retyped = [
        {"path": path, "from": before[path], "to": shape}
        for path, shape in after.items()
        if path in before and before[path] != shape
    ]
    if not (added or removed or retyped):
        return None
    return {"added": added, "removed": removed, "changed": retyped}


def has_changes(report: dict[str, Any]) -> bool:
    return bool(report["added"] or report["removed"] or report["changed"])
