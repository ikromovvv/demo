"""In-app notifications (spec §5.10). Web push, email and Telegram are later channels on the same events.

Text is not stored: a notification is a kind plus parameters, and the web app renders it in the reader's
language. A dedupe key makes repeated events (a re-parse, a retried job) produce one notification only.
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

from config.live_events import notification_changed

from .models import KEEP_PER_USER, NOTIFICATION_KINDS as KINDS
from .models import Notification

log = logging.getLogger(__name__)


def notify(
    user, kind: str, *, url: str = "", dedupe_key: str = "", defer_delivery: bool = False,
    enqueue_delivery: bool = False, **data,
) -> Notification | None:
    """Create a notification unless the user switched this kind off or it already exists."""
    if kind not in KINDS or kind in (user.notify_off or []):
        return None
    n, created = Notification.objects.get_or_create(user=user, dedupe_key=dedupe_key, defaults={"kind": kind, "data": data, "url": url}) \
        if dedupe_key else (Notification.objects.create(user=user, kind=kind, data=data, url=url), True)
    if not created:
        return None
    from .mobile_delivery import enqueue as enqueue_mobile_push

    enqueue_mobile_push(n.pk)
    if enqueue_delivery:
        transaction.on_commit(lambda: _enqueue_delivery(n.pk), robust=True)
    elif defer_delivery:
        transaction.on_commit(lambda: _deliver_if_present(user, n), robust=True)
    else:
        _deliver(user, n)
    stale = list(Notification.objects.filter(user=user).values_list("id", flat=True)[KEEP_PER_USER:])
    if stale:
        Notification.objects.filter(id__in=stale).delete()
    notification_changed(user.pk)
    return n


def _enqueue_delivery(notification_id):
    from .tasks import deliver_notification_channels

    if settings.CELERY_TASK_ALWAYS_EAGER:
        return
    try:
        deliver_notification_channels.apply_async(args=(notification_id,), retry=False)
    except Exception as exc:
        # The in-app notice has committed. Provider delivery is best effort.
        log.warning("Could not queue notification delivery (%s)", type(exc).__name__)


def _deliver_if_present(user, n):
    if Notification.objects.filter(pk=n.pk).exists():
        _deliver(user, n)


def _deliver(user, n):
    from .emails import send_for

    send_for(user, n)
    from .push import send_for as push_for

    push_for(user, n)
    from .telegram import send_for as telegram_for

    telegram_for(user, n)
