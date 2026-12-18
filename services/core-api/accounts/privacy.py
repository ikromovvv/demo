"""Data export and account deletion (spec §7.4, §10 privacy).

Export: everything the app holds about the account as one JSON download. Secrets (API key secrets, webhook secrets, password
hashes, tokens) are never included; they are not retrievable even by us.

Deletion: the account, and everything derived only from it, is removed in one transaction; files in object storage are removed
right after the commit. What stays: a demo that ANOTHER user also uploaded (with its parsed match), because that person's data is
not ours to delete. In such matches your stat row stays as part of that match's record but is unlinked from any account.
Backups follow the documented backup deletion schedule (they are not rewritten on demand)."""
from __future__ import annotations

import json
import logging

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import PendingFileDeletion, Team, User
from .summary_privacy import export_local_summaries, lock_summary_owner
from .tasks import enqueue_deletions

log = logging.getLogger(__name__)


def _export_billing(user) -> dict:
    from billing.models import LedgerEntry, Subscription

    subscription = Subscription.objects.filter(user=user).values(
        "source", "period_end", "cancel_at_period_end", "created_at",
    ).first()
    if subscription is not None:
        subscription["period_end"] = subscription["period_end"].isoformat()
        subscription["created_at"] = subscription["created_at"].isoformat()
    history = LedgerEntry.objects.filter(user=user).values(
        "id", "kind", "days", "amount_minor", "currency", "created_at",
    )
    return {
        "subscription": subscription,
        "history": [dict(entry, created_at=entry["created_at"].isoformat()) for entry in history],
    }


def build_export(user) -> dict:
    from accounts.friends import friend_ids
    from matches.analytics import _mine
    from matches.models import Clip, Demo, Highlight

    from .models import UserBlock
    from .serializers import MeSerializer

    stats = list(_mine(user))
    demos = (
        Demo.objects.filter(uploads__user=user).select_related("match")
        .only("id", "size_bytes", "source", "status", "match__id")
        .annotate(uploaded_at=F("uploads__created_at"))
        .order_by("-uploaded_at", "-pk")
    )
    return {
        "exported_at": timezone.now().isoformat(),
        "format": "demolens-export-1",
        "profile": MeSerializer(user).data,
        "billing": _export_billing(user),
        "unverified_local_summaries": export_local_summaries(user),
        "demos": [{"name": d.public_name, "size_bytes": d.size_bytes, "source": d.source, "status": d.status,
                   "uploaded_at": d.uploaded_at.isoformat(), "match_id": getattr(getattr(d, "match", None), "id", None)} for d in demos],
        "match_stats": [{"match_id": r.match_id, "map": r.match.map_name, "kills": r.kills, "deaths": r.deaths, "assists": r.assists,
                         "damage": r.damage, "rounds": r.rounds, "rating": r.rating, "kast_pct": r.kast_pct} for r in stats],
        "highlights": [{"match_id": h.match_id, "type": h.type, "round": h.round_number, "label": h.label, "feedback": h.feedback}
                       for h in Highlight.objects.filter(match__in=[r.match for r in stats], steamid=user.steam_id)] if user.steam_id else [],
        "clips": [{"match_id": c.match_id, "kind": c.kind, "round": c.round_number, "status": c.status, "created_at": c.created_at.isoformat()}
                  for c in Clip.objects.filter(requested_by=user)],
        "teams": [{"team": m.team.name, "role": m.role, "share_stats": m.share_stats} for m in user.team_memberships.select_related("team")],
        "blocked_users": list(UserBlock.objects.filter(blocker=user).order_by("blocked__username").values_list("blocked__username", flat=True)),
        "friends": sorted(User.objects.filter(pk__in=friend_ids(user)).values_list("username", flat=True)),
        "notifications": [{"kind": n.kind, "data": n.data, "created_at": n.created_at.isoformat()} for n in user.notifications.all()],
        "registered_apps": [{"name": a.name, "redirect_uris": a.redirect_uris, "created_at": a.created_at.isoformat()} for a in user.oauth_apps.all()],
        "connected_apps": [{"app": g.app.name, "scopes": g.scopes, "since": g.created_at.isoformat()} for g in user.oauth_grants.select_related("app")],
        "api_keys": [{"name": k.name, "prefix": k.prefix, "scopes": k.scopes, "created_at": k.created_at.isoformat(), "revoked": k.revoked_at is not None}
                     for k in user.api_keys.all()],
        "webhooks": [{"url": w.url, "events": w.events, "active": w.active} for w in user.webhooks.all()],
        "coach_drills": [{"id": row.drill, "completed_at": row.completed_at.isoformat()}
                         for row in user.coach_drills.order_by("drill")],
        "ai_usage": [{"kind": a.kind, "model": a.model, "cost_usd": str(a.cost_usd), "at": a.created_at.isoformat()} for a in user.ai_usage.all()],
        "ai_reports": [{"match_id": r.match_id, "lang": r.lang, "text": r.text, "at": r.created_at.isoformat()} for r in user.ai_reports.all()],
    }


@method_decorator(never_cache, name="dispatch")
class ExportView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def get(self, request):
        body = json.dumps(build_export(request.user), indent=2, default=str)
        resp = HttpResponse(body, content_type="application/json")
        resp["Content-Disposition"] = 'attachment; filename="demolens-export.json"'
        return resp


def blockers(user) -> list[str]:
    """Reasons deletion must wait. A team others still belong to cannot just vanish under them."""
    out = []
    for t in Team.objects.filter(created_by=user).annotate(others=Count("memberships", filter=~Q(memberships__user=user))):
        if t.others:
            out.append(f"Team “{t.name}” still has {t.others} other member(s). Remove them or disband the team first.")
    return out


def delete_account(user) -> dict:
    """Delete `user` and what only they own. Returns counts for the response/log. Raises ValidationError on blockers."""
    from matches.models import Clip, Demo
    from matches.posters import poster_name

    problems = blockers(user)
    if problems:
        raise ValidationError({"detail": " ".join(problems), "code": "team_owner"})
    uid = user.pk
    files: list[str] = []
    with transaction.atomic():
        # Synchronization holds the same owner lock before creating local summaries.
        lock_summary_owner(uid)
        if not User.objects.filter(pk=uid).exists():
            raise NotFound("Account no longer exists.")
        mine = list(Demo.objects.select_for_update().filter(uploads__user=user).order_by('pk'))
        orphans = [d for d in mine if not d.uploads.exclude(user=user).exists()]
        for d in orphans:
            if d.file:
                files.append(d.file.name)
        orphan_ids = [d.pk for d in orphans]
        # Wait for any concurrent completion before collecting MP4s and thumbnails.
        clips = Clip.objects.select_for_update(of=("self",)).filter(
            Q(match__demo_id__in=orphan_ids) | Q(requested_by=user)).order_by("pk")
        for clip in clips.only("id", "file"):
            if clip.file:
                files.extend([clip.file.name, poster_name(clip.file.name)])
        Clip.objects.filter(requested_by=user).delete()  # clips I asked for in other people's matches are mine to remove
        Team.objects.filter(created_by=user).delete()  # solo teams only: blockers() refused the rest
        Demo.objects.filter(pk__in=orphan_ids).delete()  # cascades match, rounds, stats, highlights, positions, remaining clips
        user.delete()  # tokens, devices, keys, hooks, notifications, friends, AI rows cascade; stats in shared matches are unlinked
        job_ids = enqueue_deletions(files)
    cache.delete(f"email-rate:{uid}")
    pending = PendingFileDeletion.objects.filter(pk__in=job_ids).count()
    log.info("account deleted", extra={"event": "account_deleted", "user_id": uid, "demos_removed": len(orphans),
                                       "files": len(job_ids), "files_pending": pending})
    return {"demos_removed": len(orphans), "demos_kept_for_others": len(mine) - len(orphans),
            "files_removed": len(job_ids) - pending, "files_pending": pending}


class DeleteAccountView(APIView):
    """POST {username, password?} → permanently delete the account. The caller must type their own username, and their password
    when the account has one, so a stolen session token alone cannot erase an account."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def post(self, request):
        u = request.user
        if str(request.data.get("username") or "").strip().lower() != u.username.lower():
            raise ValidationError({"username": "Type your username exactly to confirm."})
        if u.has_usable_password() and not u.check_password(str(request.data.get("password") or "")):
            raise ValidationError({"password": "Wrong password.", "code": "invalid_password"})
        return Response(delete_account(u), status=status.HTTP_200_OK)
