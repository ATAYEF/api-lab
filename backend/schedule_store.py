"""Scheduled tests: which read-only methods run, how often, and when they last ran.

The file is data\\schedules.json (in the data folder next to the program). A method that is not marked read-only is refused here and
again before every scheduled run, because repeating a writing call (for example one that consumes quota) is not safe.
"""

from __future__ import annotations

import uuid
from typing import Any, Callable

from backend.json_file import JsonFileStore

INTERVALS_MINUTES = (5, 15, 30, 60, 360, 1440)
MAX_SCHEDULES = 50
MAX_METHODS = 50


class ScheduleError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class ScheduleStore(JsonFileStore):
    def load(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def save(
        self,
        schedule_id: str,
        name: str,
        interval_minutes: object,
        methods: object,
        enabled: bool,
        is_read_only: Callable[[str, str], bool],
        now_iso: str,
    ) -> list[dict[str, Any]]:
        clean_name = " ".join(str(name).split())[:100]
        if not clean_name:
            raise ScheduleError("schedule_name_required")
        if not isinstance(interval_minutes, int) or interval_minutes not in INTERVALS_MINUTES:
            raise ScheduleError("schedule_interval_invalid")
        clean_methods = _clean_methods(methods)
        for item in clean_methods:
            if not is_read_only(item["endpoint"], item["operation"]):
                raise ScheduleError("schedule_not_read_only", item["operation"])
        with self._lock:
            entries = self._read()
            if schedule_id:
                record = next((item for item in entries if item["id"] == schedule_id), None)
                if record is None:
                    raise ScheduleError("schedule_not_found")
            else:
                if len(entries) >= MAX_SCHEDULES:
                    raise ScheduleError("schedule_limit")
                record = {"id": uuid.uuid4().hex, "last_run_at": "", "next_run_at": now_iso}
                entries.insert(0, record)
            record.update({
                "name": clean_name,
                "interval_minutes": interval_minutes,
                "methods": clean_methods,
                "enabled": bool(enabled),
            })
            if record["enabled"] and not record.get("next_run_at"):
                record["next_run_at"] = now_iso
            self._save(entries)
            return entries

    def delete(self, schedule_id: str) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._read()
            remaining = [item for item in entries if item["id"] != schedule_id]
            if len(remaining) == len(entries):
                raise ScheduleError("schedule_not_found")
            self._save(remaining)
            return remaining

    def move_method(self, endpoint: str, operation: str, new_endpoint: str, new_operation: str) -> None:
        """A method that was moved to another service stays in its scheduled tests under its new address."""
        with self._lock:
            entries = self._read()
            changed = False
            for schedule in entries:
                for item in schedule.get("methods", []):
                    if isinstance(item, dict) and item.get("endpoint") == endpoint and item.get("operation") == operation:
                        item["endpoint"], item["operation"] = new_endpoint, new_operation
                        changed = True
            if changed:
                self._save(entries)

    def mark_ran(self, schedule_id: str, ran_at: str, next_at: str) -> None:
        with self._lock:
            entries = self._read()
            for item in entries:
                if item["id"] == schedule_id:
                    item["last_run_at"] = ran_at
                    item["next_run_at"] = next_at
            self._save(entries)

    def _read(self) -> list[dict[str, Any]]:
        raw = self._load_json()
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, dict) and isinstance(item.get("id"), str)]

    def _save(self, entries: list[dict[str, Any]]) -> None:
        self._write_json(entries)



def _clean_methods(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list) or not raw or len(raw) > MAX_METHODS:
        raise ScheduleError("schedule_methods_invalid")
    methods: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ScheduleError("schedule_methods_invalid")
        endpoint = str(item.get("endpoint") or "").strip()
        operation = str(item.get("operation") or "").strip()
        if not endpoint or not operation:
            raise ScheduleError("schedule_methods_invalid")
        if {"endpoint": endpoint, "operation": operation} not in methods:
            methods.append({"endpoint": endpoint, "operation": operation})
    return methods
