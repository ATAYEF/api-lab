"""Saved services for the sidebar: each service's connection settings and the latest inputs of its methods.

The file is data\\services.json (in the data folder next to the program), in the same plain-text form as the saved profiles.
Test history lives in history.db (see history_store). Here a method keeps only its latest manual values, its latest bulk rows and the run settings needed to repeat a test, and a service keeps
its connection settings (including the connection password) and the name chosen by the user.
Header values typed for a call are stored with the method's run settings, so a scheduled or manual test can repeat the call; they are kept in plain text like the password.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from backend import clock, rest_rules, schema_diff

logger = logging.getLogger(__name__)

MAX_SERVICES = 300
MAX_METHODS_PER_SERVICE = 500
MAX_NAME_LENGTH = 100
MAX_ROWS_PER_METHOD = 2000  # latest bulk file only; longer files keep their first rows


def _merge_settings(stored: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """A call or discovery made with an empty password field must not erase the password already saved."""
    merged = {**stored, **new}
    if not new.get("password") and stored.get("password"):
        merged["password"] = stored["password"]
    return merged


def _holds_kind(record: dict[str, Any], kind: str | None) -> bool:
    """True when the record belongs in the tab of this kind: no kind asked, no saved methods yet, or a method of this kind."""
    methods = record.get("methods", [])
    if kind is None or not methods:
        return True
    return any(method.get("kind", "soap") == kind for method in methods)


class ServiceStoreError(ValueError):
    """A move or delete that cannot be done; the code is a key of messages.py."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def service_key(base_url: str, group: str) -> str:
    """The identity of an imported service.

    Several services (for example the folders of a Postman collection) often sit behind one gateway address.
    The address alone cannot tell them apart, so the group name is added after a '#': it is never sent to the
    server, and the real address of every method stays in its own base_url.
    """
    name = " ".join(str(group or "").split())
    return f"{base_url}#{quote(name, safe='')[:150]}" if name else base_url


def real_address(endpoint: str) -> str:
    """The address of a service without the '#' part that only tells imported services apart."""
    return endpoint.split("#", 1)[0]


def _apply_rest(record: dict[str, Any], operation: str, definition: dict[str, Any], front: bool) -> dict[str, Any]:
    """Create or replace one REST method inside a record. An empty secret keeps the stored one."""
    clean = rest_rules.migrate_legacy(dict(definition))
    method = next((item for item in record["methods"] if item.get("operation") == operation), None)
    if method is None:
        method = {"operation": operation}
        if front:
            record["methods"].insert(0, method)
        else:
            record["methods"].append(method)  # an import keeps the order of the file
    previous_auth = method.get("auth") if isinstance(method.get("auth"), dict) else {}
    for key, value in clean.items():
        if key == "auth":
            continue
        method[key] = value
    auth = dict(clean.get("auth") or {"type": "none"})
    for key in ("password", "token", "header_value"):
        if not auth.get(key) and previous_auth.get(key):
            auth[key] = previous_auth[key]  # an empty secret field keeps what is stored
    method["auth"] = auth
    method["kind"] = "rest"
    method["title"] = clean.get("title") or operation
    # the verb decides whether this method may run from a schedule: GET and HEAD are safe to repeat
    method["read_only"] = str(clean.get("verb") or "GET").upper() in rest_rules.READ_ONLY_VERBS
    return method


def _place(methods: list[dict[str, Any]], index: int, before: str | None) -> int:
    """Where a moved method goes in a list that no longer holds it."""
    if before is not None:
        return next((position for position, item in enumerate(methods) if item.get("operation") == before), len(methods))
    return max(0, min(int(index), len(methods)))


class ServiceStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._cache: list[dict[str, Any]] = []
        self._cache_key: tuple[int, int, int] | None = None

    def services(self, kind: str | None = None) -> list[dict[str, Any]]:
        """The view for the sidebar: no passwords and no bulk rows, only the row count.

        kind filters the methods each service shows: 'rest' for the REST tab, 'soap' for the SOAP tab.
        """
        with self._lock:
            # a service whose saved methods all belong to the other tab is not shown here
            return [self._view(record, kind) for record in self._read_cached() if _holds_kind(record, kind)]

    def remember_discovery(
        self,
        endpoint: str,
        discovered_name: str,
        settings: dict[str, Any],
        schema: dict[str, Any] | None = None,
    ) -> None:
        """schema is the snapshot of the WSDL just read (schema_diff.snapshot); None keeps the one already stored."""
        with self._lock:
            entries = self._read()
            record = self._find_or_add(entries, endpoint)
            record["discovered_name"] = discovered_name
            record["settings"] = _merge_settings(record.get("settings", {}), settings)
            if schema is not None:
                record["schema"] = schema
            self._save(entries)

    def schema(self, endpoint: str) -> dict[str, Any] | None:
        """The snapshot stored by the last fresh read of the WSDL, or None when there is none (or it is damaged)."""
        record = self.record(endpoint)
        stored = record.get("schema") if record else None
        return stored if schema_diff.is_snapshot(stored) else None

    def remember_call(
        self,
        endpoint: str,
        settings: dict[str, Any],
        operation: str,
        title: str,
        profile_id: str,
        mode: str,
        values: dict[str, str] | None = None,
        rows: list[dict[str, Any]] | None = None,
        run: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            entries = self._read()
            record = self._find_or_add(entries, endpoint)
            record["settings"] = _merge_settings(record.get("settings", {}), settings)
            method = next((item for item in record["methods"] if item.get("operation") == operation), None)
            if method is None:
                method = {"operation": operation}
                record["methods"].insert(0, method)
            method.update({"title": title, "profile_id": profile_id})
            if run is not None:
                # the body credentials and run settings are needed to repeat the call in a scheduled test
                previous = method.get("run", {})
                method["run"] = {
                    "username": run.get("username", ""),
                    "password": run.get("password") or previous.get("password", ""),
                    "run_settings": dict(run.get("run_settings", {})),
                    # a header typed with a value replaces the stored one; an empty field keeps what is stored
                    "headers": {
                        **previous.get("headers", {}),
                        **{name: value for name, value in dict(run.get("headers", {})).items() if value},
                    },
                }
            if mode == "manual":
                method["manual"] = {"at": clock.utc_now(), "values": dict(values or {})}
            else:
                kept = (rows or [])[:MAX_ROWS_PER_METHOD]
                method["bulk"] = {"at": clock.utc_now(), "row_count": len(rows or []), "rows": kept,
                                  "rows_truncated": len(rows or []) > MAX_ROWS_PER_METHOD}
            # a new method comes first; a method that is already saved keeps the place the user gave it
            del record["methods"][MAX_METHODS_PER_SERVICE:]
            self._save(entries)

    def set_read_only(self, endpoint: str, operation: str, read_only: bool) -> bool:
        """Only a method that is marked read-only can be used in a scheduled test."""
        with self._lock:
            entries = self._read()
            record = next((item for item in entries if item.get("endpoint") == endpoint), None)
            method = None
            if record is not None:
                method = next((item for item in record["methods"] if item.get("operation") == operation), None)
            if method is None:
                return False
            method["read_only"] = bool(read_only)
            return self._save(entries)

    def rename_method(self, endpoint: str, operation: str, title: str) -> bool:
        """Changes only the name shown for a saved method; the call itself does not change."""
        with self._lock:
            entries = self._read()
            record = next((item for item in entries if item.get("endpoint") == endpoint), None)
            if record is None:
                return False
            method = next((item for item in record.get("methods", []) if item.get("operation") == operation), None)
            if method is None:
                return False
            method["title"] = title
            return self._save(entries)

    def remove_method(self, endpoint: str, operation: str) -> bool:
        """Removes one saved method from its service. The service and the profile files stay."""
        with self._lock:
            entries = self._read()
            record = next((item for item in entries if item.get("endpoint") == endpoint), None)
            if record is None:
                return False
            methods = record.get("methods", [])
            remaining = [method for method in methods if method.get("operation") != operation]
            if len(remaining) == len(methods):
                return False
            record["methods"] = remaining
            return self._save(entries)

    def is_read_only(self, endpoint: str, operation: str) -> bool:
        with self._lock:
            record = next((item for item in self._read_cached() if item.get("endpoint") == endpoint), None)
        if record is None:
            return False
        method = next((item for item in record.get("methods", []) if item.get("operation") == operation), None)
        return bool(method and method.get("read_only"))

    def method_for_tests(self, endpoint: str, operation: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """The saved connection of the service and the saved method (with its inputs and run settings)."""
        with self._lock:
            record = next((item for item in self._read_cached() if item.get("endpoint") == endpoint), None)
            if record is None:
                return None
            method = next((item for item in record.get("methods", []) if item.get("operation") == operation), None)
            if method is None:
                return None
            # a copy of what a test needs, without the bulk rows: the caller may not change the stored data
            needed = {name: copy.deepcopy(value) for name, value in method.items() if name != "bulk"}
        return {**record, "methods": []}, needed

    def remember_rest(
        self,
        endpoint: str,
        operation: str,
        title: str,
        verb: str,
        path: str,
        body: str,
        username: str,
        password: str,
        media_type: str,
    ) -> None:
        """A REST method imported from a SoapUI REST project: stored in the structured form.

        An empty password keeps the one already stored, like the header values of a call.
        """
        definition = rest_rules.migrate_legacy({
            "operation": operation, "title": title, "kind": "rest", "verb": verb, "path": path,
            "body": body, "media_type": media_type,
            "rest_username": username, "rest_password": password,
        })
        self.save_rest(endpoint, operation, definition)

    def save_rest(self, endpoint: str, operation: str, definition: dict[str, Any]) -> bool:
        """Create or replace one saved REST method from a validated definition (rest_rules.normalize_definition).

        An empty secret keeps the stored one, so saving from the editor without retyping a password works.
        """
        with self._lock:
            entries = self._read()
            record = self._find_or_add(entries, endpoint)
            _apply_rest(record, operation, definition, front=True)
            del record["methods"][MAX_METHODS_PER_SERVICE:]
            return self._save(entries)

    def use_path(self, path: Path) -> None:
        """Points the store at another file (the workspace of another profile); the cached list is dropped."""
        with self._lock:
            self._path = path
            self._cache = []
            self._cache_key = None

    def import_rest_methods(self, items: list[dict[str, Any]]) -> dict[str, int]:
        """Saves the REST methods of one imported file with a single write.

        Each item is {endpoint, service_name, operation, definition}. A service that already exists is updated in place
        and keeps its place and its name (a name typed by the user is never replaced); a new service is added above the
        others, and the services and methods of the file keep the order they have in the file. Nothing is dropped
        silently: what did not fit is counted in the result.
        """
        saved = skipped_services = dropped_methods = 0
        with self._lock:
            entries = self._read()
            by_endpoint = {item["endpoint"]: item for item in entries}
            created: list[dict[str, Any]] = []
            for item in items:
                endpoint = item["endpoint"]
                record = by_endpoint.get(endpoint)
                if record is None:
                    if len(entries) + len(created) >= MAX_SERVICES:
                        skipped_services += 1
                        continue
                    record = {"endpoint": endpoint, "discovered_name": "", "name": "", "settings": {}, "methods": []}
                    by_endpoint[endpoint] = record
                    created.append(record)
                if item.get("service_name") and not record.get("name"):
                    record["name"] = " ".join(str(item["service_name"]).split())[:MAX_NAME_LENGTH]
                if len(record["methods"]) >= MAX_METHODS_PER_SERVICE and not any(
                    method.get("operation") == item["operation"] for method in record["methods"]
                ):
                    dropped_methods += 1
                    continue
                _apply_rest(record, item["operation"], item["definition"], front=False)
                saved += 1
            entries[0:0] = created
            written = self._save(entries) if saved else True
        return {"saved": saved if written else 0, "skipped_services": skipped_services,
                "dropped_methods": dropped_methods, "written": int(written)}

    def remove_service(self, endpoint: str) -> bool:
        """Removes a whole service with its saved methods. Profile files, history and help texts stay."""
        with self._lock:
            entries = self._read()
            remaining = [item for item in entries if item.get("endpoint") != endpoint]
            if len(remaining) == len(entries):
                return False
            return self._save(remaining)

    def move_method(self, endpoint: str, operation: str, target_endpoint: str, index: int = 0, before: str | None = None) -> str:
        """Moves a saved method to a place in the list of a service; returns the operation name it has afterwards.

        Inside one service only the order changes. To another service only a REST method can go: a SOAP method
        belongs to the connection settings and the profile of its own service. A REST method that kept a relative
        path takes the address of its old service with it, so the call still goes to the same server.
        The place is the method named in `before` (the method goes in front of it; an empty name or a name that is
        not found means the end), or the index when `before` is None.
        """
        with self._lock:
            entries = self._read()
            source = next((item for item in entries if item.get("endpoint") == endpoint), None)
            target = next((item for item in entries if item.get("endpoint") == target_endpoint), None)
            if source is None or target is None:
                raise ServiceStoreError("service_not_found")
            method = next((item for item in source["methods"] if item.get("operation") == operation), None)
            if method is None:
                raise ServiceStoreError("method_not_saved")
            if source is target:
                source["methods"].remove(method)
                position = _place(source["methods"], index, before)
                source["methods"].insert(position, method)
                if not self._save(entries):
                    raise ServiceStoreError("service_not_saved")
                return operation
            if method.get("kind", "soap") != "rest":
                raise ServiceStoreError("move_soap_other_service")
            if len(target["methods"]) >= MAX_METHODS_PER_SERVICE:
                raise ServiceStoreError("service_full")
            if not str(method.get("path") or "").lower().startswith(("http://", "https://")) and not method.get("base_url"):
                method["base_url"] = real_address(endpoint)
            taken = {item.get("operation") for item in target["methods"]}
            new_operation = operation
            counter = 2
            while new_operation in taken:
                new_operation = f"{operation}_{counter}"
                counter += 1
            source["methods"].remove(method)
            method["operation"] = new_operation
            position = _place(target["methods"], index, before)
            target["methods"].insert(position, method)
            if not self._save(entries):
                raise ServiceStoreError("service_not_saved")
            return new_operation

    def records(self) -> list[dict[str, Any]]:
        """Copies of every stored service record (settings and methods included), for lookups by address."""
        with self._lock:
            return json.loads(json.dumps(self._read()))

    def record(self, endpoint: str) -> dict[str, Any] | None:
        """A copy of the stored record of one service (settings and every saved method), for export."""
        with self._lock:
            found = next((item for item in self._read() if item.get("endpoint") == endpoint), None)
        return json.loads(json.dumps(found)) if found is not None else None

    def rename(self, endpoint: str, name: str) -> bool:
        """An empty name goes back to the name the service has in its WSDL."""
        clean = " ".join(name.split())[:MAX_NAME_LENGTH]
        with self._lock:
            entries = self._read()
            record = self._find_or_add(entries, endpoint)
            record["name"] = clean
            return self._save(entries)

    def clear(self) -> None:
        with self._lock:
            self._save([])

    # ----- internals -----

    def _find_or_add(self, entries: list[dict[str, Any]], endpoint: str) -> dict[str, Any]:
        record = next((item for item in entries if item.get("endpoint") == endpoint), None)
        if record is None:
            record = {"endpoint": endpoint, "discovered_name": "", "name": "", "settings": {}, "methods": []}
            entries.insert(0, record)
            del entries[MAX_SERVICES:]
        else:
            entries.remove(record)
            entries.insert(0, record)
        return record

    def _view(self, record: dict[str, Any], kind: str | None = None) -> dict[str, Any]:
        host = urlsplit(record.get("endpoint", "")).netloc
        name = record.get("name") or record.get("discovered_name") or host or record.get("endpoint", "")
        methods = []
        for method in record.get("methods", []):
            if kind is not None and method.get("kind", "soap") != kind:
                continue
            manual = method.get("manual")
            bulk = method.get("bulk")
            view = {
                "operation": method.get("operation", ""),
                "title": method.get("title") or method.get("operation", ""),
                "read_only": bool(method.get("read_only")),
                "kind": method.get("kind", "soap"),
                "can_test": bool(manual) and bool(method.get("run")),
                "manual_values": manual.get("values") if manual else None,
                "bulk_row_count": bulk.get("row_count") if bulk else None,
                "bulk_at": bulk.get("at") if bulk else None,
            }
            if method.get("kind") == "rest":
                view["verb"] = str(method.get("verb") or "GET").upper()
                view["path"] = str(method.get("path") or "")
                # a saved REST method always carries its full definition, so it is always repeatable
                view["can_test"] = True
            methods.append(view)
        return {
            "endpoint": record.get("endpoint", ""),
            "name": name,
            "custom_name": bool(record.get("name")),
            "settings": record.get("settings", {}),
            "methods": methods,
        }

    def _read_cached(self) -> list[dict[str, Any]]:
        """The stored records, parsed again only when the file itself changed. Read-only callers must not change them."""
        key = self._file_key()
        if key is None:
            return []
        if key != self._cache_key:
            self._cache = self._read()
            self._cache_key = key
        return self._cache

    def _file_key(self) -> tuple[int, int, int] | None:
        try:
            status = self._path.stat()
        except FileNotFoundError:
            return None
        return (status.st_ino, status.st_size, status.st_mtime_ns)

    def _read(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            # An unreadable file is kept aside rather than overwritten.
            try:
                self._path.replace(self._path.with_name("services.damaged.json"))
            except OSError:
                pass
            logger.warning("saved services unreadable; it was moved aside")
            return []
        if not isinstance(raw, list):
            return []
        entries = []
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("endpoint"), str):
                item.setdefault("methods", [])
                item.setdefault("settings", {})
                # a REST method saved by an older version becomes the structured form while it is read;
                # migration is lenient and never raises, so a damaged record cannot break the app
                item["methods"] = [rest_rules.migrate_legacy(method) for method in item["methods"]]
                entries.append(item)
        return entries

    def _save(self, entries: list[dict[str, Any]]) -> bool:
        """Returns False when the file could not be written. Never raises: saving must not break a call in progress."""
        self._cache_key = None  # the next read parses the file again
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_name(self._path.name + ".tmp")
            temp.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temp, self._path)
            return True
        except OSError as error:
            logger.warning("saved services not written: %s", type(error).__name__)
            return False
