"""System browser launch and verifier-bound handoff for native sign-in."""
import base64
import hashlib
import re
import secrets
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import HttpResponse
from django.utils.crypto import constant_time_compare
from rest_framework import permissions
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

CALLBACK = "uz.demolens.app://auth/callback"
COOKIE = "dl_mobile_auth"
COOKIE_PATH = "/api/v1/auth/"
BROWSER_TTL = 600
TICKET_TTL = 120
URLSAFE = re.compile(r"[A-Za-z0-9_-]{43}")


def token_shape(value):
    return isinstance(value, str) and bool(URLSAFE.fullmatch(value))


def challenge_for(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def _origin(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.hostname and parsed.username is None:
            return parsed.hostname, parsed.port or 443
    except ValueError:
        pass
    return None


def providers():
    from . import faceit, oauth, steam

    if not settings.MOBILE_SOCIAL_ENABLED:
        return []
    origin = _origin(settings.PUBLIC_API_URL)
    if not origin:
        return []
    available = ["steam"] if _origin(steam.callback_url()) == origin else []
    if faceit.configured() and _origin(faceit.callback_url()) == origin:
        available.append("faceit")
    available.extend(
        name for name in oauth.PROVIDERS
        if oauth.configured(name) and _origin(oauth.callback_url(name)) == origin
    )
    return available


def _secure(response):
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


class MobileAuthView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]
    parser_classes = [JSONParser]


class MobileProvidersView(MobileAuthView):
    def get(self, request):
        return _secure(Response({"providers": providers()}))


class MobileStartView(MobileAuthView):
    def post(self, request):
        payload = request.data
        if not isinstance(payload, dict) or set(payload) != {"provider", "state", "challenge"}:
            raise ValidationError({"detail": "Invalid mobile sign-in request."})
        if payload["provider"] not in providers() or not all(token_shape(payload[key]) for key in ("state", "challenge")):
            raise ValidationError({"detail": "Mobile sign-in is unavailable."})
        ticket = secrets.token_urlsafe(32)
        cache.set(f"mobile-launch:{ticket}", payload, TICKET_TTL)
        return _secure(Response({"ticket": ticket}))


class MobileLaunchView(MobileAuthView):
    def get(self, request):
        from . import faceit, oauth, steam

        tickets = request.query_params.getlist("ticket")
        ticket = tickets[0] if len(tickets) == 1 else None
        key = f"mobile-launch:{ticket}" if token_shape(ticket) else None
        payload = cache.get(key) if key else None
        if not payload or payload["provider"] not in providers() or not cache.delete(key):
            return _secure(HttpResponse("Sign-in link expired. Return to DemoLens and try again.", status=400))

        provider = payload["provider"]
        nonce = secrets.token_urlsafe(32)
        cookie = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        state = {
            "u": None, "n": "/matches", "r": nonce, "p": provider,
            "mobile": payload["state"], "challenge": payload["challenge"],
            "browser": challenge_for(cookie),
        }
        if provider == "steam":
            url = steam.build_login_url(signing.dumps(state, salt=steam.STATE_SALT))
        elif provider == "faceit":
            url = faceit.build_authorize_url(signing.dumps(state, salt=faceit.STATE_SALT), verifier)
        else:
            url = oauth.build_authorize_url(provider, signing.dumps(state, salt=oauth.STATE_SALT), verifier)
        cache.set(f"mobile-browser:{nonce}", verifier, BROWSER_TTL)
        response = _secure(HttpResponse(status=302, headers={"Location": url}))
        response.set_cookie(COOKIE, cookie, max_age=BROWSER_TTL, path=COOKIE_PATH,
                            secure=True, httponly=True, samesite="Lax")
        return response


def claim_browser(request, state, provider):
    """Only the browser that launched this provider may complete the handoff."""
    cookie = request.COOKIES.get(COOKIE)
    if provider not in providers() or state.get("p") != provider or state.get("u") is not None:
        return None
    if len(request.GET.getlist("state")) != 1 or not token_shape(cookie):
        return None
    if not constant_time_compare(challenge_for(cookie), state["browser"]):
        return None
    key = f"mobile-browser:{state['r']}"
    verifier = cache.get(key)
    return verifier if verifier and cache.delete(key) else None


def complete(state, user=None):
    """Only a short-lived code and the initiating app's state go in the callback."""
    from .steam import CODE_TTL

    query = {"state": state["mobile"], "error": "failed"}
    if user is not None:
        code = secrets.token_urlsafe(32)
        cache.set(f"mobile-code:{code}", (user.pk, state["challenge"]), CODE_TTL)
        query = {"state": state["mobile"], "code": code}
    response = _secure(HttpResponse(status=302, headers={"Location": f"{CALLBACK}?{urlencode(query)}"}))
    if user is not None:
        response.set_cookie(COOKIE, "", max_age=0, path=COOKIE_PATH, secure=True, httponly=True, samesite="Lax")
    return response
