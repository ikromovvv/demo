"""The `Authorization: Token <key>` authenticator. Kept apart from accounts/sessions.py (views) so settings can import it early."""
from __future__ import annotations

import hashlib
from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import LoginSession

IDLE_DAYS = 90  # a session nobody used for this long stops working
TOUCH_EVERY = timedelta(minutes=5)  # last_seen is refreshed at most this often (not a write per request)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class SessionAuthentication(TokenAuthentication):
    """`Authorization: Token <key>`: a per-sign-in session, or (until revoked) a legacy shared token."""

    def authenticate_credentials(self, key):
        s = LoginSession.objects.select_related("user").filter(key_hash=_hash(key)).first()
        if s is None:
            return super().authenticate_credentials(key)  # legacy authtoken
        if not s.user.is_active:
            raise AuthenticationFailed("User inactive or deleted.")
        now = timezone.now()
        if now - s.last_seen > timedelta(days=IDLE_DAYS):
            s.delete()
            raise AuthenticationFailed("This session expired. Sign in again.")
        if now - s.last_seen > TOUCH_EVERY:
            LoginSession.objects.filter(pk=s.pk).update(last_seen=now)
        return s.user, s
