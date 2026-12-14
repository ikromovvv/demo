"""Operator endpoints (spec §4.3). Every change needs a written reason and leaves an AuditLog row; reading is scoped per area."""
from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Device
from billing import service as billing
from matches.models import Appeal, AuditLog, Clip, Demo, Match
from matches.tasks import process_demo

from . import flags
from .perms import SCOPES, Scope, scopes_of

User = get_user_model()
MIN_REASON = 5
STUCK_AFTER = timedelta(minutes=30)


def _reason(request) -> str:
    r = str(request.data.get("reason") or "").strip()
    if len(r) < MIN_REASON:
        raise ValidationError({"reason": f"Write a short reason ({MIN_REASON}+ characters); it goes in the audit log."})
    return r[:500]


def _user_row(u) -> dict:
    return {"id": u.id, "username": u.username, "email": u.email, "role": u.role, "is_active": u.is_active, "is_staff": u.is_staff,
            "date_joined": u.date_joined, "last_login": u.last_login, "credits": u.credits, "steam_id": u.steam_id or None,
            "faceit": u.faceit_nickname or None, "totp": u.totp_enabled}


def _audit_row(a) -> dict:
    return {"id": a.id, "at": a.created_at, "actor": a.actor.username if a.actor else None, "action": a.action,
            "match": a.match_id, "target_user": a.target_user.username if a.target_user else None, "detail": a.detail}


class Overview(APIView):
    permission_classes = [Scope]
    scope = "overview"

    def get(self, request):
        now = timezone.now()
        day = now - timedelta(days=1)
        demos = dict(Demo.objects.values_list("status").annotate(n=Count("id")))
        clips = dict(Clip.objects.values_list("status").annotate(n=Count("id")))
        stuck = Demo.objects.filter(status=Demo.Status.PARSING, created_at__lt=now - STUCK_AFTER).count()
        stored_demos = Demo.objects.exclude(file="").exclude(file__isnull=True).aggregate(n=Count("id"), b=Sum("size_bytes"))
        stored_clips = Clip.objects.exclude(file="").exclude(file__isnull=True).aggregate(n=Count("id"), b=Sum("size_bytes"))
        seen = cache.get("render-agent-last-seen")
        return Response({
            "users": {"total": User.objects.count(), "new_7d": User.objects.filter(date_joined__gte=now - timedelta(days=7)).count(),
                      "pro": User.objects.filter(role=User.Role.PRO).count(), "suspended": User.objects.filter(is_active=False).count()},
            "matches": {"total": Match.objects.count(), "held_or_flagged": Match.objects.exclude(verification="verified").count()},
            "demos": {"by_status": demos, "failed_24h": Demo.objects.filter(status=Demo.Status.FAILED, created_at__gte=day).count(), "stuck_parsing": stuck},
            "clips": {"by_status": clips, "failed_24h": Clip.objects.filter(status=Clip.Status.FAILED, created_at__gte=day).count()},
            "storage": {"demo_files": stored_demos["n"], "demo_bytes": stored_demos["b"] or 0, "clip_files": stored_clips["n"], "clip_bytes": stored_clips["b"] or 0},
            "render_agent_last_seen": seen, "open_appeals": Appeal.objects.filter(status=Appeal.Status.OPEN).count(),
        })


class UsersList(APIView):
    permission_classes = [Scope]
    scope = "users"

    def get(self, request):
        qs = User.objects.all().order_by("-date_joined")
        q = str(request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(steam_id=q) | Q(faceit_nickname__icontains=q))
        if request.query_params.get("suspended") == "1":
            qs = qs.filter(is_active=False)
        return Response({"results": [_user_row(u) for u in qs[:50]]})


class UserDetail(APIView):
    permission_classes = [Scope]
    scope = "users"

    def get(self, request, user_id):
        u = get_object_or_404(User, pk=user_id)
        sub = getattr(u, "subscription", None)
        return Response({**_user_row(u), "admin_scopes": u.admin_scopes if u.is_staff else [],
                         "subscription_end": sub.period_end if sub else None,
                         "matches": Match.objects.filter(demo__uploads__user=u).count(),
                         "devices": Device.objects.filter(user=u, revoked_at__isnull=True).count(),
                         "audit": [_audit_row(a) for a in AuditLog.objects.filter(target_user=u).select_related("actor")[:20]]})


class UserAction(APIView):
    """POST {action, reason, ...}: suspend | restore | grant_pro {days} | set_credits {credits} | set_scopes {scopes} (superuser only)."""
    permission_classes = [Scope]
    scope = "users"

    def post(self, request, user_id):
        action = request.data.get("action")
        reason = _reason(request)
        actor = request.user
        with transaction.atomic():
            u = get_object_or_404(User.objects.select_for_update(), pk=user_id)
            detail: dict = {"reason": reason}
            if action in ("suspend", "restore"):
                if u.pk == actor.pk:
                    raise ValidationError({"detail": "You cannot suspend yourself.", "code": "self"})
                if (u.is_staff or u.is_superuser) and not actor.is_superuser:
                    raise PermissionDenied("Only a superuser can suspend or restore staff accounts.")
                User.objects.filter(pk=u.pk).update(is_active=(action == "restore"))
                if action == "suspend":
                    Token.objects.filter(user=u).delete()
                    Device.objects.filter(user=u, revoked_at__isnull=True).update(revoked_at=timezone.now())
            elif action == "grant_pro":
                try:
                    days = int(request.data.get("days"))
                    billing.grant(u, days, source="admin", kind="admin", note=f"{actor.username}: {reason}"[:200])
                except (TypeError, ValueError):
                    raise ValidationError({"days": "Give a whole number of days within the allowed range."})
                detail["days"] = days
            elif action == "set_credits":
                try:
                    credits = int(request.data.get("credits"))
                except (TypeError, ValueError):
                    raise ValidationError({"credits": "Give a whole number."})
                if not 0 <= credits <= 100000:
                    raise ValidationError({"credits": "Between 0 and 100000."})
                detail.update({"from": u.credits, "to": credits})
                User.objects.filter(pk=u.pk).update(credits=credits)
            elif action == "set_scopes":
                if not actor.is_superuser:
                    raise PermissionDenied("Only a superuser can change admin permissions.")
                scopes = request.data.get("scopes")
                if not isinstance(scopes, list) or any(s not in SCOPES for s in scopes):
                    raise ValidationError({"scopes": f"Choose from: {', '.join(SCOPES)}."})
                if scopes and not u.is_staff:
                    raise ValidationError({"detail": "Only staff accounts can hold admin permissions.", "code": "not_staff"})
                detail.update({"from": u.admin_scopes, "to": scopes})
                User.objects.filter(pk=u.pk).update(admin_scopes=sorted(set(scopes)))
            else:
                raise ValidationError({"action": "Unknown action."})
            AuditLog.objects.create(actor=actor, action=f"user:{action}", target_user=u, detail=detail)
        u.refresh_from_db()
        return Response(_user_row(u))


class Processing(APIView):
    permission_classes = [Scope]
    scope = "processing"

    def get(self, request):
        now = timezone.now()
        problem = Demo.objects.filter(Q(status__in=[Demo.Status.FAILED, Demo.Status.NEEDS_ATTENTION]) |
                                      Q(status=Demo.Status.PARSING, created_at__lt=now - STUCK_AFTER)).order_by("-created_at")[:50]
        clips = Clip.objects.filter(status__in=[Clip.Status.QUEUED, Clip.Status.RENDERING, Clip.Status.FAILED]).order_by("-created_at")[:50]
        devices = Device.objects.filter(revoked_at__isnull=True, last_seen__gte=now - timedelta(days=1)).order_by("-last_seen")[:20]
        return Response({
            "demos": [{"id": d.id, "name": d.original_name, "status": d.status, "error": d.error[:300], "attempts": d.attempts, "source": d.source,
                       "size_bytes": d.size_bytes, "created_at": d.created_at, "has_file": bool(d.file)} for d in problem],
            "clips": [{"id": c.id, "match": c.match_id, "kind": c.kind, "status": c.status, "attempts": c.attempts, "agent": c.agent,
                       "error": c.error[:300], "created_at": c.created_at, "claimed_at": c.claimed_at} for c in clips],
            "agents": [{"id": d.id, "name": d.name, "user": d.user.username, "version": d.version, "os": d.os, "last_seen": d.last_seen, "health": d.health}
                       for d in devices.select_related("user")],
            "render_agent_last_seen": cache.get("render-agent-last-seen"),
        })


class DemoReprocess(APIView):
    permission_classes = [Scope]
    scope = "processing"

    def post(self, request, demo_id):
        reason = _reason(request)
        d = get_object_or_404(Demo, pk=demo_id)
        if not d.file:
            raise ValidationError({"detail": "The raw file is gone (retention), so it cannot be parsed again.", "code": "no_file"})
        AuditLog.objects.create(actor=request.user, action="demo:reprocess", detail={"demo": d.id, "from": d.status, "reason": reason})
        Demo.objects.filter(pk=d.pk).update(status=Demo.Status.DOWNLOADED)
        process_demo.delay(d.id)
        return Response({"id": d.id, "status": "queued"})


class AuditList(APIView):
    permission_classes = [Scope]
    scope = "audit"

    def get(self, request):
        qs = AuditLog.objects.select_related("actor", "target_user")
        a = str(request.query_params.get("action") or "").strip()
        if a:
            qs = qs.filter(action__startswith=a)
        who = str(request.query_params.get("actor") or "").strip()
        if who:
            qs = qs.filter(actor__username__iexact=who)
        return Response({"results": [_audit_row(x) for x in qs[:100]]})


class FlagsView(APIView):
    permission_classes = [Scope]
    scope = "flags"

    def get(self, request):
        return Response({"flags": [{"key": k, "description": d, "enabled": flags.is_on(k)} for k, (_, d) in flags.DEFAULTS.items()]})

    def put(self, request):
        key = request.data.get("key")
        if key not in flags.DEFAULTS or not isinstance(request.data.get("enabled"), bool):
            raise ValidationError({"detail": "Send a known key and enabled true/false."})
        reason = _reason(request)
        enabled = request.data["enabled"]
        before = flags.is_on(key)
        with transaction.atomic():
            flags.set_flag(key, enabled, request.user)
            AuditLog.objects.create(actor=request.user, action="flag:set", detail={"key": key, "from": before, "to": enabled, "reason": reason})
        return Response({"key": key, "enabled": enabled})
