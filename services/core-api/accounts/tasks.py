"""Background storage deletion and notification delivery."""
import logging
from datetime import timedelta

from celery import shared_task
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from .models import PendingFileDeletion

log = logging.getLogger(__name__)


def enqueue_deletions(names):
    """Register only inside the caller's atomic block. Rollback cancels both steps."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("File deletion must be recorded in a transaction")
    ids = [PendingFileDeletion.objects.get_or_create(name=n)[0].pk for n in dict.fromkeys(names) if n]
    if ids:
        transaction.on_commit(lambda: drain_deletions.delay(ids), robust=True)
    return ids


@shared_task
def drain_deletions(ids=None):
    from matches.models import Clip, Demo

    jobs = PendingFileDeletion.objects.filter(next_try__lte=timezone.now())
    if ids is not None:
        jobs = jobs.filter(pk__in=ids)
    removed = 0
    for pk in list(jobs.order_by("next_try", "pk").values_list("pk", flat=True)[:100]):
        with transaction.atomic():
            item = jobs.select_for_update(skip_locked=True).filter(pk=pk).first()
            if item is None:
                continue
            # A key referenced by live data must survive a delayed retry.
            if Demo.objects.filter(file=item.name).exists() or Clip.objects.filter(file=item.name).exists():
                item.delete()
                continue
            try:
                default_storage.delete(item.name)
            except Exception:
                item.attempts += 1
                item.next_try = timezone.now() + timedelta(minutes=min(2 ** min(item.attempts, 10), 720))
                item.save(update_fields=["attempts", "next_try"])
                log.exception("Storage deletion deferred for job %s", pk)
            else:
                item.delete()
                removed += 1
    return removed


@shared_task(bind=True, ignore_result=True)
def fan_out_mobile_push(self, notification_id):
    from .mobile_delivery import fan_out

    if not self.request.is_eager:
        fan_out(notification_id)


@shared_task(bind=True, ignore_result=True, max_retries=2, rate_limit="20/s")
def send_mobile_push(self, notification_id, subscription_id):
    from .mobile_delivery import ProviderUnavailable, RECEIPT_DELAY_SECONDS, send

    if self.request.is_eager:
        return
    try:
        receipt = send(notification_id, subscription_id, attempt=self.request.retries)
    except ProviderUnavailable:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=30 * 2 ** self.request.retries) from None
        log.warning("Expo mobile push delivery temporarily unavailable")
        return
    if receipt:
        check_mobile_push_receipt.apply_async(
            args=(subscription_id, receipt), countdown=RECEIPT_DELAY_SECONDS,
        )


@shared_task(bind=True, ignore_result=True, max_retries=1)
def check_mobile_push_receipt(self, subscription_id, receipt_id):
    from .mobile_delivery import ProviderUnavailable, check_receipt

    if self.request.is_eager:
        return
    try:
        check_receipt(subscription_id, receipt_id)
    except ProviderUnavailable:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120) from None
        log.warning("Expo mobile push receipts temporarily unavailable")


@shared_task(bind=True, ignore_result=True, acks_late=False)
def deliver_notification_channels(self, notification_id):
    from .models import Notification
    from .notifications import _deliver

    if self.request.is_eager:
        return
    notice = Notification.objects.select_related("user").filter(
        pk=notification_id, user__is_active=True,
    ).first()
    if notice and notice.kind not in (notice.user.notify_off or []):
        _deliver(notice.user, notice)
