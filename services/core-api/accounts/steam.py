"""Steam sign-in via OpenID 2.0 (spec §5.1).

Identity ONLY: proves the user controls a SteamID64. It grants no Game Coordinator access
and no demo retrieval rights, and DemoLens never sees a Steam password.

Flow
1. POST /auth/steam/start      -> {url}. Optional token = "link to my account". A signed `state`
                                  (user id, next path, expiry) rides in return_to.
2. Browser -> Steam -> GET /auth/steam/callback?state=…&openid.*
   We re-check the assertion directly with Steam (check_authentication), validate
   endpoint, return_to, claimed_id format and nonce reuse, then either link the SteamID
   to the account in `state` or log in / create the Steam user.
3. Redirect to FRONTEND_URL/auth/steam?code=…  (one-time, 2-minute code, NOT the token)
4. POST /auth/exchange (or /auth/steam/exchange) {code, otp?} -> {token}. Tokens never travel in URLs.
"""
from __future__ import annotations

import json
import re
import secrets
import urllib.parse
import urllib.request
from collections.abc import Mapping

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponseRedirect
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from django.utils.crypto import constant_time_compare

from . import mobile_auth
from .models import User
from .security import login_check
from .serializers import MeSerializer

STEAM_OPENID = "https://steamcommunity.com/openid/login"
OPENID_NS = "http://specs.openid.net/auth/2.0"
CLAIMED_ID_RE = re.compile(r"^https://steamcommunity\.com/openid/id/(7656119\d{10})$")
STATE_SALT = "demolens.steam.state"
STATE_MAX_AGE = 600
CODE_TTL = 120
NONCE_TTL = 3600


def callback_url() -> str:
    return f"{settings.PUBLIC_API_URL.rstrip('/')}/api/v1/auth/steam/callback"


def _safe_next(path: str | None) -> str:
    # Only same-site relative paths: never redirect to an attacker-chosen host.
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/matches"
    return path[:200]


def _return_to(state: str) -> str:
    return f"{callback_url()}?{urllib.parse.urlencode({'state': state})}"


def build_login_url(state: str) -> str:
    return_to = _return_to(state)
    params = {
        "openid.ns": OPENID_NS,
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to,
        "openid.realm": settings.PUBLIC_API_URL.rstrip("/") + "/",
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    return f"{STEAM_OPENID}?{urllib.parse.urlencode(params)}"


def verify_with_steam(params: dict[str, str]) -> bool:
    """Ask Steam to confirm the signed assertion (stateless OpenID verification)."""
    data = {k: v for k, v in params.items() if k.startswith("openid.")}
    data["openid.mode"] = "check_authentication"
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(STEAM_OPENID, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 (fixed https Steam URL)
        text = resp.read(4096).decode("utf-8", "replace")
    return "is_valid:true" in text.splitlines()


def validate_assertion(params: dict[str, str]) -> str:
    """Returns the SteamID64 or raises ValueError. Network check is last."""
    if params.get("openid.mode") != "id_res":
        raise ValueError("Steam sign-in was cancelled.")
    if params.get("openid.op_endpoint") != STEAM_OPENID:
        raise ValueError("Unexpected OpenID provider.")
    return_to = params.get("openid.return_to", "")
    required = {"op_endpoint", "return_to", "response_nonce", "claimed_id", "identity"}
    if return_to != _return_to(params.get("state", "")) or not required.issubset(params.get("openid.signed", "").split(",")):
        raise ValueError("return_to mismatch.")
    claimed, identity = params.get("openid.claimed_id", ""), params.get("openid.identity", "")
    m = CLAIMED_ID_RE.match(claimed)
    if not m or claimed != identity:
        raise ValueError("Invalid Steam identity.")
    nonce = params.get("openid.response_nonce", "")
    if not nonce or not cache.add(f"steam-nonce:{nonce}", 1, NONCE_TTL):
        raise ValueError("This sign-in response was already used.")
    if not verify_with_steam(params):
        raise ValueError("Steam could not confirm this sign-in.")
    return m.group(1)


def fetch_persona(steam_id: str) -> str | None:
    """Optional: display name via Steam Web API when STEAM_WEB_API_KEY is configured."""
    key = settings.STEAM_WEB_API_KEY
    if not key:
        return None
    url = ("https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/?"
           + urllib.parse.urlencode({"key": key, "steamids": steam_id}))
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
            players = json.load(resp).get("response", {}).get("players", [])
        return players[0].get("personaname") if players else None
    except Exception:
        return None


def _unique_username(base: str) -> str:
    base = re.sub(r"[^\w.@+-]", "", base)[:140] or "player"
    name, i = base, 1
    while User.objects.filter(username__iexact=name).exists():
        i += 1
        name = f"{base}{i}"
    return name


@transaction.atomic
def link_or_login(steam_id: str, link_user_id: int | None) -> User:
    owner = User.objects.select_for_update().filter(steam_id=steam_id).first()
    if link_user_id is not None:
        user = User.objects.select_for_update().get(pk=link_user_id)
        if owner and owner.pk != user.pk:
            raise ValueError("This Steam account is already linked to another DemoLens account.")
        if user.steam_id and user.steam_id != steam_id:
            raise ValueError("Your account is already linked to a different Steam account. Unlink it first.")
        user.steam_id = steam_id
        user.save(update_fields=["steam_id"])
    elif owner:
        user = owner
    else:
        user = User(username=_unique_username(fetch_persona(steam_id) or f"steam_{steam_id[-6:]}"),
                    steam_id=steam_id, email=None)
        user.set_unusable_password()
        user.save()
    claim_match_stats(user)
    return user


def claim_match_stats(user: User) -> int:
    """Attach already-analyzed player rows with this SteamID to the user (shows "YOU", own stats)."""
    from matches.models import PlayerMatchStat

    if not user.steam_id:
        return 0
    return PlayerMatchStat.objects.filter(steamid=user.steam_id, user__isnull=True).update(user=user)


def issue_login_code(user: User) -> str:
    """Issue a one-time, short-lived code after a provider callback."""
    code = secrets.token_urlsafe(32)
    cache.set(f"login-code:{code}", user.pk, CODE_TTL)
    return code


def _frontend(path: str, **query) -> HttpResponseRedirect:
    return HttpResponseRedirect(f"{settings.FRONTEND_URL.rstrip('/')}{path}?{urllib.parse.urlencode(query)}")


class SteamStartView(APIView):
    """Anonymous = sign in with Steam. With a token = link Steam to the current account."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request):
        uid = request.user.pk if request.user.is_authenticated else None
        state = signing.dumps({"u": uid, "n": _safe_next(request.data.get("next")), "r": secrets.token_hex(8)}, salt=STATE_SALT)
        return Response({"url": build_login_url(state)})


class SteamCallbackView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        params = {k: v for k, v in request.GET.items()}
        try:
            st = signing.loads(params.get("state", ""), salt=STATE_SALT, max_age=STATE_MAX_AGE)
        except signing.BadSignature:
            return _frontend("/auth/callback", error="Sign-in link expired. Please try again.")
        if "mobile" in st and not mobile_auth.claim_browser(request, st, "steam"):
            return mobile_auth.complete(st)

        try:
            steam_id = validate_assertion(params)
            user = link_or_login(steam_id, st.get("u"))
        except ValueError as exc:
            if "mobile" in st:
                return mobile_auth.complete(st)
            return _frontend("/auth/callback", error=str(exc), next=st.get("n", "/matches"))
        except Exception:  # Steam unreachable etc.
            if "mobile" in st:
                return mobile_auth.complete(st)
            return _frontend("/auth/callback", error="Could not reach Steam. Please try again.", next=st.get("n", "/matches"))
        if "mobile" in st:
            return mobile_auth.complete(st, user)
        return _frontend("/auth/callback", code=issue_login_code(user), next=st.get("n", "/matches"), linked="1" if st.get("u") else "0")


class SteamExchangeView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [AnonRateThrottle]

    @transaction.atomic
    def post(self, request):
        invalid = ValidationError({"detail": "Invalid or expired sign-in code."})
        code = request.data.get("code") if isinstance(request.data, Mapping) else None
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
            raise invalid
        if "verifier" in request.data:
            verifier = request.data["verifier"]
            if not settings.MOBILE_SOCIAL_ENABLED or not mobile_auth.token_shape(verifier):
                raise invalid
            key = f"mobile-code:{code}"
            ticket = cache.get(key)
            if not ticket or not constant_time_compare(mobile_auth.challenge_for(verifier), ticket[1]):
                raise invalid
            uid = ticket[0]
        else:
            key = f"login-code:{code}"
            ticket = uid = cache.get(key)
            if uid is None:
                raise invalid
        user = User.objects.select_for_update().filter(pk=uid, is_active=True).first()
        if user is None:
            cache.delete(key)
            raise invalid
        # A request that waited for this user must recheck before spending a second factor.
        if cache.get(key) != ticket:
            raise invalid
        login_check(user, request.data.get("otp"))
        # Claim only after 2FA succeeds. An expired or already removed code never creates a session.
        if not cache.delete(key):
            raise invalid
        from . import sessions

        raw = sessions.issue(request, user)
        response = Response({"token": raw, "user": MeSerializer(user).data})
        response["Cache-Control"] = "no-store"
        return response


class SteamUnlinkView(APIView):
    @transaction.atomic
    def post(self, request):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        from .oauth import other_ways

        if not other_ways(user, "steam"):
            return Response({"detail": "Set a password first: Steam is your only way to sign in."}, status=status.HTTP_400_BAD_REQUEST)
        from matches.models import PlayerMatchStat, SteamHistoryAccess

        PlayerMatchStat.objects.filter(user=user).update(user=None)
        SteamHistoryAccess.objects.filter(user=user).delete()
        user.steam_id = None
        user.save(update_fields=["steam_id"])
        return Response(MeSerializer(user).data)
