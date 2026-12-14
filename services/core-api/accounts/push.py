"""Web Push as a notification channel (spec §5.10): the same events as the in-app bell, delivered to a browser that opted in on that
device. Off unless VAPID keys are configured. The message carries only the short localized text and an in-app path."""
from __future__ import annotations

import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .emails import text_for
from .models import PushSubscription
from .webhooks import check_url

log = logging.getLogger(__name__)
MAX_DEVICES = 5
MAX_PER_HOUR = 20
MAX_FAILURES = 5
TIMEOUT_S = 5


def enabled() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def _send(sub: PushSubscription, payload: dict) -> None:
    """One encrypted push. Split out so tests can replace it."""
    import requests
    from pywebpush import webpush

    session = requests.Session()
    session.max_redirects = 0  # a redirect could point at an internal address
    webpush(subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload), vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_SUBJECT}, ttl=3600, timeout=TIMEOUT_S, requests_session=session)


def send_for(user, n) -> int:
    """Push this notification to the user's subscribed devices. Returns how many were delivered. Never raises."""
    if not enabled() or not user.is_active:
        return 0
    subs = list(user.push_subscriptions.all())
    if not subs:
        return 0
    key = f"push-rate:{user.pk}"
    sent = cache.get(key, 0)
    if sent >= MAX_PER_HOUR:
        return 0
    text = text_for(user, n.kind, n.data or {})
    if not text:
        return 0
    payload = {"title": "DemoLens", "body": text, "url": n.url if (n.url or "").startswith("/") else "/", "tag": f"n{n.pk}"}
    ok = 0
    for sub in subs:
        try:
            check_url(sub.endpoint)
            _send(sub, payload)
        except Exception as e:  # noqa: BLE001
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (404, 410):
                sub.delete()  # the browser unsubscribed or the subscription expired
            else:
                sub.failures += 1
                if sub.failures >= MAX_FAILURES:
                    sub.delete()
                else:
                    sub.save(update_fields=["failures"])
                log.warning("web push to subscription %s failed: %s", sub.pk, type(e).__name__)
            continue
        PushSubscription.objects.filter(pk=sub.pk).update(failures=0, last_ok_at=timezone.now())
        ok += 1
    if ok:
        cache.set(key, sent + 1, 3600)
    return ok


class PushConfigView(APIView):
    """GET → whether push is available and the public key the browser needs, plus how many devices this account has."""

    def get(self, request):
        return Response({"enabled": enabled(), "public_key": settings.VAPID_PUBLIC_KEY if enabled() else "",
                         "devices": request.user.push_subscriptions.count()})


class PushSubscribeView(APIView):
    def post(self, request):
        if not enabled():
            raise ValidationError({"detail": "Push notifications are not enabled on this server.", "code": "push_off"})
        endpoint = str(request.data.get("endpoint") or "")
        keys = request.data.get("keys") or {}
        p256dh, auth = str(keys.get("p256dh") or ""), str(keys.get("auth") or "")
        if not (endpoint and p256dh and auth) or len(endpoint) > 600:
            raise ValidationError({"detail": "A push subscription needs an endpoint and keys."})
        try:
            check_url(endpoint)
        except ValueError as e:
            raise ValidationError({"endpoint": str(e)})
        mine = request.user.push_subscriptions
        if not mine.filter(endpoint=endpoint).exists() and mine.count() >= MAX_DEVICES:
            raise ValidationError({"detail": f"At most {MAX_DEVICES} devices. Remove one first.", "code": "limit"})
        # the same browser may have been used by another account before: the endpoint moves to whoever subscribes now
        PushSubscription.objects.update_or_create(endpoint=endpoint, defaults={
            "user": request.user, "p256dh": p256dh[:200], "auth": auth[:100], "failures": 0,
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:200]})
        return Response({"devices": mine.count()}, status=201)


class PushUnsubscribeView(APIView):
    def post(self, request):
        request.user.push_subscriptions.filter(endpoint=str(request.data.get("endpoint") or "")).delete()
        return Response({"devices": request.user.push_subscriptions.count()})
