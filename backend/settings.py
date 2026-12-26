"""Application-wide limits, paths, and timeouts. No secrets and no service-specific values."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_TITLE = "API Lab"  # the window and dialog title
APP_VERSION = "3.7.7"  # the version shown in the About window; a profile backup records it

REQUEST_TIMEOUT_SECONDS = 60.0
DELAY_BETWEEN_REQUESTS_SECONDS = 0.3

SERVER_HOST = "127.0.0.1"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_JSON_BYTES = 256 * 1024
MAX_PROFILE_BYTES = 4 * 1024 * 1024  # the SOAP and the REST form of a profile are saved together
MAX_BACKUP_BYTES = 100 * 1024 * 1024  # a profile backup file with its dashboard history
PREVIEW_ROW_LIMIT = 300
RECENT_RESULT_LIMIT = 100
UI_FILES = ("index.html", "app.js", "style.css", "Vazirmatn.woff2", "bale.svg", "app-logo.png", "favicon.png", "python-logo.png", "brain-logo.png", "claude-logo.png")


def resource_root() -> Path:
    """Folder that contains ui/ and profiles/. PyInstaller unpacks bundled data under _MEIPASS."""
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled)
    return Path(__file__).resolve().parent.parent


def app_folder() -> Path:
    """The folder the program runs from: the folder of the executable when packaged, else the project folder."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_root() -> Path:
    """The data folder: saved services, groups, help, history, schedules, Bale settings, user profiles and logs.

    It is a folder named 'data' next to the program. QUOTABATCH_DATA_DIR overrides it (used by the tests).
    """
    override = os.environ.get("QUOTABATCH_DATA_DIR")
    if override:
        return Path(override)
    return app_folder() / "data"


def profile_dirs() -> tuple[Path, Path]:
    """Bundled profiles first, user profiles second: a user profile with the same id overrides the bundled one."""
    return resource_root() / "profiles", data_root() / "profiles"


def ensure_data_dirs() -> Path:
    root = data_root()
    (root / "logs").mkdir(parents=True, exist_ok=True)
    return root
