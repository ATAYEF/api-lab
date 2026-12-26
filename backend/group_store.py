"""Custom groups for the sidebar: a name chosen by the user, with references to saved methods.

A group stores only (endpoint, operation) pairs. The connection settings, passwords and latest inputs stay with
the saved service, so one method can appear in several groups and a group never holds a password.
The file is data\\groups.json (in the data folder next to the program), in the same plain-text form as the saved services.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from backend.json_file import JsonFileStore

logger = logging.getLogger(__name__)

MAX_GROUPS = 100
MAX_ITEMS_PER_GROUP = 200
MAX_NAME_LENGTH = 100
MAX_OPERATION_LENGTH = 200


class GroupError(ValueError):
    """A request that cannot be stored; the code is shown to the user through messages.py."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class GroupStore(JsonFileStore):
    def groups(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def save(self, group_id: str, name: str, items: object) -> list[dict[str, Any]]:
        """Create a group (empty id) or replace the name and the methods of an existing one.

        Raises GroupError when the input is not acceptable; nothing is written in that case.
        """
        clean_name = " ".join(name.split())[:MAX_NAME_LENGTH]
        if not clean_name:
            raise GroupError("group_name_required")
        clean_items = _clean_items(items)
        with self._lock:
            entries = self._read()
            if group_id:
                record = next((item for item in entries if item["id"] == group_id), None)
                if record is None:
                    raise GroupError("group_not_found")
            else:
                if len(entries) >= MAX_GROUPS:
                    raise GroupError("group_limit")
                record = {"id": uuid.uuid4().hex, "name": "", "items": []}
                entries.insert(0, record)
            record["name"] = clean_name
            record["items"] = clean_items
            self._save(entries)
            return entries

    def delete(self, group_id: str) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._read()
            remaining = [item for item in entries if item["id"] != group_id]
            if len(remaining) == len(entries):
                raise GroupError("group_not_found")
            self._save(remaining)
            return remaining

    def move_method(self, endpoint: str, operation: str, new_endpoint: str, new_operation: str) -> None:
        """A method that was moved to another service keeps its place in the groups under its new address."""
        with self._lock:
            entries = self._read()
            changed = False
            for group in entries:
                for item in group["items"]:
                    if item["endpoint"] == endpoint and item["operation"] == operation:
                        item["endpoint"], item["operation"] = new_endpoint, new_operation
                        changed = True
            if changed:
                self._save(entries)

    # ----- internals -----

    def _read(self) -> list[dict[str, Any]]:
        raw = self._load_json()
        if not isinstance(raw, list):
            return []
        entries = []
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("name"), str):
                item["items"] = _stored_items(item.get("items"))
                entries.append(item)
        return entries

    def _save(self, entries: list[dict[str, Any]]) -> None:
        """Raises OSError when the file cannot be written, so the caller can tell the user the group was not kept."""
        self._write_json(entries)



def _clean_items(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        raise GroupError("group_invalid_items")
    if len(raw) > MAX_ITEMS_PER_GROUP:
        raise GroupError("group_limit")
    items: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise GroupError("group_invalid_items")
        endpoint = str(entry.get("endpoint") or "").strip()
        operation = str(entry.get("operation") or "").strip()
        if not endpoint.lower().startswith(("http://", "https://")) or not operation:
            raise GroupError("group_invalid_items")
        if len(operation) > MAX_OPERATION_LENGTH or len(endpoint) > 2000:
            raise GroupError("group_invalid_items")
        if (endpoint, operation) in seen:
            continue  # the same method twice in one group is shown once
        seen.add((endpoint, operation))
        items.append({"endpoint": endpoint, "operation": operation})
    return items


def _stored_items(raw: object) -> list[dict[str, str]]:
    """Keep only well-formed references from the file; anything else is dropped rather than shown."""
    if not isinstance(raw, list):
        return []
    return [
        {"endpoint": item["endpoint"], "operation": item["operation"]}
        for item in raw
        if isinstance(item, dict) and isinstance(item.get("endpoint"), str) and isinstance(item.get("operation"), str)
    ]
