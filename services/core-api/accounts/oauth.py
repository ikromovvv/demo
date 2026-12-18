"""Sign in with Google or Discord (OAuth 2.0 authorization code + PKCE; spec §5.1).

Identity only, like Steam and FACEIT: DemoLens never sees the provider password and asks for the minimum (Google: openid, email,
profile; Discord: identify, email). Same shape as accounts/faceit.py:

1. POST /auth/oauth/<provider>/start -> {url}. The PKCE verifier stays server-side (cache) under a random nonce; the signed `state`
   carries the nonce, the user id when linking, and `next`. The nonce is also set as an HttpOnly cookie, and the callback requires
   both: a response meant for someone else's browser (login CSRF) is refused.
2. Browser -> provider -> GET /auth/oauth/<provider>/callback?code&state. Code exchanged server-side, userinfo read, then link or
   sign in or create.
3. Redirect to FRONTEND_URL/auth/callback?code=... and POST /auth/exchange {code} -> {token}: tokens never travel in URLs.

Rules: accounts are never merged by email (that would let anyone claim an account by registering a provider with its address); a
new account takes the provider's email only when the provider verified it and nobody else has it. Linking needs a signed-in user
(it is in the signed state). The shared exchange endpoint checks DemoLens 2FA before creating a session. The redirect URI must be on the SAME origin as the web app (so the cookie arrives): register
{web origin}/api/v1/auth/oauth/<provider>/callback with the provider.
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
from django.db import IntegrityError, transaction
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import OAuthIdentity, User
from .serializers import MeSerializer
from . import mobile_auth
from .steam import _frontend, _safe_next, _unique_username, issue_login_code

STATE_SALT = "demolens.oauth.state"
STATE_MAX_AGE = 600
COOKIE = "dl_oauth"

PROVIDERS = {
    "google": {
        "label": "Google", "authorize": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
        "userinfo": "https://openidconnect.googleapis.com/v1/userinfo", "scope": "openid email profile", "extra": {"prompt": "select_account"},
    },
    "discord": {
        "label": "Discord", "authorize": "https://discord.com/oauth2/authorize", "token": "https://discord.com/api/oauth2/token",
        "userinfo": "https://discord.com/api/users/@me", "scope": "identify email", "extra": {"prompt": "consent"},
    },
}


def _creds(provider: str) -> tuple[str, str]:
    p = provider.upper()
    return getattr(settings, f"{p}_CLIENT_ID", ""), getattr(settings, f"{p}_CLIENT_SECRET", "")


def configured(provider: str) -> bool:
    return provider in PROVIDERS and all(_creds(provider))


def callback_url(provider: str) -> str:
    return getattr(settings, f"{provider.upper()}_REDIRECT_URI", "") or f"{settings.PUBLIC_API_URL.rstrip('/')}/api/v1/auth/oauth/{provider}/callback"


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def build_authorize_url(provider: str, state: str, verifier: str) -> str:
    cfg = PROVIDERS[provider]
    params = {
        "response_type": "code", "client_id": _creds(provider)[0], "redirect_uri": callback_url(provider), "scope": cfg["scope"], "state": state,
        "code_challenge": _b64url(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256", **cfg["extra"],
    }
    return f"{cfg['authorize']}?{urllib.parse.urlencode(params)}"


def _json(req: urllib.request.Request, timeout=10) -> dict:
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https provider URLs)
        return json.loads(resp.read(65536).decode("utf-8"))


def exchange_code(provider: str, code: str, verifier: str) -> str:
    cid, secret = _creds(provider)
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "code_verifier": verifier, "redirect_uri": callback_url(provider),
                                   "client_id": cid, "client_secret": secret}).encode()
    req = urllib.request.Request(PROVIDERS[provider]["token"], data=body, headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", "User-Agent": "DemoLens (+oauth)"})
    try:
        token = _json(req).get("access_token")
    except urllib.error.HTTPError as exc:
        raise ValueError(f"{PROVIDERS[provider]['label']} did not accept the sign-in.") from exc
    if not token:
        raise ValueError(f"{PROVIDERS[provider]['label']} did not return an access token.")
    return token


def fetch_userinfo(provider: str, access_token: str) -> dict:
    """-> {id, name, email}; email only when the provider says it is verified."""
    info = _json(urllib.request.Request(PROVIDERS[provider]["userinfo"], headers={"Authorization": f"Bearer {access_token}", "User-Agent": "DemoLens (+oauth)"}))
    if provider == "google":
        sub, name, email = info.get("sub"), info.get("name") or (info.get("email") or "").split("@")[0], info.get("email") if info.get("email_verified") else None
    else:
        sub, name, email = info.get("id"), info.get("global_name") or info.get("username"), info.get("email") if info.get("verified") else None
    if not sub:
        raise ValueError(f"{PROVIDERS[provider]['label']} did not return an account id.")
    return {"id": str(sub), "name": str(name or "")[:64], "email": email}


@transaction.atomic
def link_or_login(provider: str, info: dict, link_user_id: int | None) -> User:
    owner = OAuthIdentity.objects.select_related("user").filter(provider=provider, subject=info["id"]).first()
    label = PROVIDERS[provider]["label"]
    if link_user_id is not None:
        user = User.objects.select_for_update().get(pk=link_user_id)
        if owner and owner.user_id != user.pk:
            raise ValueError(f"This {label} account is already linked to another DemoLens account.")
        if OAuthIdentity.objects.filter(user=user, provider=provider).exclude(subject=info["id"]).exists():
            raise ValueError(f"Your account is already linked to a different {label} account. Unlink it first.")
    elif owner:
        if not owner.user.is_active:
            raise ValueError("This account is suspended.")
        user = owner.user
    else:
        email = info["email"]
        if email and User.objects.filter(email__iexact=email).exists():
            email = None  # never merge by email
        user = User(username=_unique_username(info["name"] or f"{provider}_{info['id'][:6]}"), email=email, email_verified=bool(email))
        user.set_unusable_password()
        user.save()
    try:
        with transaction.atomic():
            OAuthIdentity.objects.update_or_create(provider=provider, subject=info["id"], defaults={"user": user, "display": info["name"]})
    except IntegrityError:
        raise ValueError(f"This {label} account is already linked to another DemoLens account.")
    return user


def other_ways(user, excluding: str) -> bool:
    """True if the account can still sign in without `excluding` (a password, Steam, FACEIT, or another provider)."""
    return bool(user.has_usable_password() or (excluding != "steam" and user.steam_id) or (excluding != "faceit" and user.faceit_id)
                or OAuthIdentity.objects.filter(user=user).exclude(provider=excluding).exists())


class ProvidersView(APIView):
    """GET → which providers are set up on this server, so the UI only shows working buttons."""
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response({p: configured(p) for p in PROVIDERS})


class StartView(APIView):
    """Anonymous = sign in. With a token = link the provider to the current account."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request, provider):
        if provider not in PROVIDERS:
            return Response(status=404)
        if not configured(provider):
            return Response({"detail": f"{PROVIDERS[provider]['label']} sign-in is not configured on this server.", "code": "oauth_not_configured"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        nonce, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(48)
        uid = request.user.pk if request.user.is_authenticated else None
        cache.set(f"oauth-pkce:{nonce}", verifier, STATE_MAX_AGE)
        state = signing.dumps({"u": uid, "n": _safe_next(request.data.get("next")), "r": nonce, "p": provider}, salt=STATE_SALT)
        resp = Response({"url": build_authorize_url(provider, state, verifier)})
        resp.set_cookie(COOKIE, nonce, max_age=STATE_MAX_AGE, httponly=True, samesite="Lax", secure=not settings.DEBUG, path="/api/v1/auth/oauth/")
        return resp


class CallbackView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []

    def get(self, request, provider):
        if provider not in PROVIDERS:
            return Response(status=404)
        q = request.GET
        try:
            st = signing.loads(q.get("state", ""), salt=STATE_SALT, max_age=STATE_MAX_AGE)
        except signing.BadSignature:
            return _frontend("/auth/callback", error="Sign-in link expired. Please try again.")
        if "mobile" in st:
            verifier = mobile_auth.claim_browser(request, st, provider)
            if not verifier or len(q.getlist("code")) != 1 or not q["code"] or q.get("error") or (st.get("p") != provider):
                return mobile_auth.complete(st)
            try:
                user = link_or_login(provider, fetch_userinfo(provider, exchange_code(provider, q["code"], verifier)), None)
            except Exception:
                return mobile_auth.complete(st)
            return mobile_auth.complete(st, user)
        nxt = st.get("n", "/matches")
        label = PROVIDERS[provider]["label"]
        if st.get("p") != provider:
            return _frontend("/auth/callback", error="Unexpected sign-in provider.", next=nxt)
        if q.get("error"):
            return _frontend("/auth/callback", error=f"{label} sign-in was cancelled.", next=nxt)
        nonce = st.get("r")
        verifier = cache.get(f"oauth-pkce:{nonce}")
        cache.delete(f"oauth-pkce:{nonce}")  # one-time: replays fail here
        if not nonce or request.COOKIES.get(COOKIE) != nonce:
            return _frontend("/auth/callback", error="This sign-in was not started in this browser. Please try again.", next=nxt)
        if not verifier or not q.get("code"):
            return _frontend("/auth/callback", error="This sign-in response was already used.", next=nxt)
        try:
            user = link_or_login(provider, fetch_userinfo(provider, exchange_code(provider, q["code"], verifier)), st.get("u"))
        except ValueError as exc:
            return _frontend("/auth/callback", error=str(exc), next=nxt)
        except Exception:
            return _frontend("/auth/callback", error=f"Could not reach {label}. Please try again.", next=nxt)
        resp = _frontend("/auth/callback", code=issue_login_code(user), next=nxt, linked="1" if st.get("u") else "0")
        resp.delete_cookie(COOKIE, path="/api/v1/auth/oauth/")
        return resp


class UnlinkView(APIView):
    @transaction.atomic
    def post(self, request, provider):
        if provider not in PROVIDERS:
            return Response(status=404)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not other_ways(user, provider):
            return Response({"detail": f"{PROVIDERS[provider]['label']} is your only way to sign in. Set a password or link another account first.", "code": "last_method"}, status=400)
        OAuthIdentity.objects.filter(user=user, provider=provider).delete()
        return Response(MeSerializer(user).data)
