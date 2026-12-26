"""Bale report settings: the bot token, the Bale user IDs that receive reports, and the time of the daily summary.

The file is data\\bale.json (in the data folder next to the program). The token is kept in plain text like the saved service passwords;
the page only ever shows its last four characters.
"""

from __future__ import annotations

import re
from typing import Any

from backend.json_file import JsonFileStore

MAX_RECIPIENTS = 50
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ID = re.compile(r"^-?\d{1,20}$")


class BaleSettingsError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class BaleStore(JsonFileStore):
    def load(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def view(self) -> dict[str, Any]:
        data = self.load()
        token = data.get("token", "")
        return {
            "token_set": bool(token),
            "token_hint": ("••••" + token[-4:]) if len(token) >= 4 else ("••••" if token else ""),
            "recipients": data.get("recipients", []),
            "daily_time": data.get("daily_time", "08:00"),
        }

    def save(self, token: str | None, recipients: object, daily_time: object) -> None:
        """An empty token keeps the token already saved; recipients and time are replaced."""
        clean_recipients = _clean_recipients(recipients)
        if not isinstance(daily_time, str) or not _TIME.match(daily_time.strip()):
            raise BaleSettingsError("bale_time_invalid")
        with self._lock:
            data = self._read()
            if token is not None and token.strip():
                data["token"] = token.strip()
            data["recipients"] = clean_recipients
            data["daily_time"] = daily_time.strip()
            self._save(data)

    def mark_summary_sent(self, day: str) -> None:
        with self._lock:
            data = self._read()
            data["last_summary_day"] = day
            self._save(data)

    # ----- internals -----

    def _read(self) -> dict[str, Any]:
        raw = self._load_json()
        return raw if isinstance(raw, dict) else {}

    def _save(self, data: dict[str, Any]) -> None:
        self._write_json(data)



def _clean_recipients(raw: object) -> list[str]:
    if isinstance(raw, str):
        items = re.split(r"[\s,،]+", raw)
    elif isinstance(raw, list):
        items = [str(item) for item in raw]
    else:
        raise BaleSettingsError("bale_recipients_invalid")
    recipients: list[str] = []
    for item in items:
        value = item.strip()
        if not value:
            continue
        if not _ID.match(value):
            raise BaleSettingsError("bale_recipients_invalid")
        if value not in recipients:
            recipients.append(value)
    if len(recipients) > MAX_RECIPIENTS:
        raise BaleSettingsError("bale_recipients_invalid")
    return recipients
