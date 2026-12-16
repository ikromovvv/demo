"""DemoLens as an OAuth 2.0 authorisation server for third-party apps (spec §5.12).

Authorisation code flow only, PKCE (S256) required from every client, exact redirect URI match, read-only scopes (the same ones
API keys use). Only hashes of secrets, codes and tokens are stored. Managing apps and giving consent need a normal DemoLens
sign-in; a token or an API key can never do either."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import urllib.parse
from collections.abc import Mapping
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import API_SCOPES, OAuthApp, OAuthCode, OAuthGrant

CODE_TTL = timedelta(minutes=5)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=60)  # since the last refresh
MAX_APPS = 5
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def check_redirect_uri(uri: str) -> str:
    """https, or http only for the developer's own machine. No fragment, no credentials, no wildcard."""
    try:
        u = urllib.parse.urlparse(uri)
        # Accessing port also rejects malformed and out-of-range values.
        u.port
    except ValueError:
        raise ValidationError({"redirect_uris": "Invalid redirect URI."})
    ok = (u.scheme == "https" or (u.scheme == "http" and u.hostname in LOCAL_HOSTS))
    if (not ok or not u.hostname or "#" in uri or u.username is not None or "*" in uri or "\\" in uri
            or len(uri) > 300 or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in uri)):
        raise ValidationError({"redirect_uris": "Each redirect URI must be https (http only for localhost), without #, user names or *."})
    return uri


def _app_name(raw) -> str:
    name = raw.strip() if isinstance(raw, str) else ""
    if not 3 <= len(name) <= 60:
        raise ValidationError({"name": "Name must be 3-60 characters."})
    return name


def _redirect_uris(raw) -> list[str]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= 5 or not all(isinstance(uri, str) for uri in raw):
        raise ValidationError({"redirect_uris": "Give between 1 and 5 redirect URIs."})
    return [check_redirect_uri(uri.strip()) for uri in raw]


def _app_public(a: OAuthApp) -> dict:
    return {"id": a.id, "name": a.name, "client_id": a.client_id, "redirect_uris": a.redirect_uris, "confidential": bool(a.secret_hash),
            "created_at": a.created_at, "disabled": a.disabled}


def _with_secret(app: OAuthApp, secret: str, http: int = 200) -> Response:
    response = Response({**_app_public(app), "client_secret": secret or None}, status=http)
    response["Cache-Control"] = "no-store"
    return response


class AppsView(APIView):
    """GET → apps I registered. POST {name, redirect_uris, confidential} → register; a secret appears in this response only."""

    def get(self, request):
        return Response({"results": [_app_public(a) for a in request.user.oauth_apps.order_by("-created_at")]})

    def post(self, request):
        if not isinstance(request.data, Mapping):
            raise ValidationError({"detail": "Provide the application details as an object."})
        name = _app_name(str(request.data.get("name") or "").strip()[:60])
        uris = _redirect_uris(request.data.get("redirect_uris"))
        if request.user.oauth_apps.count() >= MAX_APPS:
            raise ValidationError({"detail": f"You can register at most {MAX_APPS} apps. Delete one first."})
        secret = "dls_" + secrets.token_urlsafe(32) if request.data.get("confidential", True) else ""
        app = OAuthApp.objects.create(owner=request.user, name=name, redirect_uris=uris, client_id="dlc_" + secrets.token_urlsafe(16),
                                      secret_hash=digest(secret) if secret else "")
        return _with_secret(app, secret, status.HTTP_201_CREATED)


class AppDetailView(APIView):
    """The owner manages app metadata and may delete the app."""

    @transaction.atomic
    def patch(self, request, pk):
        app = request.user.oauth_apps.select_for_update().filter(pk=pk).first()
        if not app:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if not isinstance(request.data, Mapping) or not request.data or set(request.data) - {"name", "redirect_uris"}:
            raise ValidationError({"detail": "Provide the application name or redirect URIs to edit."})
        if "name" in request.data:
            app.name = _app_name(request.data["name"])
        if "redirect_uris" in request.data:
            app.redirect_uris = _redirect_uris(request.data["redirect_uris"])
            OAuthCode.objects.filter(app=app, used_at__isnull=True).exclude(redirect_uri__in=app.redirect_uris).delete()
        app.save(update_fields=["name", "redirect_uris"])
        return Response(_app_public(app))

    @transaction.atomic
    def delete(self, request, pk):
        app = request.user.oauth_apps.select_for_update().filter(pk=pk).first()
        if not app:
            return Response(status=status.HTTP_404_NOT_FOUND)
        app.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RotateAppSecretView(APIView):
    @transaction.atomic
    def post(self, request, pk):
        app = request.user.oauth_apps.select_for_update().filter(pk=pk).first()
        if not app:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if not app.secret_hash:
            raise ValidationError({"detail": "Public clients do not have a secret."})
        if app.disabled:
            raise ValidationError({"detail": "This application is disabled."})
        secret = "dls_" + secrets.token_urlsafe(32)
        app.secret_hash = digest(secret)
        app.save(update_fields=["secret_hash"])
        app.invalidate_authorizations()
        return _with_secret(app, secret)


def _authorize_request(data, *, lock_app=False) -> tuple[OAuthApp, str, list[str], str, str]:
    """Validate an authorisation request. Errors are shown to the signed-in person, never sent to the redirect URI: until the
    client and the URI are known to belong together, redirecting anywhere would be an open redirect."""
    apps = OAuthApp.objects.select_related("owner")
    if lock_app:
        apps = apps.select_for_update(of=("self",))
    app = apps.filter(client_id=str(data.get("client_id") or "")).first()
    if not app or app.disabled or not app.owner.is_active:
        raise ValidationError({"detail": "Unknown application."})
    uri = str(data.get("redirect_uri") or "")
    if uri not in app.redirect_uris:
        raise ValidationError({"detail": "This redirect address is not registered for the application."})
    if data.get("response_type") != "code":
        raise ValidationError({"detail": "Only response_type=code is supported."})
    scopes = sorted(set(str(data.get("scope") or "").split()))
    if not scopes or any(s not in API_SCOPES for s in scopes):
        raise ValidationError({"detail": f"Ask for one or more of: {' '.join(API_SCOPES)}."})
    challenge = str(data.get("code_challenge") or "")
    if data.get("code_challenge_method") != "S256" or not 43 <= len(challenge) <= 128:
        raise ValidationError({"detail": "PKCE with code_challenge_method=S256 is required."})
    return app, uri, scopes, str(data.get("state") or "")[:500], challenge


def _with_query(uri: str, extra: dict) -> str:
    u = urllib.parse.urlparse(uri)
    q = urllib.parse.parse_qsl(u.query, keep_blank_values=True) + [(k, v) for k, v in extra.items() if v]
    return urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(q)))


class AuthorizeView(APIView):
    """GET → what the consent screen shows. POST {…same, approve} → where to send the browser."""

    def get(self, request):
        app, uri, scopes, _, _ = _authorize_request(request.query_params)
        return Response({"app": app.name, "developer": app.owner.faceit_nickname or app.owner.username, "scopes": scopes,
                         "redirect_host": urllib.parse.urlparse(uri).netloc})

    @transaction.atomic
    def post(self, request):
        app, uri, scopes, state, challenge = _authorize_request(request.data, lock_app=True)
        if request.data.get("approve") is not True:
            return Response({"redirect": _with_query(uri, {"error": "access_denied", "state": state})})
        code = secrets.token_urlsafe(32)
        OAuthCode.objects.filter(app=app, expires_at__lt=timezone.now() - timedelta(days=1)).delete()
        OAuthCode.objects.create(app=app, user=request.user, code_hash=digest(code), redirect_uri=uri, scopes=scopes,
                                 challenge=challenge, expires_at=timezone.now() + CODE_TTL)
        return Response({"redirect": _with_query(uri, {"code": code, "state": state})})


def _error(code: str, detail: str, http: int = 400) -> Response:
    r = Response({"error": code, "error_description": detail}, status=http)
    r["Cache-Control"] = "no-store"
    return r


class _ClientView(APIView):
    """Endpoints called by the app itself (no DemoLens session): the client proves itself in the form body or with HTTP Basic."""
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [FormParser, JSONParser, MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth_token"

    def client(self, request) -> OAuthApp | None:
        cid, secret = str(request.data.get("client_id") or ""), str(request.data.get("client_secret") or "")
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("basic "):
            try:
                user, _, pw = base64.b64decode(auth[6:]).decode().partition(":")
                cid, secret = urllib.parse.unquote(user), urllib.parse.unquote(pw)
            except (ValueError, UnicodeDecodeError):
                return None
        # Serialize credential checks and token changes with owner actions and moderation.
        app = OAuthApp.objects.select_related("owner").select_for_update(of=("self",)).filter(client_id=cid).first()
        if not app or app.disabled or not app.owner.is_active:
            return None
        if app.secret_hash and not hmac.compare_digest(app.secret_hash, digest(secret)):
            return None
        return app


def _issue(grant: OAuthGrant) -> Response:
    access, refresh = "dla_" + secrets.token_urlsafe(32), "dlr_" + secrets.token_urlsafe(32)
    grant.previous_refresh_hash, grant.refresh_hash = grant.refresh_hash, digest(refresh)
    grant.access_hash = digest(access)
    grant.access_expires_at = timezone.now() + ACCESS_TTL
    grant.refresh_expires_at = timezone.now() + REFRESH_TTL
    grant.save()
    r = Response({"access_token": access, "token_type": "Bearer", "expires_in": int(ACCESS_TTL.total_seconds()),
                  "refresh_token": refresh, "scope": " ".join(grant.scopes)})
    r["Cache-Control"] = "no-store"
    return r


class TokenView(_ClientView):
    @transaction.atomic
    def post(self, request):
        app = self.client(request)
        if not app:
            return _error("invalid_client", "Unknown client or wrong secret.", 401)
        kind = request.data.get("grant_type")
        if kind == "authorization_code":
            return self.exchange(request, app)
        if kind == "refresh_token":
            return self.refresh(request, app)
        return _error("unsupported_grant_type", "Use authorization_code or refresh_token.")

    def exchange(self, request, app):
        code = OAuthCode.objects.select_for_update().filter(code_hash=digest(str(request.data.get("code") or "")), app=app).first()
        if not code:
            return _error("invalid_grant", "Unknown code.")
        if code.used_at:  # a code used twice may have been stolen: what it produced stops working
            OAuthGrant.objects.filter(pk=code.grant_id).delete()
            return _error("invalid_grant", "The code was already used.")
        verifier = str(request.data.get("code_verifier") or "")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if (code.expires_at < timezone.now() or request.data.get("redirect_uri") != code.redirect_uri
                or code.redirect_uri not in app.redirect_uris
                or not 43 <= len(verifier) <= 128 or not hmac.compare_digest(challenge, code.challenge) or not code.user.is_active):
            code.used_at = timezone.now()  # one try only
            code.save(update_fields=["used_at"])
            return _error("invalid_grant", "The code has expired or does not match this request.")
        grant = OAuthGrant(app=app, user=code.user, scopes=code.scopes)
        response = _issue(grant)
        code.used_at, code.grant = timezone.now(), grant
        code.save(update_fields=["used_at", "grant"])
        return response

    def refresh(self, request, app):
        h = digest(str(request.data.get("refresh_token") or ""))
        grant = OAuthGrant.objects.select_for_update().filter(app=app, refresh_hash=h).first()
        if not grant:
            reused = OAuthGrant.objects.filter(app=app, previous_refresh_hash=h)
            if reused.exists():  # an old refresh token came back: two parties hold this grant, so it ends
                reused.delete()
            return _error("invalid_grant", "The refresh token is not valid.")
        if grant.refresh_expires_at < timezone.now() or not grant.user.is_active:
            grant.delete()
            return _error("invalid_grant", "The refresh token has expired.")
        return _issue(grant)


class RevokeView(_ClientView):
    """RFC 7009: the app gives a token back. Always 200 for a known client, whether or not the token existed."""

    @transaction.atomic
    def post(self, request):
        app = self.client(request)
        if not app:
            return _error("invalid_client", "Unknown client or wrong secret.", 401)
        h = digest(str(request.data.get("token") or ""))
        OAuthGrant.objects.filter(app=app, access_hash=h).delete()
        OAuthGrant.objects.filter(app=app, refresh_hash=h).delete()
        return Response({})


class ConnectedAppsView(APIView):
    """GET → apps that can read my data right now, one row per app."""

    def get(self, request):
        rows: dict[int, dict] = {}
        grants = request.user.oauth_grants.filter(refresh_expires_at__gt=timezone.now(), app__disabled=False)
        grants = grants.select_related("app__owner").order_by("created_at")
        for g in grants:
            row = rows.setdefault(g.app_id, {"app_id": g.app_id, "name": g.app.name, "developer": g.app.owner.faceit_nickname or g.app.owner.username,
                                             "scopes": set(), "since": g.created_at, "last_used_at": None})
            row["scopes"] |= set(g.scopes)
            if g.last_used_at and (not row["last_used_at"] or g.last_used_at > row["last_used_at"]):
                row["last_used_at"] = g.last_used_at
        return Response({"results": [{**r, "scopes": sorted(r["scopes"])} for r in rows.values()]})


class ConnectedAppView(APIView):
    @transaction.atomic
    def delete(self, request, app_id):
        app = OAuthApp.objects.select_for_update().filter(pk=app_id).first()
        if not app:
            return Response(status=status.HTTP_404_NOT_FOUND)
        codes, _ = OAuthCode.objects.filter(user=request.user, app=app).delete()
        grants, _ = request.user.oauth_grants.filter(app=app).delete()
        return Response(status=status.HTTP_204_NO_CONTENT if codes or grants else status.HTTP_404_NOT_FOUND)
