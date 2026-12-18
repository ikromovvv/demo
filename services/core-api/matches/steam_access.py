"""Verify one owner's CS2 history permission. No polling, import or cursor advancement."""
import base64
import hmac
import http.client
import json
import re
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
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


def _configured():
    return bool(re.fullmatch(r"[0-9a-fA-F]{32}", settings.STEAM_WEB_API_KEY or ""))


def _cipher(user_id, steam_id):
    context = f"demolens.steam-history.v1:{user_id}:{steam_id}".encode()
    key = hmac.digest(settings.SECRET_KEY.encode(), context, "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


@sensitive_variables()
def _verify(steam_id, permission, known):
    """Mirror scripts/steam_history.py over a fixed TLS host. Never follow redirects or relay provider text."""
    query = urlencode(dict(steamid=steam_id, key=settings.STEAM_WEB_API_KEY, steamidkey=permission, knowncode=known))
    conn = http.client.HTTPSConnection("api.steampowered.com", timeout=10)
    try:
        conn.request("GET", "/ICSGOPlayers_730/GetNextMatchSharingCode/v1/?" + query)
        response = conn.getresponse()
        if response.status not in (200, 202):
            return {400: "invalid_input", 401: "denied", 403: "denied", 412: "check_known_code",
                    429: "rate_limited"}.get(response.status, "unavailable")
        body = response.read(4097)
        if len(body) > 4096:
            return "unavailable"
        code = json.loads(body)["result"]["nextcode"]
        if code == "n/a" or (response.status == 200 and isinstance(code, str) and SHARE.fullmatch(code)):
            return None
        return "unavailable"
    except (ValueError, KeyError, TypeError, RecursionError, OSError, http.client.HTTPException):
        return "unavailable"
    finally:
        conn.close()


class _GrantThrottle(UserRateThrottle):
    scope = "steam_history_grant"
    rate = "10/hour"


class SteamAccessView(APIView):
    parser_classes = [JSONParser]

    def get_throttles(self):
        return [_GrantThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        user = request.user
        grant = SteamHistoryAccess.objects.filter(user=user, steam_id=user.steam_id, user__steam_id=user.steam_id).first()
        verified = False
        if grant:
            try:
                _cipher(user.pk, grant.steam_id).decrypt(grant.sealed.encode())
                verified = True
            except InvalidToken:
                pass
        return Response({"configured": _configured(), "verified": verified}, headers=PRIVATE)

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
        error = _verify(steam_id, permission, known)
        if error:
            status = {"rate_limited": 429, "unavailable": 503}.get(error, 400)
            return Response({"code": error}, status=status, headers=PRIVATE)
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=owner, is_active=True, steam_id=steam_id).first()
            if not user or previous != grants.values_list("verified_at", flat=True).first():
                return Response({"code": "access_changed"}, status=409, headers=PRIVATE)
            payload = json.dumps({"permission": permission, "known": known}).encode()
            sealed = _cipher(owner, steam_id).encrypt(payload).decode()
            grants.update_or_create(user_id=owner, defaults={"steam_id": steam_id, "sealed": sealed})
        return Response({"configured": True, "verified": True}, headers=PRIVATE)

    @transaction.atomic
    def delete(self, request):
        User.objects.select_for_update().only("pk").get(pk=request.user.pk)
        SteamHistoryAccess.objects.filter(user=request.user).delete()
        return Response({"configured": _configured(), "verified": False}, headers=PRIVATE)
