"""Time-based one-time passwords (RFC 6238) with the standard library only, plus the secret's encryption at rest."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

STEP = 30
DIGITS = 6
WINDOW = 1  # accept the previous and next step too: phone clocks drift


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    n = (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS
    return f"{n:0{DIGITS}d}"


def verify(secret: str, code: str, *, now: float | None = None, after_step: int = 0) -> int | None:
    """The matching time step (so the caller can refuse to accept the same step twice), or None."""
    code = "".join(ch for ch in str(code) if ch.isdigit())
    if len(code) != DIGITS or not code.isascii():
        return None
    step = int((now if now is not None else time.time()) // STEP)
    for s in range(step - WINDOW, step + WINDOW + 1):
        if s > after_step and hmac.compare_digest(_code(secret, s), code):
            return s
    return None


def uri(secret: str, account: str, issuer: str = "DemoLens") -> str:
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits={DIGITS}&period={STEP}"


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("totp:" + settings.SECRET_KEY).encode()).digest()))


def seal(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def unseal(blob: str) -> str | None:
    try:
        return _fernet().decrypt(blob.encode()).decode()
    except (InvalidToken, ValueError):
        return None
