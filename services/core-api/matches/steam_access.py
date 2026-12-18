"""Verify owner-authorized CS2 history and discover newer match codes."""
import base64
import hmac
import http.client
import json
import re
from datetime import timedelta
from time import monotonic
from urllib.parse import urlencode

from celery import shared_task
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.models import User
from .models import SteamHistoryAccess

SHARE = re.compile(r"CSGO(?:-[A-Za-z0-9]{5}){5}")
AUTH = re.compile(r"[A-Za-z0-9-]{8,64}")
PRIVATE = {"Cache-Control": "private, no-store"}
MAX_STEPS = 5
DISCOVERY_TIMEOUT = 15
POLL_BATCH = 5
GRANT_ERRORS = {"denied", "invalid_input", "check_known_code", "invalid_grant"}


def _configured():
    return bool(re.fullmatch(r"[0-9a-fA-F]{32}", settings.STEAM_WEB_API_KEY or ""))


def _cipher(user_id, steam_id):
    context = f"demolens.steam-history.v1:{user_id}:{steam_id}".encode()
    key = hmac.digest(settings.SECRET_KEY.encode(), context, "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


@sensitive_variables()
def _next_code(steam_id, permission, known, timeout=10):
    """Mirror scripts/steam_history.py over a fixed TLS host. Never follow redirects or relay provider text."""
    query = urlencode(dict(steamid=steam_id, key=settings.STEAM_WEB_API_KEY, steamidkey=permission, knowncode=known))
    conn = http.client.HTTPSConnection("api.steampowered.com", timeout=timeout)
    try:
        conn.request("GET", "/ICSGOPlayers_730/GetNextMatchSharingCode/v1/?" + query)
        response = conn.getresponse()
        if response.status not in (200, 202):
            return {400: "invalid_input", 401: "denied", 403: "denied", 412: "check_known_code",
                    429: "rate_limited"}.get(response.status, "unavailable"), None
        body = response.read(4097)
        if len(body) > 4096:
            return "unavailable", None
        code = json.loads(body)["result"]["nextcode"]
        if code == "n/a" or (response.status == 200 and code == known):
            return "up_to_date", None
        if response.status == 200 and isinstance(code, str) and SHARE.fullmatch(code):
            return "detected", code
        return "unavailable", None
    except (ValueError, KeyError, TypeError, RecursionError, OSError, http.client.HTTPException):
        return "unavailable", None
    finally:
        conn.close()


@sensitive_variables()
def _grant_data(grant):
    try:
        data = json.loads(_cipher(grant.user_id, grant.steam_id).decrypt(grant.sealed.encode()))
        if (isinstance(data, dict) and isinstance(data.get("permission"), str) and AUTH.fullmatch(data["permission"])
                and isinstance(data.get("known"), str) and SHARE.fullmatch(data["known"])):
            return data
    except (InvalidToken, ValueError, RecursionError):
        pass
    return None


def _status(grant=None, *, verified=False):
    result = {"configured": _configured(), "verified": verified}
    if grant is not None:
        result.update(detected=grant.detected, last_checked_at=grant.last_checked_at,
                      discovery_status=grant.discovery_status)
    return result


@sensitive_variables()
def _discover(user_id):
    """Advance only after an authoritative response, and discard stale work after unlink/regrant."""
    lock = f"steam-history:sync:{user_id}"
    if not cache.add(lock, 1, 60):
        return None, "sync_in_progress"
    try:
        grant = SteamHistoryAccess.objects.filter(user_id=user_id, user__is_active=True,
                                                   steam_id=F("user__steam_id")).first()
        return _advance(grant) if grant else (None, "access_required")
    finally:
        cache.delete(lock)


@sensitive_variables()
def _advance(grant):
    data = _grant_data(grant)
    status = "invalid_grant"
    detected = 0
    if data:
        known = data.get("cursor", data["known"])
        recent = data.get("recent", [known])
        deadline = monotonic() + DISCOVERY_TIMEOUT
        status = "batch_limit"
        for _ in range(MAX_STEPS):
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            outcome, code = _next_code(grant.steam_id, data["permission"], known, timeout=min(10, remaining))
            if outcome != "detected":
                status = outcome
                break
            if code in recent:
                status = "unavailable"
                break
            known = code
            recent.append(code)
            detected += 1
    sealed = grant.sealed
    if detected:
        data.update(cursor=known, recent=recent[-32:])
        sealed = _cipher(grant.user_id, grant.steam_id).encrypt(json.dumps(data).encode()).decode()
    with transaction.atomic():
        if not User.objects.select_for_update().filter(pk=grant.user_id, is_active=True, steam_id=grant.steam_id).first():
            return None, "access_changed"
        grant.detected += detected
        grant.discovery_status = status
        cursor_before = grant.last_checked_at
        grant.last_checked_at = timezone.now()
        if not SteamHistoryAccess.objects.filter(pk=grant.pk, sealed=grant.sealed, verified_at=grant.verified_at,
                                                 last_checked_at=cursor_before).update(
            sealed=sealed, detected=grant.detected, last_checked_at=grant.last_checked_at, discovery_status=status,
        ):
            return None, "access_changed"
    return grant, status


@shared_task(name="matches.steam_access.discover_steam_history", ignore_result=True)
def discover_steam_history():
    if not _configured() or not getattr(settings, "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED", False):
        return
    cutoff = timezone.now() - timedelta(minutes=5)
    eligible = SteamHistoryAccess.objects.filter(steam_id=F("user__steam_id"), user__is_active=True).exclude(
        discovery_status__in=GRANT_ERRORS,
    ).filter(Q(last_checked_at__isnull=True) | Q(last_checked_at__lt=cutoff))
    for user_id in list(eligible.order_by(F("last_checked_at").asc(nulls_first=True), "pk")
                        .values_list("user_id", flat=True)[:POLL_BATCH]):
        _, status = _discover(user_id)
        if status == "rate_limited":
            break


class _GrantThrottle(UserRateThrottle):
    scope = "steam_history_grant"
    rate = "10/hour"


class _SyncThrottle(UserRateThrottle):
    scope = "steam_history_sync"
    rate = "10/hour"


class SteamAccessView(APIView):
    parser_classes = [JSONParser]

    def get_throttles(self):
        return [_GrantThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        user = request.user
        grant = SteamHistoryAccess.objects.filter(user=user, steam_id=user.steam_id, user__steam_id=user.steam_id).first()
        return Response(_status(grant, verified=bool(grant and _grant_data(grant))), headers=PRIVATE)

    @sensitive_variables()
    def post(self, request):
        if not _configured():
            return Response({"code": "not_configured"}, status=503, headers=PRIVATE)
        steam_id = request.user.steam_id
        if not re.fullmatch(r"7656[0-9]{13}", steam_id or ""):
            return Response({"code": "steam_required"}, status=400, headers=PRIVATE)
        data = request.data
        if not isinstance(data, dict) or set(data) != {"permission", "known"} or not all(
            isinstance(v, str) for v in data.values()
        ):
            return Response({"code": "invalid_input"}, status=400, headers=PRIVATE)
        permission, known = data["permission"].strip(), data["known"].strip()
        if not AUTH.fullmatch(permission) or not SHARE.fullmatch(known):
            return Response({"code": "invalid_input"}, status=400, headers=PRIVATE)

        # Do not hold a user lock during the network request. A concurrent unlink,
        # revocation or replacement of an existing grant must win over a stale response.
        owner = request.user.pk
        grants = SteamHistoryAccess.objects.filter(user_id=owner)
        previous = grants.values_list("verified_at", flat=True).first()
        outcome, _ = _next_code(steam_id, permission, known)
        if outcome not in ("detected", "up_to_date"):
            error = outcome
            status = {"rate_limited": 429, "unavailable": 503}.get(error, 400)
            return Response({"code": error}, status=status, headers=PRIVATE)
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=owner, is_active=True, steam_id=steam_id).first()
            if not user or previous != grants.values_list("verified_at", flat=True).first():
                return Response({"code": "access_changed"}, status=409, headers=PRIVATE)
            current = grants.filter(steam_id=steam_id).first()
            current_data = _grant_data(current) if current else None
            preserve = current_data and known in (current_data["known"], current_data.get("cursor"))
            payload = {**current_data, "permission": permission} if preserve else {"permission": permission, "known": known}
            sealed = _cipher(owner, steam_id).encrypt(json.dumps(payload).encode()).decode()
            grant, _ = grants.update_or_create(user_id=owner, defaults={
                "steam_id": steam_id, "sealed": sealed, "last_checked_at": None,
                "detected": current.detected if preserve else 0,
                "discovery_status": "never",
            })
        return Response(_status(grant, verified=True), headers=PRIVATE)

    @transaction.atomic
    def delete(self, request):
        User.objects.select_for_update().only("pk").get(pk=request.user.pk)
        SteamHistoryAccess.objects.filter(user=request.user).delete()
        return Response({"configured": _configured(), "verified": False}, headers=PRIVATE)


class SteamSyncView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [_SyncThrottle]

    def post(self, request):
        if not _configured():
            return Response({"code": "not_configured"}, status=503, headers=PRIVATE)
        if request.data != {}:
            return Response({"code": "invalid_input"}, status=400, headers=PRIVATE)
        grant, outcome = _discover(request.user.pk)
        if grant is None:
            return Response({"code": outcome}, status=404 if outcome == "access_required" else 409, headers=PRIVATE)
        result = _status(grant, verified=outcome != "invalid_grant")
        status = {"rate_limited": 429, "unavailable": 503}.get(outcome)
        if status:
            result["code"] = outcome
        return Response(result, status=status or 200, headers=PRIVATE)
