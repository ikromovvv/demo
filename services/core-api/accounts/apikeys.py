"""Public developer API: scoped read-only API keys (spec §5.12).

Management (create / list / revoke) needs a normal login, never a key, so a leaked key cannot mint more keys.
The data endpoints under /api/v1/dev/ accept ONLY an API key (`Authorization: Bearer dl_...` or `X-API-Key`), return only the
key owner's own data, and each requires one scope. Keys are never accepted by the rest of the API."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from .entitlements import limit
from .models import API_SCOPES, ApiKey, ApiKeyUsage, OAuthGrant, User

PREFIX = "dl_"


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _unrevoked_keys(owner):
    return owner.api_keys.filter(revoked_at__isnull=True)


def _key_slots(owner):
    # Keep the oldest unrevoked credentials usable when the plan limit shrinks.
    return _unrevoked_keys(owner).order_by("pk").values_list("pk", flat=True)[:limit(owner, "api_keys")]


class ApiKeyAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw = request.headers.get("X-API-Key", "")
        auth = request.headers.get("Authorization", "")
        if not raw and auth.lower().startswith("bearer "):
            raw = auth[7:].strip()
        if raw.startswith("dla_"):
            return _app_token(raw)
        if not raw.startswith(PREFIX):
            return None  # no key presented → the view's permission check answers 401
        key = ApiKey.objects.select_related("user").filter(key_hash=_hash(raw), revoked_at__isnull=True).first()
        if not key or not key.user.is_active:
            raise AuthenticationFailed("Invalid or revoked API key.")
        usable = _unrevoked_keys(key.user).filter(pk=key.pk, pk__in=_key_slots(key.user))
        if not usable.update(last_used_at=timezone.now(), use_count=F("use_count") + 1):
            raise AuthenticationFailed("API key unavailable under your current plan.")
        return key.user, key

    def authenticate_header(self, request):
        return 'Bearer realm="DemoLens API"'


def _app_token(raw: str):
    """An access token a third-party app got through OAuth. It reads exactly what the person allowed, like a key."""
    now = timezone.now()
    active = OAuthGrant.objects.filter(access_hash=_hash(raw), access_expires_at__gt=now, user__is_active=True,
                                       app__disabled=False, app__owner__is_active=True)
    grant = active.select_related("user").first()
    if not grant or not active.filter(pk=grant.pk).update(last_used_at=now):
        raise AuthenticationFailed("Invalid or expired access token.")
    return grant.user, grant


class HasScope(BasePermission):
    def has_permission(self, request, view):
        key = request.auth
        if not isinstance(key, (ApiKey, OAuthGrant)):
            return False  # a login token is not a key: this API is for keys only
        return getattr(view, "required_scope", None) in key.scopes


class KeyRateThrottle(SimpleRateThrottle):
    """Per key, not per user, so one noisy integration cannot starve another."""
    scope = "apikey"

    def get_cache_key(self, request, view):
        if isinstance(request.auth, ApiKey):
            return self.cache_format % {"scope": self.scope, "ident": request.auth.pk}
        if isinstance(request.auth, OAuthGrant):  # per app and person, so refreshing the token does not reset the count
            return self.cache_format % {"scope": self.scope, "ident": f"app-{request.auth.app_id}-{request.auth.user_id}"}
        return None


# Versioning policy (spec §5.12): the major version lives in the URL (/api/v1). Inside v1 fields may be added, never removed or
# changed in meaning. A route that is going away is listed here by path with its removal date; it then answers with
# `Deprecation: true` and `Sunset: <http-date>` for at least 180 days before it is removed. Empty today: nothing is deprecated.
API_VERSION = "1"
DEPRECATED: dict[str, str] = {}  # "/api/v1/dev/old" -> "Wed, 01 Jul 2027 00:00:00 GMT"


class DevBase(APIView):
    authentication_classes = [ApiKeyAuthentication]
    permission_classes = [HasScope]
    throttle_classes = [KeyRateThrottle]
    required_scope = ""

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["DemoLens-API-Version"] = API_VERSION
        sunset = DEPRECATED.get(request.path)
        if sunset:
            response["Deprecation"] = "true"
            response["Sunset"] = sunset
        key = getattr(request, "auth", None)
        if isinstance(key, ApiKey):  # a known key: count the call (auth failures have no key, so they are not counted)
            _count(key, request.path.removeprefix("/api/v1")[:60], response.status_code)
        return response


def _count(key: ApiKey, endpoint: str, status_code: int) -> None:
    row, _ = ApiKeyUsage.objects.get_or_create(key=key, day=timezone.now().date(), endpoint=endpoint, status=status_code)
    ApiKeyUsage.objects.filter(pk=row.pk).update(count=F("count") + 1)


def _public(k: ApiKey, *, suspended: bool = False) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "created_at": k.created_at,
            "last_used_at": k.last_used_at, "use_count": k.use_count, "revoked": k.revoked_at is not None,
            "suspended": suspended}


class ApiKeysView(APIView):
    """GET → my keys (never the secret). POST {name, scopes} → create; the secret appears in this response only."""

    def get(self, request):
        owner = get_object_or_404(User, pk=request.user.pk)
        keys = owner.api_keys.annotate(within_plan=Q(pk__in=_key_slots(owner))).order_by("-created_at")
        return Response({"results": [_public(k, suspended=k.revoked_at is None and not k.within_plan) for k in keys],
                         "scopes": list(API_SCOPES)})

    def post(self, request):
        name = str(request.data.get("name") or "").strip()[:60]
        scopes = request.data.get("scopes")
        if not name:
            raise ValidationError({"name": "Give the key a name."})
        if not isinstance(scopes, list) or not scopes or any(s not in API_SCOPES for s in scopes):
            raise ValidationError({"scopes": f"Choose at least one scope from: {', '.join(API_SCOPES)}."})
        with transaction.atomic():
            # Serialize quota checks with creation and billing role changes.
            owner = User.objects.select_for_update().filter(pk=request.user.pk, is_active=True).first()
            if owner is None:
                raise NotAuthenticated()
            cap = limit(owner, "api_keys")
            if _unrevoked_keys(owner).count() >= cap:
                raise ValidationError({"detail": f"Your plan allows {cap} active keys. Revoke one first."})
            secret = PREFIX + secrets.token_urlsafe(32)
            key = ApiKey.objects.create(
                user=owner, name=name, prefix=secret[:9], key_hash=_hash(secret), scopes=sorted(set(scopes)),
            )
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


class ApiKeyUsageView(APIView):
    """GET → how a key of mine was used over the last `days` (default 30, max 90): totals, per day, per endpoint, and how many
    calls failed or were rate limited. Counters only."""

    def get(self, request, pk):
        key = request.user.api_keys.filter(pk=pk).first()
        if not key:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            days = max(1, min(90, int(request.query_params.get("days", 30))))
        except ValueError:
            raise ValidationError({"days": "Must be a number."})
        today = timezone.now().date()
        key.usage.filter(day__lt=today - timedelta(days=90)).delete()
        rows = list(key.usage.filter(day__gt=today - timedelta(days=days)))
        by_day: dict = {}
        by_endpoint: dict = {}
        total = errors = limited = 0
        for r in rows:
            total += r.count
            errors += r.count if r.status >= 400 and r.status != 429 else 0
            limited += r.count if r.status == 429 else 0
            d = by_day.setdefault(r.day, {"day": r.day, "calls": 0, "errors": 0})
            d["calls"] += r.count
            d["errors"] += r.count if r.status >= 400 else 0
            e = by_endpoint.setdefault(r.endpoint, {"endpoint": r.endpoint, "calls": 0, "errors": 0})
            e["calls"] += r.count
            e["errors"] += r.count if r.status >= 400 else 0
        series = [by_day.get(today - timedelta(days=i), {"day": today - timedelta(days=i), "calls": 0, "errors": 0}) for i in range(days - 1, -1, -1)]
        return Response({"days": days, "total": total, "errors": errors, "rate_limited": limited, "per_day": series,
                         "per_endpoint": sorted(by_endpoint.values(), key=lambda x: -x["calls"])})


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
from .provider import RevokeView, TokenView  # noqa: E402

dev_urlpatterns = [
    path("dev/openapi.json", openapi),
    path("oauth/token", TokenView.as_view()),
    path("oauth/revoke", RevokeView.as_view()),
    path("dev/me", DevMeView.as_view()),
    path("dev/stats", DevStatsView.as_view()),
    path("dev/matches", DevMatchesView.as_view()),
]
