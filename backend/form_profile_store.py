"""Adapter: saves profiles in data/form_profiles.json.

One profile serves the whole program: it holds a saved state of the SOAP form and of the REST form (its "slots"), and
its id also names the workspace folder that holds its services, selected services, schedules, dashboard data and
Bale settings (see workspace.py). The secret part of every slot is sealed by secret_box (DPAPI on Windows)
and stored apart from the readable state, so the file shows names and settings but not passwords or tokens.
Every change is written to a temporary file first and then moved over the old one, so a crash cannot leave a
half-written file behind.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from pathlib import Path
from typing import Any

from backend import clock, form_profile_rules as rules
from backend import secret_box, user_profile
from backend.form_profile_rules import FormProfileError

logger = logging.getLogger(__name__)

MAX_PROFILES = 200
_VERSION = 2  # 1: one form (kind) per profile; 2: a slot for each form


class FormProfileStore:
    def __init__(self, path: Path, box: secret_box.SecretBox | None = None) -> None:
        self._path = path
        self._box = box or secret_box.default_box()
        self._lock = threading.Lock()

    # ----- reads -----

    def list(self, kind: str | None = None) -> list[dict[str, str]]:
        """All profiles; with a kind only those that saved a state of that form."""
        wanted = rules.clean_kind(kind) if kind else None
        with self._lock:
            return [{"id": item["id"], "name": item["name"], "avatar": item.get("avatar", rules.DEFAULT_AVATAR),
                     **_account(item)}
                    for item in self._read() if wanted is None or wanted in item["slots"]]

    def get(self, profile_id: str, kind: str | None = None) -> dict[str, Any]:
        """The saved state of one form (the first saved one when no kind is given), secrets included."""
        with self._lock:
            entry = self._find(self._read(), profile_id)
            chosen = rules.clean_kind(kind) if kind else (next(iter(entry["slots"]), rules.SOAP))
            return self._document(entry, chosen)

    def get_all(self, profile_id: str) -> dict[str, Any]:
        """Both forms of a profile. A form whose secrets cannot be opened here comes back blank in its secret fields."""
        with self._lock:
            entry = self._find(self._read(), profile_id)
            states: dict[str, Any] = {}
            unavailable: list[str] = []
            for kind in rules.KINDS:
                try:
                    states[kind] = self._document(entry, kind)["state"]
                except FormProfileError as error:
                    if error.code != "secret_unavailable":
                        raise
                    slot = entry["slots"].get(kind) or {}
                    states[kind] = rules.merge(kind, slot.get("state") or {}, {})
                    unavailable.append(kind)
            return {"id": entry["id"], "name": entry["name"], "avatar": entry.get("avatar", rules.DEFAULT_AVATAR),
                    "states": states, "secrets_unavailable": unavailable}

    # ----- writes -----

    def create(self, kind: str | None, name: str, avatar: object = None) -> dict[str, str]:
        avatar_id = rules.clean_avatar(avatar)
        name = rules.clean_name(name)
        with self._lock:
            profiles = self._read()
            if len(profiles) >= MAX_PROFILES:
                raise FormProfileError("form_profile_limit")
            self._check_name(profiles, name, exclude=None)
            now = clock.local_now_iso()
            slots = {}
            if kind:
                chosen = rules.clean_kind(kind)
                slots[chosen] = {"state": rules.empty_state(chosen), "secrets": None, "scheme": self._box.scheme}
            entry = {
                "id": uuid.uuid4().hex,
                "name": name,
                "avatar": avatar_id,
                "created": now,
                "updated": now,
                "slots": slots,
            }
            profiles.append(entry)
            self._write(profiles)
            return {"id": entry["id"], "name": name}

    def save(self, profile_id: str, raw_state: object, kind: str | None = None) -> dict[str, Any]:
        """Replaces the saved state of one form (the first saved one when no kind is given)."""
        with self._lock:
            profiles = self._read()
            entry = self._find(profiles, profile_id)
            chosen = rules.clean_kind(kind) if kind else next(iter(entry["slots"]), rules.SOAP)
            self._store_slot(entry, chosen, raw_state)
            entry["updated"] = clock.local_now_iso()
            self._write(profiles)
            return self._document(entry, chosen)

    def save_many(self, profile_id: str, states: object) -> dict[str, Any]:
        """Saves the SOAP and the REST form of a profile together; a kind that is missing from `states` is kept."""
        if not isinstance(states, dict):
            raise FormProfileError("form_profile_invalid", "states")
        with self._lock:
            profiles = self._read()
            entry = self._find(profiles, profile_id)
            for kind in rules.KINDS:
                if kind in states:
                    self._store_slot(entry, kind, states[kind])
            entry["updated"] = clock.local_now_iso()
            self._write(profiles)
            return {"id": entry["id"], "name": entry["name"]}

    def rename(self, profile_id: str, name: str, avatar: object = None) -> dict[str, str]:
        name = rules.clean_name(name)
        avatar_id = rules.clean_avatar(avatar) if avatar is not None else None
        with self._lock:
            profiles = self._read()
            entry = self._find(profiles, profile_id)
            self._check_name(profiles, name, exclude=profile_id)
            entry["name"] = name
            if avatar_id is not None:
                entry["avatar"] = avatar_id
            entry["updated"] = clock.local_now_iso()
            self._write(profiles)
            return {"id": entry["id"], "name": name, "avatar": entry.get("avatar", rules.DEFAULT_AVATAR)}

    def set_account(self, profile_id: str, username: object, email: object) -> None:
        """The username and email of one profile. A value that is not acceptable is left out, not stored."""
        with self._lock:
            profiles = self._read()
            entry = self._find(profiles, profile_id)
            name, mail = str(username or "").strip(), str(email or "").strip()
            if not user_profile.USERNAME.fullmatch(name):
                return
            entry["username"] = name
            entry["email"] = mail if user_profile.EMAIL.fullmatch(mail) else ""
            self._write(profiles)

    def account(self, profile_id: str) -> dict[str, str]:
        """Empty for a profile that never had its own account fields."""
        with self._lock:
            return _account(self._find(self._read(), profile_id))

    def delete(self, profile_id: str) -> None:
        with self._lock:
            profiles = self._read()
            self._find(profiles, profile_id)  # raises when the profile does not exist
            self._write([item for item in profiles if item["id"] != profile_id])

    def export_states(self, profile_id: str, with_secrets: bool) -> dict[str, Any]:
        """Name, picture and the saved forms of a profile for a backup file. Without secrets the secret fields are blank."""
        with self._lock:
            entry = self._find(self._read(), profile_id)
            states: dict[str, Any] = {}
            for kind, slot in entry["slots"].items():
                secrets: dict[str, str] = {}
                if with_secrets:
                    try:
                        secrets = self._open_secrets(slot)
                    except FormProfileError:
                        secrets = {}  # sealed on another system: the backup then holds the form without them
                states[kind] = rules.merge(kind, slot["state"], secrets)
            return {"name": entry["name"], "avatar": entry.get("avatar", rules.DEFAULT_AVATAR), "states": states}

    def free_name(self, name: str) -> str:
        """The name itself, or the name with a number when a profile already has it (for an imported backup)."""
        base = rules.clean_name(name)
        with self._lock:
            profiles = self._read()
            candidate, counter = base, 2
            while any(rules.same_name(item["name"], candidate) for item in profiles):
                suffix = f" ({counter})"
                candidate = base[: rules.MAX_NAME - len(suffix)] + suffix
                counter += 1
            return candidate

    # ----- helpers -----

    def _find(self, profiles: list[dict[str, Any]], profile_id: str) -> dict[str, Any]:
        entry = next((item for item in profiles if item["id"] == profile_id), None)
        if entry is None:
            raise FormProfileError("form_profile_not_found")
        return entry

    def _check_name(self, profiles: list[dict[str, Any]], name: str, exclude: str | None) -> None:
        for item in profiles:
            if item["id"] != exclude and rules.same_name(item["name"], name):
                raise FormProfileError("form_profile_name_taken")

    def _store_slot(self, entry: dict[str, Any], kind: str, raw_state: object) -> None:
        state = rules.normalize_state(kind, raw_state)
        previous = self._open_secrets(entry["slots"].get(kind))
        public, secrets = rules.split(kind, state, previous)
        entry["slots"][kind] = {"state": public, "secrets": self._seal_secrets(secrets), "scheme": self._box.scheme}

    def _document(self, entry: dict[str, Any], kind: str) -> dict[str, Any]:
        slot = entry["slots"].get(kind)
        if slot is None:
            state = rules.empty_state(kind)
        else:
            state = rules.merge(kind, slot["state"], self._open_secrets(slot))
        return {"id": entry["id"], "kind": kind, "name": entry["name"], "state": state}

    def _seal_secrets(self, secrets: dict[str, str]) -> str | None:
        if not secrets:
            return None
        raw = json.dumps(secrets, ensure_ascii=False).encode("utf-8")
        return secret_box.encode(self._box.seal(raw))

    def _open_secrets(self, slot: dict[str, Any] | None) -> dict[str, str]:
        sealed = (slot or {}).get("secrets")
        if not sealed:
            return {}
        if slot.get("scheme") != self._box.scheme:
            # sealed on another system (for example, copied from Windows): it cannot be opened here
            raise FormProfileError("secret_unavailable")
        try:
            data = json.loads(self._box.open(secret_box.decode(sealed)).decode("utf-8"))
        except (secret_box.SecretError, ValueError) as error:
            raise FormProfileError("secret_unavailable") from error
        return {str(key): str(value) for key, value in data.items()} if isinstance(data, dict) else {}

    def _read(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            profiles = raw.get("profiles") if isinstance(raw, dict) else None
            if not isinstance(profiles, list):
                raise ValueError("profiles is not a list")
            return _merge_same_names([_upgrade(item) for item in profiles if isinstance(item, dict) and "id" in item])
        except (OSError, ValueError) as error:
            logger.error("form profiles file could not be read: %s", error)
            raise FormProfileError("form_profile_store_broken") from error

    def _write(self, profiles: list[dict[str, Any]]) -> None:
        document = {"version": _VERSION, "profiles": profiles}
        text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
        temporary = self._path.with_name(self._path.name + ".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(text, encoding="utf-8")
            if os.name != "nt":
                os.chmod(temporary, 0o600)  # only the owner can read it, the sealed secrets included
            os.replace(temporary, self._path)
        except OSError as error:
            logger.error("form profiles file could not be written: %s", error)
            raise FormProfileError("form_profile_not_saved") from error


def _account(entry: dict[str, Any]) -> dict[str, str]:
    if "username" not in entry:
        return {}
    return {"username": str(entry["username"]), "email": str(entry.get("email", ""))}


def _upgrade(entry: dict[str, Any]) -> dict[str, Any]:
    """A version 1 record (one form, field `kind`) becomes a record with one slot."""
    if isinstance(entry.get("slots"), dict):
        return entry
    slots: dict[str, Any] = {}
    if entry.get("kind") in rules.KINDS:
        slots[entry["kind"]] = {"state": entry.get("state") or {}, "secrets": entry.get("secrets"),
                                "scheme": entry.get("scheme")}
    upgraded = {key: value for key, value in entry.items() if key not in ("kind", "state", "secrets", "scheme")}
    upgraded["slots"] = slots
    return upgraded


def _merge_same_names(profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Version 1 kept a list for each form, so a SOAP and a REST profile may share a name: they become one profile."""
    merged: list[dict[str, Any]] = []
    for entry in profiles:
        twin = next((item for item in merged if rules.same_name(item.get("name", ""), entry.get("name", ""))), None)
        if twin is None:
            merged.append(entry)
            continue
        for kind, slot in entry["slots"].items():
            twin["slots"].setdefault(kind, slot)
    return merged

