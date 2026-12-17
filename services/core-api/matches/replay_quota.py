"""Owner-scoped admission for shared replay data."""
from django.conf import settings
from django.db.models import Count, Sum

from accounts.entitlements import _configured_storage_limit
from accounts.models import User

from .models import DemoUpload, MatchPositions


def _limits(owners):
    if not settings.STORAGE_REPLAY_LINK_ENFORCE:
        return {}
    return {
        owner.pk: limit
        for owner in owners
        if (limit := _configured_storage_limit(owner, "replay")) is not None
    }


def _denials(demo, limits, size_bytes):
    if not limits:
        return {}
    if size_bytes is None:
        return dict.fromkeys(limits, DemoUpload.ReplayDenial.UNKNOWN)

    granted = (DemoUpload.objects.filter(user_id__in=limits, replay_denial="", replay_pending=False,
                                         demo__match__positions__isnull=False)
               .exclude(demo=demo).order_by().values("user_id").annotate(
                   count=Count("pk"),
                   sized=Count("demo__match__positions__size_bytes"),
                   known_bytes=Sum("demo__match__positions__size_bytes", default=0),
               ))
    totals = {row["user_id"]: row for row in granted}
    denials = {}
    for owner_id, limit in limits.items():
        usage = totals.get(owner_id)
        if (usage["known_bytes"] if usage else 0) + size_bytes > limit:
            denials[owner_id] = DemoUpload.ReplayDenial.FULL
        elif usage and usage["sized"] != usage["count"]:
            denials[owner_id] = DemoUpload.ReplayDenial.UNKNOWN
    return denials


def replay_admission(demo, owners, *, created=False):
    """Return denied and pending owner IDs under existing demo and owner locks."""
    limits = _limits(owners)
    if not limits:
        return {}, set()
    incoming = None if created else MatchPositions.objects.filter(match__demo=demo).values_list("size_bytes").first()
    if incoming is None:
        return {}, set(limits)
    return _denials(demo, limits, incoming[0]), set()


def settle_pending_replays(demo, size_bytes):
    """Resolve pending links after storing positions while holding the demo lock."""
    pending = DemoUpload.objects.filter(demo=demo, replay_pending=True)
    owner_ids = list(pending.values_list("user_id", flat=True))
    if not owner_ids:
        return
    owners = User.objects.select_for_update().filter(pk__in=owner_ids).only("pk", "role").order_by("pk")
    denials = _denials(demo, _limits(list(owners)), size_bytes)
    for code in DemoUpload.ReplayDenial.values:
        refused = [owner_id for owner_id, reason in denials.items() if reason == code]
        if refused:
            pending.filter(user_id__in=refused).update(replay_denial=code, replay_pending=False)
    pending.exclude(user_id__in=denials).update(replay_denial="", replay_pending=False)
