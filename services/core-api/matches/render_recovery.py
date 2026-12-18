"""Finalize abandoned render jobs and return their credits once."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from config.live_events import clip_changed

from .models import Clip


def _recover(candidates, *, now, limit, max_attempts):
    from .clips import _notify_clip

    count = 0
    candidates = candidates.order_by("created_at", "pk")
    for pk, owner_id in list(candidates.values_list("pk", "requested_by_id")[:limit]):
        with transaction.atomic():
            owner = None
            if owner_id is not None:
                owner = get_user_model().objects.select_for_update().filter(pk=owner_id).first()
            # Recheck the original predicates under the lock. An intervening
            # heartbeat, release, completion or owner change can invalidate them.
            job = (candidates.select_related("match").select_for_update(of=("self",), skip_locked=True)
                   .filter(pk=pk, requested_by_id=owner_id).first())
            if job is None:
                continue
            if owner is not None and job.credit_cost and not job.refunded:
                get_user_model().objects.filter(pk=owner_id).update(credits=F("credits") + job.credit_cost)
                job.refunded = True
            job.status = Clip.Status.FAILED
            job.finished_at = now
            if job.attempts >= max_attempts:
                job.error = "Render attempts exhausted. Start a new export to retry."
            else:
                job.error = "Render queue expired. Connect an updated desktop agent and retry."
            job.save(update_fields=["status", "finished_at", "error", "refunded"])
            clip_changed(owner_id)
            if owner is not None:
                job.requested_by = owner
                _notify_clip(job, "video_failed", enqueue_delivery=True)
            count += 1
    return count


def stale_claim(now, *, agent=None, operator=None):
    from .clips import CLAIM_TIMEOUT, RESTART_GRACE

    stale = Q(claimed_at__lt=now - CLAIM_TIMEOUT)
    if agent is not None:
        claim_type = Q(operator_claim=operator) | Q(operator_claim__isnull=True)
        stale |= Q(agent=agent, claimed_at__lt=now - RESTART_GRACE) & claim_type
    return stale


def _abandoned(now, **restart):
    return Q(status=Clip.Status.QUEUED) | (Q(status=Clip.Status.RENDERING) & stale_claim(now, **restart))


def recover_exhausted(*, agent: str, owner_id: int | None, clip_id: int | None = None) -> int:
    """Recover one exhausted job per claim request in the caller's scope."""
    from .clips import MAX_ATTEMPTS

    now = timezone.now()
    candidates = Clip.objects.filter(
        _abandoned(now, agent=agent, operator=owner_id is None), attempts__gte=MAX_ATTEMPTS,
    )
    if owner_id is not None:
        candidates = candidates.filter(requested_by_id=owner_id)
    if clip_id is not None:
        candidates = candidates.filter(pk=clip_id)
    return _recover(candidates, now=now, limit=1, max_attempts=MAX_ATTEMPTS)


def recover_abandoned() -> int:
    """Refund exhausted jobs and 24-hour-old jobs that stopped progressing."""
    from .clips import MAX_ATTEMPTS

    now = timezone.now()
    candidates = Clip.objects.filter(_abandoned(now)).filter(
        Q(attempts__gte=MAX_ATTEMPTS) | Q(created_at__lt=now - timedelta(hours=24))
    )
    return _recover(candidates, now=now, limit=100, max_attempts=MAX_ATTEMPTS)
