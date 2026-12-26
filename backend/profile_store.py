"""Adapter: loads and saves profile bundles. A bundle holds services; each service holds methods.

The registry keeps three views that the web server uses:
- profiles: runtime id -> flat ServiceProfile (what runs, and what the page edits as one method);
- bundles: bundle id -> bundle document (what is stored, with passwords);
- persisted: bundle ids that have a file in the bundled or user folder.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from backend import settings
from backend.profile_rules import (
    ServiceProfile,
    expand_bundle,
    flat_to_bundle,
    is_bundle,
)

logger = logging.getLogger(__name__)


class Registry:
    def __init__(self) -> None:
        self.profiles: dict[str, ServiceProfile] = {}
        self.bundles: dict[str, dict[str, Any]] = {}
        self.persisted: set[str] = set()
        self.origins: dict[str, tuple[str, int, int]] = {}  # runtime id -> (bundle id, service index, method index)
        self._members: dict[str, list[str]] = {}

    def load(self) -> None:
        """Bundled files first, user files second: a user file with the same bundle id replaces the bundled one."""
        for folder in settings.profile_dirs():
            if not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    bundle = raw if is_bundle(raw) else flat_to_bundle(raw)
                    self._install(bundle, persisted=True)
                except (OSError, ValueError) as error:
                    logger.warning("profile file skipped: %s (%s)", path.name, error)

    def put(self, bundle: dict[str, Any], save: bool) -> None:
        """Validate, then keep the bundle in memory and, when save is true, write it to the user folder."""
        expand_bundle(bundle)  # raises before anything is written
        if save:
            folder = settings.profile_dirs()[1]
            folder.mkdir(parents=True, exist_ok=True)
            text = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"
            (folder / f"{bundle['id']}.json").write_text(text, encoding="utf-8")
            logger.info("profile saved: %s", bundle["id"])
        self._install(bundle, persisted=save or bundle["id"] in self.persisted)

    def is_saved_file(self, bundle_id: str) -> bool:
        return bundle_id in self.persisted

    def _install(self, bundle: dict[str, Any], persisted: bool) -> None:
        bundle_id = bundle["id"]
        entries = expand_bundle(bundle)
        for old in self._members.pop(bundle_id, []):
            self.profiles.pop(old, None)
            self.origins.pop(old, None)
        for runtime, service_index, method_index, profile in entries:
            self.profiles[runtime] = profile
            self.origins[runtime] = (bundle_id, service_index, method_index)
        self._members[bundle_id] = [runtime for runtime, _s, _m, _p in entries]
        self.bundles[bundle_id] = bundle
        if persisted:
            self.persisted.add(bundle_id)


def new_bundle_id(title: str, seed: str) -> str:
    """A stable, readable id for a new bundle. Non-latin titles fall back to a hash."""
    import hashlib
    import re

    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:6]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:30]
    return f"{slug}-{digest}" if slug else f"bundle-{digest}"


def load_registry() -> Registry:
    registry = Registry()
    registry.load()
    return registry

