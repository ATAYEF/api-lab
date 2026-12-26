"""Adapter: HTTP calls for SOAP envelopes and WSDL documents. Standard library only."""

from __future__ import annotations

import http.client
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from backend.models import TransportError

_MAX_WSDL_BYTES = 5 * 1024 * 1024
# A kept-alive connection idle for longer than this is replaced before the next call; servers often close idle ones.
_IDLE_LIMIT_SECONDS = 20.0


def _checked_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("invalid service url")
    return cleaned


def _uses_proxy(url: str) -> bool:
    """True when urllib would send this address through a proxy (environment or Windows settings).

    http.client does not read proxy settings, so such calls keep using urllib."""
    parts = urllib.parse.urlsplit(url)
    proxies = urllib.request.getproxies()
    proxy = proxies.get(parts.scheme) or proxies.get("all")
    return bool(proxy) and not urllib.request.proxy_bypass(parts.hostname or "")


class SoapClient:
    """Sends SOAP envelopes. Without a proxy, one connection is kept open and reused for the calls of a batch.

    A call that fails on a broken connection is not repeated: a SOAP call may already have been processed by the
    service, and repeating a writing call would do it twice. The error is returned to the caller instead.
    """

    @property
    def url(self) -> str:
        return self._url

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url = _checked_url(url)
        self._timeout = timeout_seconds
        parts = urllib.parse.urlsplit(self._url)
        self._scheme = parts.scheme
        self._host = parts.hostname or ""
        self._port = parts.port
        self._path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        self._keep_alive = not _uses_proxy(self._url)
        self._lock = threading.Lock()
        self._connection: http.client.HTTPConnection | None = None
        self._idle_since = 0.0


    def post(self, envelope: str, headers: dict[str, str]) -> tuple[int, str]:
        """Return (HTTP status, body). SOAP faults arrive as HTTP 500 with a readable body, so both are returned."""
        if not self._keep_alive:
            return self._post_with_urllib(envelope, headers)
        with self._lock:
            return self._post_keep_alive(envelope, headers)

    def close(self) -> None:
        with self._lock:
            self._drop_connection()

    # ----- internals -----

    def _post_keep_alive(self, envelope: str, headers: dict[str, str]) -> tuple[int, str]:
        if self._connection is not None and time.monotonic() - self._idle_since > _IDLE_LIMIT_SECONDS:
            self._drop_connection()
        if self._connection is None:
            self._connection = self._open_connection()
        body = envelope.encode("utf-8")
        try:
            self._connection.request("POST", self._path, body=body, headers=headers)
            response = self._connection.getresponse()
            text = response.read().decode("utf-8", errors="replace")
            status = response.status
            if response.will_close:
                self._drop_connection()
            else:
                self._idle_since = time.monotonic()
            return status, text
        except (OSError, http.client.HTTPException) as error:
            self._drop_connection()
            raise TransportError(str(error)) from error

    def _open_connection(self) -> http.client.HTTPConnection:
        connection_class = http.client.HTTPSConnection if self._scheme == "https" else http.client.HTTPConnection
        connection = connection_class(self._host, self._port, timeout=self._timeout)
        try:
            connection.connect()
            # headers and body are sent separately; without this the server's delayed acknowledgement adds ~40 ms
            connection.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as error:
            raise TransportError(str(error)) from error
        return connection

    def _drop_connection(self) -> None:
        if self._connection is not None:
            try:
                self._connection.close()
            finally:
                self._connection = None

    def _post_with_urllib(self, envelope: str, headers: dict[str, str]) -> tuple[int, str]:
        request = urllib.request.Request(
            self._url,
            data=envelope.encode("utf-8"),
            method="POST",
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return response.status, response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as error:
            raise TransportError(str(error.reason)) from error
        except OSError as error:
            raise TransportError(str(error)) from error


def fetch_text(url: str, timeout_seconds: float, headers: dict[str, str] | None = None) -> str:
    """GET a text document such as a WSDL. Raises ValueError for a bad URL and TransportError otherwise.

    `headers` carries transport credentials (for example HTTP Basic) and is never logged.
    """
    request_headers = {"Accept": "text/xml, application/xml;q=0.9, */*;q=0.1", **(headers or {})}
    request = urllib.request.Request(_checked_url(url), method="GET", headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            if response.status != 200:
                raise TransportError(f"HTTP {response.status}")
            return response.read(_MAX_WSDL_BYTES).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        raise TransportError(f"HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise TransportError(str(error.reason)) from error
    except OSError as error:
        raise TransportError(str(error)) from error
