"""The workspace of a profile: its services, selected services, schedules, dashboard history, help texts and Bale settings.

Every profile owns a folder data/workspaces/<profile id>/. The stores of the program are pointed at the folder of the
active profile, so switching profile changes what the sidebar, the dashboard and the schedules show, and nothing is
copied or merged between profiles. The files that existed before profiles had workspaces (data/services.json and the
others) are adopted once, by the first profile that is activated; they are renamed with ".migrated" afterwards.
Without any profile the stores use those old paths, so the program works before a first profile is made.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Mapping

logger = logging.getLogger(__name__)

# store name -> file name inside a workspace (and in the data folder before workspaces existed)
FILES = {
    "services": "services.json",
    "groups": "groups.json",
    "helps": "help.json",
    "history": "history.db",
    "schedules": "schedules.json",
    "bale": "bale.json",
}
_ID = re.compile(r"[0-9a-f]{32}")
_MIGRATED = ".migrated"


class WorkspaceManager:
    def __init__(self, data_root: Path, stores: Mapping[str, Any]) -> None:
        self.data_root = data_root
        self.root = data_root / "workspaces"
        self._state_path = data_root / "app_state.json"
        self._stores = {name: store for name, store in stores.items() if name in FILES}
        self._lock = threading.RLock()
        self.active = ""

    # ----- places -----

    def folder(self, profile_id: str) -> Path:
        if not _ID.fullmatch(profile_id or ""):
            raise ValueError("invalid profile id")
        return self.root / profile_id

    def paths(self, profile_id: str) -> dict[str, Path]:
        """The files of a profile; with no id, the files the program used before workspaces."""
        base = self.folder(profile_id) if profile_id else self.data_root
        return {name: base / file for name, file in FILES.items()}

    # ----- switching -----

    def activate(self, profile_id: str) -> None:
        with self._lock:
            if profile_id:
                self.folder(profile_id).mkdir(parents=True, exist_ok=True)
                adopted = self._adopt_legacy(profile_id)
            else:
                adopted = []
            for name, path in self.paths(profile_id).items():
                if name in self._stores:
                    self._stores[name].use_path(path)
            self.active = profile_id
            state = self._read_state()
            state["active_profile"] = profile_id
            self._write_state(state)
            for legacy in adopted:  # only now that the stores no longer point at them
                try:
                    os.replace(legacy, legacy.with_name(legacy.name + _MIGRATED))
                except OSError:
                    logger.warning("an old data file could not be renamed: %s", legacy.name)

    def restore(self, profile_ids: list[str]) -> str:
        """At start: the profile that was active, else the first one, else none."""
        remembered = self._read_state().get("active_profile", "")
        chosen = remembered if remembered in profile_ids else (profile_ids[0] if profile_ids else "")
        self.activate(chosen)
        return chosen

    def trash(self, profile_id: str) -> None:
        """A deleted profile's workspace is moved aside, not erased, so a mistake can still be undone by hand."""
        with self._lock:
            folder = self.folder(profile_id)
            if not folder.exists():
                return
            target = self.root / "_trash" / f"{profile_id}-{time.strftime('%Y%m%d-%H%M%S')}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(folder), str(target))

    def exists(self, profile_id: str) -> bool:
        return self.folder(profile_id).exists()

    # ----- the files that existed before workspaces -----

    def _adopt_legacy(self, profile_id: str) -> list[Path]:
        """Copies the old data files into the first profile that is activated. Returns the old files to rename."""
        state = self._read_state()
        if state.get("legacy_adopted_by"):
            return []
        folder = self.folder(profile_id)
        found = []
        for name, file in FILES.items():
            old = self.data_root / file
            if old.is_file():
                found.append(old)
                shutil.copy2(old, folder / file)
        state["legacy_adopted_by"] = profile_id
        self._write_state(state)
        return found

    # ----- the small state file -----

    def _read_state(self) -> dict[str, Any]:
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_state(self, state: dict[str, Any]) -> None:
        temporary = self._state_path.with_name(self._state_path.name + ".tmp")
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, self._state_path)
        except OSError:
            logger.warning("the state file could not be written")
