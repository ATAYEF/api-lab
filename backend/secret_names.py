"""One place that says which fields and names hold a secret.

Saved profiles, the Excel and REST rules and the profile backup all need to know what to seal, blank or mask. They read
it here, so a new kind of secret is added once.
"""

from __future__ import annotations

import re

# the secret fields of an authentication block (basic: password, bearer: token, API key: header_value)
AUTH_SECRET_FIELDS = ("password", "token", "header_value")

# any other key that holds a secret when it appears in free-form JSON (a saved service or an Bale setting)
SECRET_KEYS = frozenset({*AUTH_SECRET_FIELDS, "secret", "apikey", "api_key", "client_secret"})

# a header or parameter whose name says that its value is a secret
_SENSITIVE_NAME = re.compile(r"auth|token|secret|passw|pwd|api[-_ ]?key|cookie|session|credential", re.IGNORECASE)


def is_sensitive_name(name: object) -> bool:
    """True when a header or parameter name shows that its value is a password, token, key or session."""
    return bool(_SENSITIVE_NAME.search(str(name or "")))


def is_secret_key(key: object) -> bool:
    """True when a JSON key is one of the known secret fields."""
    return str(key or "").lower() in SECRET_KEYS
