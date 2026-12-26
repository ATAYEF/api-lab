"""Sends a text message through the Bale bot API. The only network code for reports lives here."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

API_BASE = "https://tapi.bale.ai"  # tests replace this with a local address
TIMEOUT_SECONDS = 15


class BaleError(RuntimeError):
    pass


def send_text(token: str, chat_id: str, text: str, base_url: str | None = None) -> None:
    """Raises BaleError with a short reason when Bale does not accept the message."""
    url = f"{base_url or API_BASE}/bot{token}/sendMessage"
    body = json.dumps({"chat_id": chat_id, "text": text[:4000]}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        raise BaleError(f"HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise BaleError("connection failed") from error
    except ValueError as error:
        raise BaleError("unreadable response") from error
    if not payload.get("ok"):
        raise BaleError("rejected")
