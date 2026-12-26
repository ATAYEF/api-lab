"""The account card of this installation: the username, the display name and the email the person gives, and a random
install id. It is kept on this computer only. Sending it to the program's administrator is a later step, and only with
the person's consent; passwords and tokens are never part of it."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from backend import clock

FILE_NAME = "user_profile.json"
MAX_DISPLAY_NAME = 60
USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,32}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FIELDS = ("install_id", "username", "display_name", "email", "updated_at")


class ProfileError(ValueError):
    """A value the form gave is not acceptable. The code is the message key; the field tells the page which box to mark."""

    def __init__(self, code: str, field: str) -> None:
        super().__init__(code)
        self.code = code
        self.field = field


def _empty() -> dict[str, str]:
    return {name: "" for name in FIELDS}


def load(root: Path) -> dict[str, str]:
    """The saved card, or empty values when nothing is saved yet or the file cannot be read."""
    try:
        stored = json.loads((root / FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty()
    if not isinstance(stored, dict):
        return _empty()
    card = _empty()
    for name in FIELDS:
        value = stored.get(name, "")
        card[name] = value if isinstance(value, str) else ""
    return card


def save(root: Path, values: dict[str, Any]) -> dict[str, str]:
    """Validates the form values, keeps the install id that already exists, and writes the card."""
    username = str(values.get("username") or "").strip()
    display_name = str(values.get("display_name") or "").strip()
    email = str(values.get("email") or "").strip()
    if not username:
        raise ProfileError("user_profile_username_required", "username")
    if not USERNAME.fullmatch(username):
        raise ProfileError("user_profile_username_invalid", "username")
    if len(display_name) > MAX_DISPLAY_NAME:
        raise ProfileError("user_profile_display_name_too_long", "display_name")
    if email and not EMAIL.fullmatch(email):
        raise ProfileError("user_profile_email_invalid", "email")

    current = load(root)
    card = {
        "install_id": current["install_id"] or uuid.uuid4().hex,
        "username": username,
        "display_name": display_name,
        "email": email,
        "updated_at": clock.utc_now(),
    }
    root.mkdir(parents=True, exist_ok=True)
    target = root / FILE_NAME
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)
    return card

