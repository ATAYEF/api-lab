"""The base of the stores that keep their data in one JSON file (groups, help texts, schedules, Bale settings, ...).

It holds what each of them did on its own: the path (which can be pointed at the workspace of another profile), the lock,
reading a file whose content may be damaged (it is moved aside, never overwritten), and writing it in one step.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class JsonFileStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def use_path(self, path: Path) -> None:
        """Points the store at another file (the workspace of another profile). The next call reads that file."""
        with self._lock:
            self._path = path

    def _load_json(self) -> Any:
        """The content of the file, or None when it is missing or unreadable. An unreadable file is kept aside as
        '<name>.damaged.json' instead of being overwritten by the next save."""
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            try:
                self._path.replace(self._path.with_name(f"{self._path.stem}.damaged{self._path.suffix}"))
            except OSError:
                pass
            logger.warning("%s was unreadable; it was moved aside", self._path.name)
            return None

    def _write_json(self, data: Any) -> None:
        """Writes the file in one step. Raises OSError when it cannot, so the caller can tell the user nothing was kept."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_name(self._path.name + ".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, self._path)
        except OSError as error:
            logger.warning("%s was not written: %s", self._path.name, type(error).__name__)
            raise
