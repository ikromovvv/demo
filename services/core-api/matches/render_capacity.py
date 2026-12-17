"""Admission limits for the shared operator render pool."""

from dataclasses import dataclass
from hashlib import sha256

from django.conf import settings
from django.db import connections
from django.db.models import Count, Q, Sum

from .models import Clip

_LOCK_KEY = int.from_bytes(sha256(b"demolens:render:operator-capacity").digest()[:8], "big", signed=True)
_MAX_INT = 2**63 - 1


@dataclass(frozen=True)
class CapacityConfig:
    state: str
    max_active: int | None = None
    max_active_credits: int | None = None


def _limit(value):
    if isinstance(value, str):
        value = value.strip()
        if len(value) > 19 or not value.isascii() or not value.isdecimal():
            return None
        value = int(value)
    return value if type(value) is int and 0 <= value <= _MAX_INT else None


def configuration() -> CapacityConfig:
    raw_count = settings.RENDER_OPERATOR_MAX_ACTIVE
    raw_credits = settings.RENDER_OPERATOR_MAX_ACTIVE_CREDITS
    if raw_count is None and raw_credits is None:
        return CapacityConfig("unlimited")

    count, credits = _limit(raw_count), _limit(raw_credits)
    if count is None or credits is None:
        return CapacityConfig("invalid")
    return CapacityConfig("paused" if count == 0 or credits == 0 else "capped", count, credits)


def operator_jobs(queryset):
    """Include active claims made before claim source was recorded."""
    return queryset.filter(Q(operator_claim=True) | Q(operator_claim__isnull=True), status=Clip.Status.RENDERING)


def eligible_jobs(queryset):
    """Filter operator candidates while preserving the claim transaction's lock.

    Call from the transaction that will claim a job. On SQLite the caller's
    stale-claim update already serializes writers before this check.
    """
    config = configuration()
    if config.state == "unlimited":
        return queryset
    if config.state != "capped":
        return queryset.none()

    connection = connections[queryset.db]
    if not connection.in_atomic_block:
        raise RuntimeError("Operator capacity checks require a claim transaction")
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [_LOCK_KEY])
            if not cursor.fetchone()[0]:
                return queryset.none()

    active = operator_jobs(Clip.objects.using(queryset.db)).aggregate(
        count=Count("pk"), credits=Sum("credit_cost", default=0),
    )
    if active["count"] >= config.max_active:
        return queryset.none()
    return queryset.filter(credit_cost__lte=config.max_active_credits - active["credits"])
