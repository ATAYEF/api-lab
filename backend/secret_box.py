"""Adapter: protects the secret part of saved form profiles (passwords, tokens, secret header values).

On Windows the data is encrypted with DPAPI (the Windows data protection API): only the Windows user who saved it
can read it, and no password has to be remembered or stored next to it. The standard library's ctypes is enough,
so no package is added.

Elsewhere (development on other systems) the data is stored as it is, and the profile file is readable by its owner
only. The scheme name is written next to every sealed value, so a file sealed on Windows is reported as unreadable
elsewhere instead of being read wrongly.
"""

from __future__ import annotations

import base64
import sys
from typing import Protocol


class SecretError(RuntimeError):
    """Raised when a sealed value cannot be created or opened."""


class SecretBox(Protocol):
    scheme: str

    def seal(self, data: bytes) -> bytes: ...

    def open(self, blob: bytes) -> bytes: ...


class PlainBox:
    """No encryption. Used outside Windows; the file permissions are the only protection there."""

    scheme = "plain"

    def seal(self, data: bytes) -> bytes:
        return data

    def open(self, blob: bytes) -> bytes:
        return blob


class DpapiBox:
    """Windows DPAPI for the current user account."""

    scheme = "dpapi"

    def seal(self, data: bytes) -> bytes:
        return _dpapi(data, encrypt=True)

    def open(self, blob: bytes) -> bytes:
        return _dpapi(blob, encrypt=False)


def default_box() -> SecretBox:
    return DpapiBox() if sys.platform == "win32" else PlainBox()


def encode(blob: bytes) -> str:
    return base64.b64encode(blob).decode("ascii")


def decode(text: str) -> bytes:
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as error:
        raise SecretError("secret is not valid base64") from error


def _dpapi(data: bytes, encrypt: bool) -> bytes:  # pragma: no cover - needs Windows
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buffer = ctypes.create_string_buffer(data, len(data))
    blob_in = DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    blob_out = DataBlob()
    ui_forbidden = 0x01  # CRYPTPROTECT_UI_FORBIDDEN: never show a window
    function = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    ok = function(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        ui_forbidden,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise SecretError("DPAPI could not process the secret")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)
