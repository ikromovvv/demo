"""DemoLens Python SDK: a thin, dependency-free client for the read-only developer API, plus webhook signature checking.

    from demolens import DemoLens
    dl = DemoLens("dl_...")                 # create a key in Settings → Developer API keys
    print(dl.stats()["rating"])
    for m in dl.matches(limit=5): print(m["map"], m["result"])
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request

__version__ = "0.1.0"
DEFAULT_BASE_URL = "http://localhost:8000/api/v1"


class DemoLensError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status, self.message = status, message


class DemoLens:
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, timeout: float = 15.0):
        if not api_key.startswith("dl_"):
            raise ValueError("API keys start with 'dl_'.")
        self._key, self._base, self._timeout = api_key, base_url.rstrip("/"), timeout

    def _get(self, path: str, **params) -> dict:
        query = "&".join(f"{k}={v}" for k, v in params.items() if v is not None)
        req = urllib.request.Request(f"{self._base}{path}" + (f"?{query}" if query else ""),
                                     headers={"Authorization": f"Bearer {self._key}", "User-Agent": f"demolens-python/{__version__}"})
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read()).get("detail") or e.reason
            except Exception:  # noqa: BLE001
                detail = e.reason
            raise DemoLensError(e.code, str(detail)) from None

    def me(self) -> dict:
        """Needs scope profile:read."""
        return self._get("/dev/me")

    def stats(self) -> dict:
        """Career aggregates (K/D, ADR, rating, KAST...). Needs scope stats:read."""
        return self._get("/dev/stats")

    def matches(self, limit: int = 20) -> list[dict]:
        """Newest first, up to 100. Needs scope matches:read."""
        return self._get("/dev/matches", limit=limit)["results"]


def verify_webhook(secret: str, signature_header: str, body: bytes, tolerance_s: int = 300, now: float | None = None) -> bool:
    """True only if X-DemoLens-Signature (`t=<unix>,v1=<hex>`) matches HMAC-SHA256(secret, "<t>.<body>") and t is recent.
    Pass the raw request body bytes, not re-serialised JSON."""
    try:
        parts = dict(p.split("=", 1) for p in signature_header.split(","))
        t, v1 = int(parts["t"]), parts["v1"]
    except (KeyError, ValueError):
        return False
    if abs((now if now is not None else time.time()) - t) > tolerance_s:
        return False
    expected = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(v1, expected)
