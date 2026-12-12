"""Protects the agent's refresh token at rest (spec §4.2: OS credential store).

Windows: DPAPI (CryptProtectData) ties the encrypted blob to the signed-in Windows user, so another account on the same
PC, or the file copied to another PC, cannot read it. No dependencies (ctypes).
Other systems: no portable keystore without extra packages, so the file is written readable by its owner only (0600) and
this is stated in status output. Old plain-JSON files from earlier versions are read and upgraded on the next save."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path

ENTROPY = b"demolens-agent-device-v1"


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
    args = (ctypes.byref(inp), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)) if protect else \
           (ctypes.byref(inp), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out))  # 0x1 = CRYPTPROTECT_UI_FORBIDDEN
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


def save(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj).encode()
    if available():
        doc = {"v": 2, "dpapi": base64.b64encode(_crypt(raw, True)).decode()}
        path.write_text(json.dumps(doc))
    else:
        path.write_text(raw.decode())
        os.chmod(path, 0o600)


def load(path: Path) -> dict:
    """Returns {} when missing, unreadable, tampered with, or protected for another user/PC (the caller then links again)."""
    try:
        doc = json.loads(path.read_text())
        if "dpapi" in doc:
            if not available():
                return {}
            return json.loads(_crypt(base64.b64decode(doc["dpapi"]), False))
        return doc  # legacy plain file
    except (OSError, ValueError):
        return {}
