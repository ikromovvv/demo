"""Sign-in sessions (spec §5.1: active session management, suspicious-login detection).

Each sign-in gets its own random token (only its SHA-256 is stored), so one device can be signed out without touching the others.
Tokens issued before this existed (DRF `authtoken`) still work and show up as one "older sign-in" entry until they are revoked.

New device: a password sign-in from a browser+OS combination this account has not used before sends a `new_login` notification
(first sign-in ever does not). It is a signal, not proof: the text tells the owner what to do (sign out other sessions, change the password)."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import KnownDevice, LoginSession, OAuthCode, OAuthGrant

from .session_auth import IDLE_DAYS, SessionAuthentication, _hash  # noqa: F401  (re-exported)


def client_ip(request) -> str | None:
    """Direct peer address. Behind a reverse proxy set TRUST_FORWARDED_FOR=1 to use the last X-Forwarded-For hop (the one our proxy added)."""
    if getattr(settings, "TRUST_FORWARDED_FOR", False):
        hops = [h.strip() for h in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if h.strip()]
        if hops:
            return hops[-1][:45]
    return (request.META.get("REMOTE_ADDR") or None) and request.META["REMOTE_ADDR"][:45]


def client_country(request) -> str | None:
    """Read a country code only from a configured proxy that replaces X-DemoLens-Country."""
    proxy = getattr(settings, "SESSION_COUNTRY_TRUSTED_PROXY", os.getenv("SESSION_COUNTRY_TRUSTED_PROXY", ""))
    if not proxy or request.META.get("REMOTE_ADDR") != proxy:
        return None
    code = request.META.get("HTTP_X_DEMOLENS_COUNTRY", "").strip()
    if not re.fullmatch(r"[A-Za-z]{2}", code) or code.upper() in {"XX", "ZZ"}:
        return None
    return code.upper()


def describe(ua: str) -> tuple[str, str]:
    """(browser, os) from a User-Agent: coarse on purpose, for people, not for tracking."""
    ua = ua or ""
    os_ = next((n for p, n in (("Windows", "Windows"), ("Android", "Android"), ("iPhone|iPad|iPod", "iOS"), ("Mac OS X|Macintosh", "macOS"), ("CrOS", "ChromeOS"), ("Linux", "Linux")) if re.search(p, ua)), "Unknown OS")
    browser = next((n for p, n in (("Edg/", "Edge"), ("OPR/|Opera", "Opera"), ("Firefox/", "Firefox"), ("Chrome/|CriOS", "Chrome"), ("Safari/", "Safari")) if re.search(p, ua)), "Unknown browser")
    if "DemoLensAgent" in ua:
        browser = "DemoLens agent"
    return browser, os_


def issue(request, user, *, notify_new_device: bool = False) -> str:
    """Create a session for this sign-in and return the raw token (shown to the client once)."""
    raw = secrets.token_urlsafe(32)
    ua = request.META.get("HTTP_USER_AGENT", "")[:300]
    LoginSession.objects.create(
        user=user, key_hash=_hash(raw), user_agent=ua, ip=client_ip(request), country_code=client_country(request),
        last_seen=timezone.now(),
    )
    if notify_new_device:
        _check_new_device(user, ua, request)
    return raw


def _check_new_device(user, ua: str, request) -> None:
    browser, os_ = describe(ua)
    fp = hashlib.sha256(f"{browser}|{os_}".encode()).hexdigest()[:32]
    first_ever = not KnownDevice.objects.filter(user=user).exists()
    _, created = KnownDevice.objects.get_or_create(user=user, fingerprint=fp, defaults={"label": f"{browser} on {os_}"})
    if created and not first_ever:
        from .notifications import notify

        notify(user, "new_login", url="/settings", device=f"{browser} on {os_}", ip=client_ip(request) or "?")


def end_all(user) -> None:
    LoginSession.objects.filter(user=user).delete()
    Token.objects.filter(user=user).delete()
    OAuthGrant.objects.filter(user=user).delete()  # apps must ask again after a password change, reset or suspension
    OAuthCode.objects.filter(user=user).delete()


def _row(s: LoginSession, current: bool) -> dict:
    b, o = describe(s.user_agent)
    return {
        "id": s.id, "browser": b, "os": o, "ip": s.ip, "country_code": s.country_code,
        "created_at": s.created_at, "last_seen": s.last_seen, "current": current, "legacy": False,
    }


class SessionsView(APIView):
    """GET → this account's sessions, newest activity first."""

    def get(self, request):
        cur = request.auth if isinstance(request.auth, LoginSession) else None
        active = LoginSession.objects.filter(
            user=request.user, last_seen__gte=timezone.now() - timedelta(days=IDLE_DAYS),
        ).order_by("-last_seen", "-pk")
        rows = [_row(s, cur is not None and s.pk == cur.pk) for s in active]
        legacy = Token.objects.filter(user=request.user).first()
        if legacy:
            rows.append({
                "id": 0, "browser": "", "os": "", "ip": None, "country_code": None, "created_at": legacy.created,
                "last_seen": None, "current": isinstance(request.auth, Token), "legacy": True,
            })
        return Response({"results": rows}, headers={"Cache-Control": "private, no-store"})


class SessionDetailView(APIView):
    def delete(self, request, pk):
        if pk == 0:
            if isinstance(request.auth, Token):
                return Response({"detail": "This is the session you are using. Use Sign out.", "code": "current"}, status=400)
            Token.objects.filter(user=request.user).delete()
            return Response(status=204)
        if isinstance(request.auth, LoginSession) and request.auth.pk == pk:
            return Response({"detail": "This is the session you are using. Use Sign out.", "code": "current"}, status=400)
        n, _ = LoginSession.objects.filter(user=request.user, pk=pk).delete()
        return Response(status=204 if n else 404)


class RevokeOthersView(APIView):
    """POST → sign out everywhere except here."""

    @transaction.atomic
    def post(self, request):
        qs = LoginSession.objects.filter(user=request.user)
        if isinstance(request.auth, LoginSession):
            qs = qs.exclude(pk=request.auth.pk)
        _, deleted = qs.delete()
        n = deleted.get(LoginSession._meta.label, 0)
        if not isinstance(request.auth, Token):
            n += Token.objects.filter(user=request.user).delete()[0]
        return Response({"ended": n})
