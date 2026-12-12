"""Raw-demo retention (spec §7.4): raw .demo files are temporary; analysis, stats, highlights and the 2D replay data stay.

OFF unless DEMO_RETENTION_DAYS > 0 (the spec leaves the period to cost/legal review). When on, per demo:
  1. the removal date is set once: analysed-at + days (Pro uploaders get a longer period; a shared demo keeps the longest);
  2. at least WARN_DAYS before that date every uploader is notified (in-app, and email if they opted in);
  3. only after the date AND at least WARN_DAYS since the warning is the file removed. Nothing is removed unwarned;
  4. a demo with a render still queued or running is skipped, and re-uploading the same file restores it.
Only the stored file goes. Run `manage.py enforce_retention` (dry run) / `--apply`, e.g. daily from a scheduler."""
from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone

from .models import Clip, Demo

log = logging.getLogger(__name__)
WARN_DAYS = 7
PRO_MULTIPLIER = 3
LIVE = (Demo.Status.ANALYZED, Demo.Status.READY)


def days_for(demo: Demo) -> int:
    from accounts.entitlements import plan_of

    base = int(getattr(settings, "DEMO_RETENTION_DAYS", 0) or 0)
    if base <= 0:
        return 0
    return max(base * (PRO_MULTIPLIER if plan_of(up.user) == "pro" else 1) for up in demo.uploads.select_related("user"))


def run(*, apply: bool = False, now=None) -> dict:
    from accounts.notifications import notify

    now = now or timezone.now()
    out = {"enabled": int(getattr(settings, "DEMO_RETENTION_DAYS", 0) or 0) > 0, "scheduled": 0, "warned_demos": 0, "warned_users": 0, "expired": 0, "bytes": 0}
    if not out["enabled"]:
        return out
    stored = Demo.objects.filter(status__in=LIVE).exclude(file="").exclude(file__isnull=True)

    for d in stored.filter(raw_retention_until__isnull=True):
        out["scheduled"] += 1
        if apply:
            Demo.objects.filter(pk=d.pk).update(raw_retention_until=(d.processed_at or d.created_at) + timedelta(days=days_for(d)))

    soon = stored.filter(raw_retention_until__isnull=False, raw_retention_until__lte=now + timedelta(days=WARN_DAYS), retention_warned_at__isnull=True)
    per_user: dict[int, tuple] = {}
    for d in soon:
        out["warned_demos"] += 1
        for up in d.uploads.select_related("user"):
            per_user.setdefault(up.user_id, (up.user, []))[1].append(d)
    out["warned_users"] = len(per_user)
    if apply:
        for user, demos in per_user.values():
            first = min(max(d.raw_retention_until, now + timedelta(days=WARN_DAYS)) for d in demos)
            notify(user, "demo_expiring", url="/matches", dedupe_key=f"demo_expiring:{user.pk}:{now.date()}", n=len(demos), date=first.date().isoformat())
        Demo.objects.filter(pk__in=[d.pk for d in soon]).update(retention_warned_at=now)

    due = stored.filter(raw_retention_until__lte=now, retention_warned_at__lte=now - timedelta(days=WARN_DAYS))
    busy = set(Clip.objects.filter(status__in=[Clip.Status.QUEUED, Clip.Status.RENDERING]).values_list("match__demo_id", flat=True))
    for d in due:
        if d.pk in busy:
            continue
        out["expired"] += 1
        out["bytes"] += d.size_bytes
        if apply:
            name = d.file.name
            Demo.objects.filter(pk=d.pk).update(file=None)
            try:
                default_storage.delete(name)
            except Exception:  # noqa: BLE001  the row no longer points at it; a leftover object is cleaned by the next storage audit
                log.exception("could not remove expired demo file %s", name)
    if apply:
        log.info("retention applied", extra={"event": "retention", **out})
    return out
