"""Expo delivery of a generic notice, with per-account and per-device bounds."""
from datetime import timedelta
import logging
from uuid import UUID

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .mobile_push import enabled
from .models import MobilePushSubscription, Notification
from .session_auth import IDLE_DAYS

log = logging.getLogger(__name__)
SEND_URL = "https://exp.host/--/api/v2/push/send"
RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"
MAX_DEVICES = 5
MAX_NOTICES_PER_HOUR = 20
TTL_SECONDS = 3600
RECEIPT_DELAY_SECONDS = 15 * 60
TIMEOUT_SECONDS = 5
BODIES = {
    "en": "You have a new DemoLens notification.",
    "uz": "DemoLens’da yangi bildirishnomangiz bor.",
}


class ProviderUnavailable(Exception):
    """A temporary Expo failure safe to log without request or response content."""


def enqueue(notification_id):
    from .tasks import fan_out_mobile_push

    if enabled():
        transaction.on_commit(lambda: fan_out_mobile_push.delay(notification_id), robust=True)


def _active_registrations():
    return MobilePushSubscription.objects.filter(
        session__user__is_active=True,
        session__last_seen__gte=timezone.now() - timedelta(days=IDLE_DAYS),
    )


def _notice(notification_id):
    notice = Notification.objects.select_related("user").filter(
        pk=notification_id, user__is_active=True,
        created_at__gt=timezone.now() - timedelta(seconds=TTL_SECONDS),
    ).first()
    if notice and notice.kind not in (notice.user.notify_off or []):
        return notice
    return None


def _reserve_notice(user_id, notice_id):
    if not cache.add(f"mobile-push:notice:{notice_id}", 1, TTL_SECONDS):
        return False
    key = f"mobile-push:rate:{user_id}"
    if cache.add(key, 1, TTL_SECONDS):
        return True
    try:
        return cache.incr(key) <= MAX_NOTICES_PER_HOUR
    except ValueError:  # expiry raced the increment
        return cache.add(key, 1, TTL_SECONDS)


def fan_out(notification_id):
    from .tasks import send_mobile_push

    if not enabled():
        return
    notice = _notice(notification_id)
    if notice is None:
        return
    ids = list(_active_registrations().filter(
        session__user_id=notice.user_id, created_at__lte=notice.created_at,
    ).order_by("-created_at", "-pk").values_list("pk", flat=True)[:MAX_DEVICES])
    if ids and _reserve_notice(notice.user_id, notice.pk):
        for subscription_id in ids:
            send_mobile_push.delay(notice.pk, subscription_id)


def _post(url, payload, *, receipt=False):
    headers = {"Accept": "application/json"}
    if settings.EXPO_ACCESS_TOKEN:
        headers["Authorization"] = f"Bearer {settings.EXPO_ACCESS_TOKEN}"
    try:
        response = requests.post(
            url, json=payload, headers=headers, timeout=TIMEOUT_SECONDS, allow_redirects=False,
        )
    except requests.RequestException:
        if receipt:
            raise ProviderUnavailable from None
        # A timed-out send may have reached Expo. Avoid duplicate lock screen notices.
        log.warning("Expo mobile push request did not return a response")
        return None
    if response.status_code == 429 or 500 <= response.status_code < 600:
        raise ProviderUnavailable
    if not 200 <= response.status_code < 300:
        log.warning("Expo mobile push request rejected with HTTP %d", response.status_code)
        return None
    try:
        body = response.json()
    except ValueError:
        log.warning("Expo mobile push returned a malformed response")
        return None
    return body.get("data") if isinstance(body, dict) else None


def _retire_if_unregistered(subscription_id, result):
    if not isinstance(result, dict) or result.get("status") != "error":
        return
    details = result.get("details")
    if isinstance(details, dict) and details.get("error") == "DeviceNotRegistered":
        MobilePushSubscription.objects.filter(pk=subscription_id).delete()


def send(notification_id, subscription_id, *, attempt=0):
    if not enabled():
        return None
    notice = _notice(notification_id)
    if notice is None:
        return None
    subscription = _active_registrations().filter(
        pk=subscription_id, session__user_id=notice.user_id, created_at__lte=notice.created_at,
    ).only("token").first()
    if subscription is None:
        return None
    attempt_key = f"mobile-push:sent:{notice.pk}:{subscription_id}:{attempt}"
    if not cache.add(attempt_key, 1, TTL_SECONDS):
        return None

    remaining = max(1, int((notice.created_at + timedelta(seconds=TTL_SECONDS) - timezone.now()).total_seconds()))
    data = _post(SEND_URL, {
        "to": subscription.token,
        "title": "DemoLens",
        "body": BODIES.get(notice.user.language, BODIES["en"]),
        "channelId": "demolens",
        "ttl": remaining,
    })
    if not isinstance(data, dict):
        return None
    _retire_if_unregistered(subscription_id, data)
    if data.get("status") == "ok" and isinstance(data.get("id"), str):
        try:
            return str(UUID(data["id"]))
        except ValueError:
            log.warning("Expo mobile push returned an invalid receipt ID")
    return None


def check_receipt(subscription_id, receipt_id):
    if not enabled() or not _active_registrations().filter(pk=subscription_id).exists():
        return
    receipts = _post(RECEIPTS_URL, {"ids": [receipt_id]}, receipt=True)
    if isinstance(receipts, dict):
        result = receipts.get(receipt_id)
        if result is None:
            raise ProviderUnavailable
        _retire_if_unregistered(subscription_id, result)
