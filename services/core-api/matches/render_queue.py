"""Ordering for eligible render jobs."""

from datetime import timedelta

from django.conf import settings
from django.db.models import Case, Exists, F, IntegerField, OuterRef, Value, When

from accounts.models import User
from billing.models import TeamRenderGrant


def order_jobs(jobs, *, now, operator):
    seconds = settings.RENDER_QUEUE_AGING_SECONDS
    if not operator or not seconds:
        return jobs.order_by("-priority", "created_at", "pk")

    aged = {"created_at__lte": now - timedelta(seconds=seconds)}
    active_team_grants = TeamRenderGrant.objects.active(now).filter(
        user_id=OuterRef("requested_by_id"),
    )
    return jobs.alias(
        age_rank=Case(When(**aged, then=Value(1)), default=Value(0)),
        # Ignore credits and tier for aged jobs so that they run in strict FIFO order.
        paid_rank=Case(When(**aged, then=Value(0)), default=F("priority"), output_field=IntegerField()),
        tier_rank=Case(
            When(**aged, then=Value(0)),
            When(Exists(active_team_grants), then=Value(2)),
            When(requested_by__role__in=(User.Role.PRO, User.Role.ADMIN), then=Value(1)),
            default=Value(0),
        ),
    ).order_by("-age_rank", "-paid_rank", "-tier_rank", "created_at", "pk")
