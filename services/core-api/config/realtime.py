"""Issue short-lived browser WebSocket tickets bound to sign-in sessions."""
import json
import re
import secrets
from functools import lru_cache

import redis
from django.conf import settings
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from accounts.models import LoginSession
from accounts.session_auth import SessionAuthentication

TICKET_TTL = 30
TICKET_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
REDIS_TIMEOUT = 1.0


def enabled():
    return bool(settings.REALTIME_ENABLED and settings.REDIS_URL)


def ticket_key(ticket):
    return f"{settings.REALTIME_CHANNEL}:ticket:{ticket}"


def json_object(raw):
    # Reject duplicate keys even when a sender repeats the same value.
    def single_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Repeated JSON key")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=single_keys)
    except (TypeError, ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


@lru_cache(maxsize=1)
def redis_client(url):
    return redis.Redis.from_url(
        url, socket_timeout=REDIS_TIMEOUT, socket_connect_timeout=REDIS_TIMEOUT,
        retry=redis.retry.Retry(redis.backoff.NoBackoff(), 0),
    )


class LiveUnavailable(APIException):
    status_code = 503
    default_detail = "Live updates unavailable."


class LiveTicketThrottle(SimpleRateThrottle):
    rate = "20/minute"

    def get_cache_key(self, request, view):
        return f"live-ticket-throttle:{request.user.pk}" if enabled() else None

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except redis.RedisError:
            raise LiveUnavailable() from None


class LiveTicketView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [LiveTicketThrottle]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not settings.REALTIME_ENABLED or not isinstance(request.auth, LoginSession):
            return Response({"enabled": False})
        if not settings.REDIS_URL:
            raise LiveUnavailable()
        ticket = secrets.token_urlsafe(32)
        identity = {"user_id": request.user.pk, "session_id": request.auth.pk}
        try:
            saved = redis_client(settings.REDIS_URL).set(
                ticket_key(ticket), json.dumps(identity), ex=TICKET_TTL, nx=True,
            )
        except (redis.RedisError, ValueError):
            raise LiveUnavailable() from None
        if not saved:
            raise LiveUnavailable()
        return Response({"enabled": True, "ticket": ticket})
