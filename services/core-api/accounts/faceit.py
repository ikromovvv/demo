"""Sign in with FACEIT (FACEIT Connect: OAuth 2.0 authorization code + PKCE).

Like Steam, this is identity only. DemoLens never sees the FACEIT password; it gets the
FACEIT player id and nickname. When FACEIT_API_KEY is set, the public FACEIT Data API is
also asked for the player's CS2 SteamID64, so "YOU" works in uploaded demos without a
separate Steam sign-in.

Flow
1. POST /auth/faceit/start  -> {url}. The PKCE verifier stays server-side (cache), keyed by
                                a random state that is also signed (user id for linking, next).
2. Browser -> accounts.faceit.com -> GET /auth/faceit/callback?code=…&state=…
   We exchange the code server-side (client_secret_basic + code_verifier), read userinfo,
   then link to the account in `state` or log in / create the FACEIT user.
3. Redirect to FRONTEND_URL/auth/callback?code=… and POST /auth/exchange {code} -> {token},
   exactly like Steam: tokens never travel in URLs.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import User
from .serializers import MeSerializer
from . import mobile_auth
from .steam import _frontend, _safe_next, _unique_username, claim_match_stats, issue_login_code

AUTHORIZE_URL = "https://accounts.faceit.com"
TOKEN_URL = "https://api.faceit.com/auth/v1/oauth/token"
USERINFO_URL = "https://api.faceit.com/auth/v1/resources/userinfo"
ISSUER = "https://api.faceit.com/auth"
DATA_API = "https://open.faceit.com/data/v4/players/"
STATE_SALT = "demolens.faceit.state"
STATE_MAX_AGE = 600


def configured() -> bool:
    return bool(settings.FACEIT_CLIENT_ID and settings.FACEIT_CLIENT_SECRET)


def callback_url() -> str:
    # FACEIT only accepts https redirect URIs, so local dev goes through the web app's https proxy.
    return settings.FACEIT_REDIRECT_URI or f"{settings.PUBLIC_API_URL.rstrip('/')}/api/v1/auth/faceit/callback"


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def build_authorize_url(state: str, verifier: str) -> str:
    params = {
        "response_type": "code",
        "client_id": settings.FACEIT_CLIENT_ID,
        "redirect_uri": callback_url(),
        "redirect_popup": "true",  # full-page redirect instead of FACEIT's popup mode
        "scope": "openid profile email",
        "state": state,
        "code_challenge": _b64url(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


def _json(req: urllib.request.Request, timeout=10) -> dict:
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https FACEIT URLs)
        return json.loads(resp.read(65536).decode("utf-8"))


def exchange_code(code: str, verifier: str) -> str:
    """Returns the access token. Raises ValueError when FACEIT refuses."""
    basic = base64.b64encode(f"{settings.FACEIT_CLIENT_ID}:{settings.FACEIT_CLIENT_SECRET}".encode()).decode()
    body = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": code, "code_verifier": verifier, "redirect_uri": callback_url(),
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=body, headers={
        "Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        token = _json(req).get("access_token")
    except urllib.error.HTTPError as exc:
        raise ValueError("FACEIT did not accept the sign-in.") from exc
    if not token:
        raise ValueError("FACEIT did not return an access token.")
    return token


def fetch_userinfo(access_token: str) -> dict:
    info = _json(urllib.request.Request(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}))
    pid = info.get("guid") or info.get("sub")
    if not pid:
        raise ValueError("FACEIT did not return a player id.")
    return {
        "id": str(pid),
        "nickname": info.get("nickname") or "",
        "email": info.get("email") if info.get("email_verified") else None,
    }


def fetch_steam_id(faceit_id: str) -> str | None:
    """CS2 SteamID64 from the FACEIT Data API (FACEIT itself requires a linked Steam account)."""
    if not settings.FACEIT_API_KEY:
        return None
    req = urllib.request.Request(DATA_API + urllib.parse.quote(faceit_id),
                                 headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    try:
        data = _json(req, timeout=5)
    except Exception:
        return None
    sid = (data.get("games", {}).get("cs2", {}) or {}).get("game_player_id") or data.get("steam_id_64")
    return sid if isinstance(sid, str) and sid.isdigit() and sid.startswith("7656119") else None


@transaction.atomic
def link_or_login(info: dict, link_user_id: int | None, steam_id: str | None) -> User:
    fid = info["id"]
    owner = User.objects.select_for_update().filter(faceit_id=fid).first()
    if link_user_id is not None:
        user = User.objects.select_for_update().get(pk=link_user_id)
        if owner and owner.pk != user.pk:
            raise ValueError("This FACEIT account is already linked to another DemoLens account.")
        if user.faceit_id and user.faceit_id != fid:
            raise ValueError("Your account is already linked to a different FACEIT account. Unlink it first.")
    elif owner:
        user = owner
    else:
        email = info["email"]
        if email and User.objects.filter(email__iexact=email).exists():
            email = None  # never merge accounts by email: that would let anyone claim an account
        user = User(username=_unique_username(info["nickname"] or f"faceit_{fid[:6]}"), email=email)
        user.set_unusable_password()
    user.faceit_id = fid
    user.faceit_nickname = info["nickname"][:64]
    # Fill the SteamID from FACEIT only when nobody else has claimed it.
    if steam_id and not user.steam_id and not User.objects.filter(steam_id=steam_id).exclude(pk=user.pk).exists():
        user.steam_id = steam_id
    user.save()
    claim_match_stats(user)
    return user


class FaceitStartView(APIView):
    """Anonymous = sign in with FACEIT. With a token = link FACEIT to the current account."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request):
        if not configured():
            return Response({"detail": "FACEIT sign-in is not configured on this server.", "code": "faceit_not_configured"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        nonce, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(48)
        uid = request.user.pk if request.user.is_authenticated else None
        cache.set(f"faceit-pkce:{nonce}", verifier, STATE_MAX_AGE)
        state = signing.dumps({"u": uid, "n": _safe_next(request.data.get("next")), "r": nonce}, salt=STATE_SALT)
        return Response({"url": build_authorize_url(state, verifier)})


class FaceitCallbackView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        q = request.GET
        try:
            st = signing.loads(q.get("state", ""), salt=STATE_SALT, max_age=STATE_MAX_AGE)
        except signing.BadSignature:
            return _frontend("/auth/callback", error="Sign-in link expired. Please try again.")
        if "mobile" in st:
            verifier = mobile_auth.claim_browser(request, st, "faceit")
            if not verifier or len(q.getlist("code")) != 1 or not q["code"] or q.get("error") or (q.get("iss") and q.get("iss") != ISSUER):
                return mobile_auth.complete(st)
            try:
                info = fetch_userinfo(exchange_code(q["code"], verifier))
                user = link_or_login(info, None, fetch_steam_id(info["id"]))
            except Exception:
                return mobile_auth.complete(st)
            return mobile_auth.complete(st, user)
        nxt = st.get("n", "/matches")
        if q.get("error"):
            return _frontend("/auth/callback", error="FACEIT sign-in was cancelled.", next=nxt)
        if q.get("iss") and q.get("iss") != ISSUER:
            return _frontend("/auth/callback", error="Unexpected sign-in provider.", next=nxt)
        verifier = cache.get(f"faceit-pkce:{st.get('r')}")
        cache.delete(f"faceit-pkce:{st.get('r')}")  # one-time: replays fail here
        if not verifier or not q.get("code"):
            return _frontend("/auth/callback", error="This sign-in response was already used.", next=nxt)
        try:
            info = fetch_userinfo(exchange_code(q["code"], verifier))
            user = link_or_login(info, st.get("u"), fetch_steam_id(info["id"]))
        except ValueError as exc:
            return _frontend("/auth/callback", error=str(exc), next=nxt)
        except Exception:
            return _frontend("/auth/callback", error="Could not reach FACEIT. Please try again.", next=nxt)
        return _frontend("/auth/callback", code=issue_login_code(user), next=nxt, linked="1" if st.get("u") else "0")


class FaceitUnlinkView(APIView):
    @transaction.atomic
    def post(self, request):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        from .oauth import other_ways

        if not other_ways(user, "faceit"):
            return Response({"detail": "FACEIT is your only way to sign in. Link Steam or set a password first."},
                            status=status.HTTP_400_BAD_REQUEST)
        user.faceit_id = None
        user.faceit_nickname = ""
        user.save(update_fields=["faceit_id", "faceit_nickname"])
        return Response(MeSerializer(user).data)
