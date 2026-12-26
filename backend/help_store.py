"""Saved help texts: the Persian service title and descriptions, the Persian input names, and the response structure.

The file is data\\help.json (in the data folder next to the program), in plain text like the other saved files. It holds no passwords,
no call data, and no input values. The response structure is kept so the help can be made after a restart,
when the WSDL is no longer in memory.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from backend.json_file import JsonFileStore

logger = logging.getLogger(__name__)


def _key(endpoint: str, operation: str) -> str:
    return json.dumps([endpoint, operation], ensure_ascii=False)


_EMPTY_METHOD: dict[str, Any] = {"inputs": {}, "outputs": {}, "codes": [], "tree": None}


class HelpStore(JsonFileStore):
    def service_help(self, endpoint: str) -> dict[str, str]:
        with self._lock:
            entry = self._read()["services"].get(endpoint, {})
        return {"title": entry.get("title", ""), "description": entry.get("description", "")}

    def method_help(self, endpoint: str, operation: str) -> dict[str, Any]:
        with self._lock:
            entry = self._read()["methods"].get(_key(endpoint, operation))
        return {**_EMPTY_METHOD, **(entry or {})}

    def save(
        self,
        endpoint: str,
        operation: str,
        service: dict[str, str],
        method: dict[str, Any],
        tree: list[dict[str, Any]] | None,
    ) -> None:
        """tree=None keeps the structure already stored; a new structure replaces it."""
        with self._lock:
            data = self._read()
            data["services"][endpoint] = {"title": service["title"], "description": service["description"]}
            previous = data["methods"].get(_key(endpoint, operation), {})
            data["methods"][_key(endpoint, operation)] = {
                "inputs": method["inputs"],
                "outputs": method["outputs"],
                "codes": method["codes"],
                "tree": tree if tree is not None else previous.get("tree"),
            }
            self._save(data)

    def save_service(self, endpoint: str, service: dict[str, str]) -> None:
        """The Persian service title and description alone (an import may carry them without any method help)."""
        with self._lock:
            data = self._read()
            data["services"][endpoint] = {"title": service["title"], "description": service["description"]}
            self._save(data)

    def set_input_label(self, endpoint: str, operation: str, name: str, label: str) -> None:
        """Changes only the Persian name of one input: its description, its required choice and the rest stay.
        An empty label removes the name; an input left with nothing is dropped from the saved help."""
        with self._lock:
            data = self._read()
            key = _key(endpoint, operation)
            entry = {**_EMPTY_METHOD, **data["methods"].get(key, {})}
            inputs = {item_name: dict(item) for item_name, item in entry["inputs"].items()}
            item = inputs.get(name, {})
            if label:
                item["label"] = label
            else:
                item.pop("label", None)
            if item:
                inputs[name] = item
            else:
                inputs.pop(name, None)
            data["methods"][key] = {**entry, "inputs": inputs}
            self._save(data)

    # ----- internals -----

    def _read(self) -> dict[str, Any]:
        raw = self._load_json()
        if not isinstance(raw, dict):
            return {"services": {}, "methods": {}}
        services = raw.get("services") if isinstance(raw.get("services"), dict) else {}
        methods = raw.get("methods") if isinstance(raw.get("methods"), dict) else {}
        return {"services": services, "methods": methods}

    def _save(self, data: dict[str, Any]) -> None:
        """Raises OSError when the file cannot be written, so the caller can tell the user nothing was kept."""
        self._write_json(data)

