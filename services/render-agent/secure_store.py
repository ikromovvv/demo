"""Protects the agent's refresh token at rest (spec §4.2: OS credential store).

Windows: DPAPI (CryptProtectData) ties the encrypted blob to the signed-in Windows user, so another account on the same
PC, or the file copied to another PC, cannot read it. No dependencies (ctypes).
Other systems: no portable keystore without extra packages, so the file is written readable by its owner only (0600) and
this is stated in status output. Old plain-JSON files from earlier versions are read and upgraded on the next save."""
from __future__ import annotations

import base64
import ctypes
import json
import math
import os
import sys
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path
from tempfile import NamedTemporaryFile

ENTROPY = b"demolens-agent-device-v1"
MAX_CREDENTIAL_BYTES = 1 << 20


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _crypt(data: bytes, protect: bool) -> bytes:
    inp, keep1 = _blob(data)
    ent, keep2 = _blob(ENTROPY)
    out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    # 0x1 = CRYPTPROTECT_UI_FORBIDDEN.
    args = (ctypes.byref(inp), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out))
    if not fn(*args):
        raise OSError("Windows could not " + ("protect" if protect else "unprotect") + " the credential")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def available() -> bool:
    return sys.platform == "win32"


def protection() -> str:
    return "Windows DPAPI (bound to this Windows user)" if available() else "owner-only file permissions (0600)"


def _valid_device(obj: object) -> bool:
    if not isinstance(obj, dict):
        return False
    for key in ("access", "refresh"):
        token = obj.get(key)
        if not isinstance(token, str) or not token or not all("!" <= ch <= "~" for ch in token):
            return False
    expires_at = obj.get("expires_at")
    try:
        return type(expires_at) in (int, float) and math.isfinite(expires_at)
    except OverflowError:
        return False


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate credential fields")
    return obj


def _invalid_constant(_value):
    raise ValueError("Invalid credential number")


def _decode(raw: bytes):
    if len(raw) > MAX_CREDENTIAL_BYTES:
        raise ValueError("Device credential exceeds size limit")
    return json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)


def save(path: Path, obj: dict) -> None:
    if not _valid_device(obj) or "v" in obj or "dpapi" in obj:
        raise ValueError("Invalid device credential")
    raw = json.dumps(obj, allow_nan=False).encode("utf-8")
    if len(raw) > MAX_CREDENTIAL_BYTES:
        raise ValueError("Device credential exceeds size limit")
    if available():
        doc = {"v": 2, "dpapi": base64.b64encode(_crypt(raw, True)).decode("ascii")}
        raw = json.dumps(doc).encode("utf-8")
        if len(raw) > MAX_CREDENTIAL_BYTES:
            raise ValueError("Device credential exceeds size limit")

    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        # NamedTemporaryFile creates an exclusive 0600 file on POSIX. Windows
        # receives only the DPAPI envelope and needs the handle closed before replace.
        with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
            pending = Path(file.name)
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        pending.replace(path)
        pending = None
    finally:
        if pending is not None:
            with suppress(OSError):
                pending.unlink(missing_ok=True)


def load_with_protection(path: Path) -> tuple[dict, bool]:
    """Read the credential and indicate whether it came from a DPAPI envelope."""
    try:
        with path.open("rb") as file:
            doc = _decode(file.read(MAX_CREDENTIAL_BYTES + 1))
        if not isinstance(doc, dict):
            return {}, False
        protected = "v" in doc or "dpapi" in doc
        if protected:
            if (not available() or set(doc) != {"v", "dpapi"} or type(doc["v"]) is not int
                    or doc["v"] != 2 or not isinstance(doc["dpapi"], str) or not doc["dpapi"]):
                return {}, False
            encrypted = base64.b64decode(doc["dpapi"], validate=True)
            doc = _decode(_crypt(encrypted, False))
        if _valid_device(doc) and "v" not in doc and "dpapi" not in doc:
            return doc, protected
    except (OSError, ValueError, RecursionError):
        pass
    return {}, False


def load(path: Path) -> dict:
    """Returns {} when missing, unreadable, tampered with, or protected for another user/PC (the caller then links again)."""
    return load_with_protection(path)[0]
