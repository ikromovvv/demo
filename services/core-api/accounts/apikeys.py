"""Public developer API: scoped read-only API keys (spec §5.12).

Management (create / list / revoke) needs a normal login, never a key, so a leaked key cannot mint more keys.
The data endpoints under /api/v1/dev/ accept ONLY an API key (`Authorization: Bearer dl_...` or `X-API-Key`), return only the
key owner's own data, and each requires one scope. Keys are never accepted by the rest of the API."""
from __future__ import annotations

import hashlib
import secrets

from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from .entitlements import limit
from .models import API_SCOPES, ApiKey

PREFIX = "dl_"


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class ApiKeyAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw = request.headers.get("X-API-Key", "")
        auth = request.headers.get("Authorization", "")
        if not raw and auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
        if not raw.startswith(PREFIX):
            return None  # no key presented → the view's permission check answers 401
        key = ApiKey.objects.select_related("user").filter(key_hash=_hash(raw), revoked_at__isnull=True).first()
        if not key or not key.user.is_active:
            raise AuthenticationFailed("Invalid or revoked API key.")
        ApiKey.objects.filter(pk=key.pk).update(last_used_at=timezone.now(), use_count=F("use_count") + 1)
        return key.user, key

    def authenticate_header(self, request):
        return 'Bearer realm="DemoLens API"'


class HasScope(BasePermission):
    def has_permission(self, request, view):
        key = request.auth
        if not isinstance(key, ApiKey):
            return False  # a login token is not a key: this API is for keys only
        return getattr(view, "required_scope", None) in key.scopes


class KeyRateThrottle(SimpleRateThrottle):
    """Per key, not per user, so one noisy integration cannot starve another."""
    scope = "apikey"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.auth.pk} if isinstance(request.auth, ApiKey) else None


class DevBase(APIView):
    authentication_classes = [ApiKeyAuthentication]
    permission_classes = [HasScope]
    throttle_classes = [KeyRateThrottle]
    required_scope = ""


def _public(k: ApiKey) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "created_at": k.created_at,
            "last_used_at": k.last_used_at, "use_count": k.use_count, "revoked": k.revoked_at is not None}


class ApiKeysView(APIView):
    """GET → my keys (never the secret). POST {name, scopes} → create; the secret appears in this response only."""

    def get(self, request):
        return Response({"results": [_public(k) for k in request.user.api_keys.order_by("-created_at")], "scopes": list(API_SCOPES)})

    def post(self, request):
        name = str(request.data.get("name") or "").strip()[:60]
        scopes = request.data.get("scopes")
        if not name:
            raise ValidationError({"name": "Give the key a name."})
        if not isinstance(scopes, list) or not scopes or any(s not in API_SCOPES for s in scopes):
            raise ValidationError({"scopes": f"Choose at least one scope from: {', '.join(API_SCOPES)}."})
        cap = limit(request.user, "api_keys")
        if request.user.api_keys.filter(revoked_at__isnull=True).count() >= cap:
            raise ValidationError({"detail": f"Your plan allows {cap} active keys. Revoke one first."})
        secret = PREFIX + secrets.token_urlsafe(32)
        key = ApiKey.objects.create(user=request.user, name=name, prefix=secret[:9], key_hash=_hash(secret), scopes=sorted(set(scopes)))
        return Response({**_public(key), "secret": secret}, status=status.HTTP_201_CREATED)


class ApiKeyDetailView(APIView):
    """DELETE → revoke (kept in the list as revoked, so usage history survives)."""

    def delete(self, request, pk):
        key = request.user.api_keys.filter(pk=pk, revoked_at__isnull=True).first()
        if not key:
            return Response(status=status.HTTP_404_NOT_FOUND)
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class DevMeView(DevBase):
    required_scope = "profile:read"

    def get(self, request):
        u = request.user
        return Response({"username": u.username, "faceit_nickname": u.faceit_nickname or None, "joined": u.date_joined,
                         "scopes": request.auth.scopes})


class DevStatsView(DevBase):
    required_scope = "stats:read"

    def get(self, request):
        from matches.analytics import _agg, _mine

        rows = list(_mine(request.user))
        return Response({**(_agg(rows) if rows else {"matches": 0}), "rating_formula": "hltv_1_0"})


class DevMatchesView(DevBase):
    """Newest first, at most `limit` (default 20, max 100). Same fields as the public profile list plus the match id."""
    required_scope = "matches:read"

    def get(self, request):
        from matches.analytics import _mine, _result

        try:
            limit = max(1, min(100, int(request.query_params.get("limit", 20))))
        except ValueError:
            raise ValidationError({"limit": "Must be a number."})
        out = []
        for r in reversed(list(_mine(request.user))[-limit:]):
            m = r.match
            mine = next((t for t in m.teams or [] if r.steamid in t.get("players", [])), None)
            other = next((t for t in m.teams or [] if t is not mine), None)
            out.append({"id": m.id, "map": m.map_name, "at": m.played_at or m.created_at, "result": _result(m, r.steamid),
                        "score": [mine.get("score"), other.get("score")] if mine and other else None, "kills": r.kills, "deaths": r.deaths,
                        "assists": r.assists, "adr": round(r.damage / r.rounds, 1) if r.rounds else None, "rating": r.rating,
                        "verification": m.verification})
        return Response({"results": out})


from django.urls import path  # noqa: E402

from .openapi import openapi  # noqa: E402

dev_urlpatterns = [
    path("dev/openapi.json", openapi),
    path("dev/me", DevMeView.as_view()),
    path("dev/stats", DevStatsView.as_view()),
    path("dev/matches", DevMatchesView.as_view()),
]
