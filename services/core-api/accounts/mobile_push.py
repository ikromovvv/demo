"""Session-scoped mobile push registration."""

import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LoginSession, MobilePushSubscription, User

EXPO_TOKEN = re.compile(r"(?:Expo|Exponent)PushToken\[[A-Za-z0-9_-]{1,181}\]")
MAX_DEVICES = 5


def enabled():
    return bool(settings.MOBILE_PUSH_ENABLED and settings.REDIS_URL and not settings.CELERY_TASK_ALWAYS_EAGER)


def _session_id(request):
    session = request.auth
    if not isinstance(session, LoginSession) or session.user_id != request.user.pk:
        raise PermissionDenied("Sign in again to manage mobile notifications.", code="session_required")
    return session.pk


def _lock_session(session_id):
    if not LoginSession.objects.select_for_update().filter(pk=session_id).exists():
        raise PermissionDenied("Sign in again to manage mobile notifications.", code="session_required")


def _response(subscribed):
    return Response(
        {"enabled": enabled(), "subscribed": subscribed},
        headers={"Cache-Control": "private, no-store"},
    )


@transaction.atomic
def _register(user_id, session_id, token):
    if not User.objects.select_for_update().filter(pk=user_id, is_active=True).exists():
        raise PermissionDenied("Sign in again to manage mobile notifications.", code="session_required")
    _lock_session(session_id)
    subscriptions = MobilePushSubscription.objects
    matches = subscriptions.filter(Q(session_id=session_id) | Q(token=token))
    # Lock overlapping subscriptions in a common order when installations move between accounts.
    existing = list(matches.select_for_update().order_by("pk"))
    if any(row.session_id == session_id and row.token == token for row in existing):
        return
    replaced_ids = [row.pk for row in existing]
    remaining = subscriptions.filter(session__user_id=user_id).exclude(pk__in=replaced_ids)
    if remaining.count() >= MAX_DEVICES:
        raise ValidationError({"detail": "Remove notifications from another device first.", "code": "device_limit"})
    subscriptions.filter(pk__in=replaced_ids).delete()
    # Receipt checks can still reference the old row. Assign a fresh ID when its recipient changes.
    subscriptions.create(session_id=session_id, token=token)


class MobilePushView(APIView):
    parser_classes = [JSONParser]

    def get(self, request):
        session_id = _session_id(request)
        return _response(MobilePushSubscription.objects.filter(session_id=session_id).exists())

    def post(self, request):
        session_id = _session_id(request)
        if not enabled():
            raise ValidationError({"detail": "Mobile notifications are disabled.", "code": "push_off"})
        if not isinstance(request.data, dict) or set(request.data) != {"token"}:
            raise ValidationError({"detail": "Provide an Expo push token."})
        token = request.data["token"]
        if not isinstance(token, str) or len(token) > 200 or not EXPO_TOKEN.fullmatch(token):
            raise ValidationError({"detail": "Provide a valid Expo push token."})
        try:
            _register(request.user.pk, session_id, token)
        except IntegrityError:
            # A concurrent registration can insert the same new token between lookup and creation.
            try:
                _register(request.user.pk, session_id, token)
            except IntegrityError:
                raise ValidationError({"detail": "Registration changed. Try again."}) from None
        return _response(True)

    @transaction.atomic
    def delete(self, request):
        session_id = _session_id(request)
        _lock_session(session_id)
        MobilePushSubscription.objects.filter(session_id=session_id).delete()
        return _response(False)
