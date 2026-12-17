"""Plan entitlements (spec §7). Billing comes later (§7.2), so a plan is just the account's `role`: user = Free, pro/admin = Pro.
This module is the single place that says what each plan may do, so a payment provider can later flip the role and nothing else
changes. The numbers below are PLACEHOLDERS: the spec leaves exact limits to storage-cost and legal review (§7.4).

Quotas never delete anything: when one is reached the action is refused with a clear message and the data stays."""
from __future__ import annotations

from django.conf import settings
from django.db import connection
from django.db.models import Count, Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User

GB = 1024 ** 3
WARN_AT = 0.8

PLANS = {
    "free": {"api_keys": 3, "webhooks": 2, "ai_budget_x": 1, "storage_bytes": 5 * GB},
    "pro": {"api_keys": 10, "webhooks": 5, "ai_budget_x": 5, "storage_bytes": 50 * GB},
}


def plan_of(user) -> str:
    return "pro" if user.role in (User.Role.PRO, User.Role.ADMIN) else "free"


def limit(user, key: str):
    return PLANS[plan_of(user)][key]


def ai_budget_usd(user) -> float:
    return float(settings.AI_MONTHLY_BUDGET_USD) * limit(user, "ai_budget_x")


def storage_usage(user_ids) -> dict[int, int]:
    """Count stored raw-demo bytes for each owner, including each owner of shared files."""
    from matches.models import DemoUpload

    rows = (DemoUpload.objects.filter(user_id__in=user_ids, demo__file__isnull=False)
            .exclude(demo__file="").order_by().values("user_id").annotate(total=Sum("demo__size_bytes")))
    return {row["user_id"]: row["total"] for row in rows}


def storage_used(user) -> int:
    return storage_usage([user.pk]).get(user.pk, 0)


def storage_check(user, incoming: int, *, used: int | None = None) -> str | None:
    """None if the additional raw bytes fit, else the message to show this owner."""
    if incoming == 0:
        return None
    if used is None:
        used = storage_used(user)
    quota = limit(user, "storage_bytes")
    if used + incoming > quota:
        return (f"Your storage is full ({used / GB:.1f} of {quota / GB:.0f} GB). Nothing was deleted; "
                "remove demos you no longer need or upgrade to Pro for more space.")
    return None


def _meter(used: float, quota: float) -> dict:
    return {"used": used, "limit": quota, "warn": quota > 0 and used / quota >= WARN_AT, "full": used >= quota}


def _configured_storage_limit(user, kind: str) -> int | None:
    configured = getattr(settings, f"STORAGE_{kind.upper()}_{plan_of(user).upper()}_BYTES")
    if isinstance(configured, str) and 0 < len(configured) <= 16 and configured.isascii() and configured.isdecimal():
        configured = int(configured)
    return configured if type(configured) is int and 0 < configured <= 2**53 - 1 else None


def _storage_totals(rows, size_field: str, quota: int | None) -> dict:
    counts = rows.aggregate(count=Count("pk"), sized=Count(size_field), known_bytes=Sum(size_field, default=0))
    return _storage_meter(counts["count"], counts["sized"], counts["known_bytes"], quota)


def _storage_meter(count: int, sized: int, known_bytes: int, quota: int | None) -> dict:
    return {
        "count": count,
        "known_bytes": known_bytes,
        "unknown_count": count - sized,
        "limit_bytes": quota,
        "warn": quota is not None and known_bytes * 5 >= quota * 4,
        "full": quota is not None and known_bytes >= quota,
    }


def _stored_mp4s(user):
    from matches.models import Clip

    return Clip.objects.filter(requested_by=user, status=Clip.Status.READY, file__isnull=False).exclude(file="")


def mp4_storage_rejection(user, incoming_bytes: int | None = None) -> tuple[str, str] | None:
    """Check while holding the owner's row lock. None for incoming bytes is a queue preflight."""
    if not settings.STORAGE_MP4_ENFORCE:
        return None
    unknown = ("mp4_storage_unknown", "MP4 storage usage is unknown.")
    if user is None:
        return unknown
    quota = _configured_storage_limit(user, "mp4")
    if quota is None:
        return None
    totals = _storage_totals(_stored_mp4s(user), "size_bytes", quota)
    used = totals["known_bytes"]
    if totals["full"] or (incoming_bytes is not None and used + incoming_bytes > quota):
        return ("mp4_storage_full", "MP4 storage limit exceeded.")
    if totals["unknown_count"]:
        return unknown
    return None


def storage_by_type(user) -> dict:
    from matches.models import DemoUpload, MatchPositions

    raw = DemoUpload.objects.filter(user=user, demo__file__isnull=False).exclude(demo__file="")
    replays = MatchPositions.objects.filter(
        match__demo__uploads__user=user, match__demo__uploads__replay_denial="", match__demo__uploads__replay_pending=False,
    )
    return {
        "raw": _storage_totals(raw, "demo__size_bytes", limit(user, "storage_bytes")),
        "replay": _storage_totals(replays, "size_bytes", _configured_storage_limit(user, "replay")),
        "mp4": _storage_totals(_stored_mp4s(user), "size_bytes", _configured_storage_limit(user, "mp4")),
    }


# Each subquery returns one row even with no files. Keeping the aggregates
# independent avoids multiplying the counts when an owner has several media types.
# Keep these predicates in sync with storage_by_type() and the related managers.
_ENTITLEMENT_COUNTS_SQL = """
    SELECT raw.total, raw.sized, raw.bytes,
           replay.total, replay.sized, replay.bytes,
           mp4.total, mp4.sized, mp4.bytes,
           (SELECT COUNT(*) FROM accounts_apikey WHERE user_id = %s AND revoked_at IS NULL),
           (SELECT COUNT(*) FROM accounts_webhook WHERE user_id = %s)
    FROM (
        SELECT COUNT(*) AS total, COUNT(demo.size_bytes) AS sized,
               COALESCE(SUM(demo.size_bytes), 0) AS bytes
        FROM matches_demoupload AS upload
        JOIN matches_demo AS demo ON demo.id = upload.demo_id
        WHERE upload.user_id = %s AND demo.file IS NOT NULL AND demo.file <> ''
    ) AS raw
    CROSS JOIN (
        SELECT COUNT(*) AS total, COUNT(positions.size_bytes) AS sized,
               COALESCE(SUM(positions.size_bytes), 0) AS bytes
        FROM matches_demoupload AS upload
        JOIN matches_match AS game ON game.demo_id = upload.demo_id
        JOIN matches_matchpositions AS positions ON positions.match_id = game.id
        WHERE upload.user_id = %s AND upload.replay_denial = '' AND upload.replay_pending = FALSE
    ) AS replay
    CROSS JOIN (
        SELECT COUNT(*) AS total, COUNT(size_bytes) AS sized, COALESCE(SUM(size_bytes), 0) AS bytes
        FROM matches_clip
        WHERE requested_by_id = %s AND status = %s AND file IS NOT NULL AND file <> ''
    ) AS mp4
"""


def _entitlement_counts(user) -> tuple[dict, int, int]:
    from matches.models import Clip

    with connection.cursor() as cursor:
        cursor.execute(_ENTITLEMENT_COUNTS_SQL, (user.pk,) * 5 + (Clip.Status.READY,))
        row = cursor.fetchone()

    # PostgreSQL returns numeric aggregates for SUM(bigint). The API emits integers.
    (raw_count, raw_sized, raw_bytes, replay_count, replay_sized, replay_bytes,
     mp4_count, mp4_sized, mp4_bytes, api_keys, webhooks) = map(int, row)
    storage = {
        "raw": _storage_meter(raw_count, raw_sized, raw_bytes, limit(user, "storage_bytes")),
        "replay": _storage_meter(replay_count, replay_sized, replay_bytes, _configured_storage_limit(user, "replay")),
        "mp4": _storage_meter(mp4_count, mp4_sized, mp4_bytes, _configured_storage_limit(user, "mp4")),
    }
    return storage, api_keys, webhooks


class EntitlementsView(APIView):
    """GET → my plan, its limits and my current usage, with a warning flag at 80% (spec §7.3/§7.4: transparent usage)."""

    def get(self, request):
        from aigw import gateway

        u = request.user
        storage, api_keys, webhooks = _entitlement_counts(u)
        return Response({
            "plan": plan_of(u),
            "storage": _meter(storage["raw"]["known_bytes"], storage["raw"]["limit_bytes"]),
            "storage_by_type": storage,
            "api_keys": _meter(api_keys, limit(u, "api_keys")),
            "webhooks": _meter(webhooks, limit(u, "webhooks")),
            "ai_usd": _meter(float(gateway.month_spend(u)), ai_budget_usd(u)),
            "credits": u.credits,
            "billing": "not_available",  # honest: no payment provider is integrated (spec §7.2)
        })
