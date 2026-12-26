"""A backup file of one profile: its forms, services, selected services, schedules, dashboard history, help and Bale
settings in one JSON file, and the way back in. After an update of the program (or on another computer) loading the
file makes a new profile with all of that, so work can go on with the earlier data.

The file has a format name and a version. A newer program reads older versions through `_upgrade`; a file with a newer
version than the program knows is refused with a clear message instead of being half read.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from backend import clock, history_store, secret_names, workspace

FORMAT = "API-Lab profile backup"
VERSION = 1
MAX_HISTORY_ROWS = 20_000
MAX_HISTORY_BYTES = 40 * 1024 * 1024



class BackupError(ValueError):
    """The file is not a usable backup; the code is a key of messages.py."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# ----- export -----


def export_document(
    folder: Path, name: str, avatar: str, states: dict[str, Any], with_secrets: bool, app_version: str = "",
) -> dict[str, Any]:
    """The backup of one profile, read from its workspace folder and from its saved forms."""
    files = {key: folder / file for key, file in workspace.FILES.items()}
    data: dict[str, Any] = {
        "services": _read_json(files["services"], []),
        "groups": _read_json(files["groups"], []),
        "schedules": _read_json(files["schedules"], []),
        "bale": _read_json(files["bale"], {}),
        "help": _read_json(files["helps"], {}),
        "history": _read_history(files["history"]),
    }
    if not with_secrets:
        data["services"] = _strip(data["services"])
        data["bale"] = _strip(data["bale"])
        data["history"] = [{**row, "inputs": "{}", "response": ""} for row in data["history"]]
    return {
        "format": FORMAT,
        "version": VERSION,
        "app": "API-Lab",
        "app_version": app_version,
        "exported_at": clock.local_now_iso(),
        "includes_secrets": bool(with_secrets),
        "profile": {"name": name, "avatar": avatar, "states": states},
        "workspace": data,
    }


def _strip(value: Any) -> Any:
    """Blank every password, token and sensitive header value, whatever depth it sits at."""
    if isinstance(value, list):
        return [_strip(item) for item in value]
    if not isinstance(value, dict):
        return value
    cleaned = {key: ("" if secret_names.is_secret_key(key) and isinstance(item, str) else _strip(item))
               for key, item in value.items()}
    if secret_names.is_sensitive_name(cleaned.get("name", "")) and isinstance(cleaned.get("value"), str):
        cleaned["value"] = ""  # a header or a parameter written as {"name": ..., "value": ...}
    return cleaned


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _read_history(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    size = 0
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            for row in db.execute("SELECT * FROM runs ORDER BY at DESC, id DESC LIMIT ?", (MAX_HISTORY_ROWS,)):
                item = {key: row[key] for key in row.keys() if key != "id"}
                size += len(json.dumps(item, ensure_ascii=False))
                if size > MAX_HISTORY_BYTES:
                    break
                rows.append(item)
    except sqlite3.Error:
        return []
    rows.reverse()  # oldest first, so they get ids in the order they happened
    return rows


# ----- import -----


def parse(text: str) -> dict[str, Any]:
    """Checks the file and brings an older version to the current one."""
    try:
        document = json.loads(text)
    except ValueError as error:
        raise BackupError("backup_invalid") from error
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise BackupError("backup_invalid")
    version = document.get("version")
    if not isinstance(version, int) or version < 1:
        raise BackupError("backup_invalid")
    if version > VERSION:
        raise BackupError("backup_newer")
    document = _upgrade(document)
    profile = document.get("profile")
    data = document.get("workspace")
    if not isinstance(profile, dict) or not isinstance(data, dict):
        raise BackupError("backup_invalid")
    return document


def _upgrade(document: dict[str, Any]) -> dict[str, Any]:
    """Room for the next versions: each step turns version n into n + 1."""
    return document


def write_workspace(folder: Path, data: dict[str, Any]) -> dict[str, int]:
    """Writes the workspace part of a backup into an empty folder. The stores check every record when they read it."""
    folder.mkdir(parents=True, exist_ok=True)
    counts = {"services": 0, "groups": 0, "schedules": 0, "history": 0}
    _write(folder / workspace.FILES["services"], _list(data.get("services")), counts, "services")
    _write(folder / workspace.FILES["groups"], _list(data.get("groups")), counts, "groups")
    _write(folder / workspace.FILES["schedules"], _list(data.get("schedules")), counts, "schedules")
    bale = data.get("bale")
    _write(folder / workspace.FILES["bale"], bale if isinstance(bale, dict) else {}, counts, "")
    helps = data.get("help")
    _write(folder / workspace.FILES["helps"], helps if isinstance(helps, dict) else {}, counts, "")
    rows = _list(data.get("history"))
    store = history_store.HistoryStore(folder / workspace.FILES["history"])
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(key), str) for key in ("at", "endpoint", "operation", "source")):
            continue
        record = dict(row)
        try:
            record["inputs"] = json.loads(row.get("inputs") or "{}")
        except (TypeError, ValueError):
            record["inputs"] = {}
        store.add(record)
        counts["history"] += 1
    return counts


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _write(path: Path, value: Any, counts: dict[str, int], key: str) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    if key:
        counts[key] = len(value)
