"""Integrity review and appeals (spec §8). Players see whether a match is held out of the rankings and can ask for a human look;
staff work a queue and decide. Every decision is written to the audit log, and the risk score alone never changes a status."""
from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.notifications import notify

from . import integrity
from .analytics import _mine, _visible
from .models import Appeal, AuditLog, Match

MAX_APPEALS_PER_MATCH = 3
MIN_NOTE = 5
_STATUS_FIELDS = ("verification", "review_status", "risk_score")


def status_of(match: Match) -> str:
    """ok | held (risk above the ranking limit, not cleared) | flagged (a reviewer flagged it). Unverified matches are 'ok' here:
    they are not ranked because of their origin, which an appeal cannot change."""
    if match.review_status == "flagged":
        return "flagged"
    if match.verification != "unverified" and match.review_status != "cleared" and match.risk_score > integrity.LEADERBOARD_MAX_RISK:
        return "held"
    return "ok"


def _appeal_json(a: Appeal) -> dict:
    return {"id": a.id, "status": a.status, "message": a.message, "decision_note": a.decision_note, "created_at": a.created_at, "decided_at": a.decided_at}


class IntegrityView(APIView):
    """GET matches/<id>/integrity → my view of this match's integrity status. Players in the match only; no flag details are shown
    (they would teach evasion), just the status and whether they can appeal."""

    def get(self, request, match_id):
        match = _visible(request, match_id, fields=_STATUS_FIELDS)
        if not _mine(request.user).filter(match=match).exists():
            raise PermissionDenied("Only players in this match can see this.")
        st = status_of(match)
        mine = list(match.appeals.filter(user=request.user))
        can = st != "ok" and not any(a.status == Appeal.Status.OPEN for a in mine) and len(mine) < MAX_APPEALS_PER_MATCH
        return Response({"status": st, "can_appeal": can, "appeals": [_appeal_json(a) for a in mine]})


class AppealView(APIView):
    """POST matches/<id>/appeal {message} → ask for a human review."""

    def post(self, request, match_id):
        message = str(request.data.get("message") or "").strip()
        if not 10 <= len(message) <= 1000:
            raise ValidationError({"message": "Explain in 10 to 1000 characters why this match should be reviewed."})
        with transaction.atomic():
            _visible(request, match_id, fields=("id",))
            # A reviewer can clear the match while this request waits for the lock.
            match = get_object_or_404(Match.objects.select_for_update().only(*_STATUS_FIELDS), pk=match_id)
            if not _mine(request.user).filter(match=match).exists():
                raise PermissionDenied("Only players in this match can appeal.")
            if status_of(match) == "ok":
                raise ValidationError({"detail": "This match is not held or flagged, so there is nothing to appeal.", "code": "nothing_to_appeal"})
            mine = match.appeals.filter(user=request.user)
            if mine.filter(status=Appeal.Status.OPEN).exists():
                raise ValidationError({"detail": "You already have an open appeal for this match.", "code": "already_open"})
            if mine.count() >= MAX_APPEALS_PER_MATCH:
                raise ValidationError({"detail": "Appeal limit reached for this match.", "code": "limit"})
            a = Appeal.objects.create(match=match, user=request.user, message=message)
            AuditLog.objects.create(actor=request.user, action="appeal:opened", match=match, detail={"appeal": a.id})
        return Response(_appeal_json(a), status=201)


# ---------------------------------------------------------------- staff

def _match_brief(m: Match) -> dict:
    return {"id": m.id, "map": m.map_name, "rounds": m.rounds_played, "verification": m.verification, "risk_score": m.risk_score,
            "flags": [{"code": f["code"], "weight": f["weight"], "detail": f.get("detail", "")} for f in m.risk_flags],
            "review_status": m.review_status, "created_at": m.created_at}


class ReviewQueueView(APIView):
    """GET staff/review → open appeals (oldest first) and matches over the review threshold nobody has looked at yet."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        appeals = Appeal.objects.filter(status=Appeal.Status.OPEN).select_related("match", "user").order_by("created_at")[:100]
        unreviewed = Match.objects.filter(review_status="none", risk_score__gte=integrity.REVIEW_THRESHOLD).order_by("-risk_score", "-created_at")[:50]
        return Response({"appeals": [{**_appeal_json(a), "user": a.user.username, "match": _match_brief(a.match)} for a in appeals],
                         "unreviewed": [_match_brief(m) for m in unreviewed], "threshold": integrity.REVIEW_THRESHOLD})


def _note(request) -> str:
    note = str(request.data.get("note") or "").strip()
    if len(note) < MIN_NOTE:
        raise ValidationError({"note": f"Write a short reason ({MIN_NOTE}+ characters); it goes in the audit log."})
    return note[:500]


class ReviewMatchView(APIView):
    """POST staff/matches/<id>/review {status: cleared|flagged, note}"""
    permission_classes = [IsAdminUser]

    def post(self, request, match_id):
        new = request.data.get("status")
        if new not in ("cleared", "flagged"):
            raise ValidationError({"status": "Use cleared or flagged."})
        note = _note(request)
        with transaction.atomic():
            m = get_object_or_404(Match.objects.select_for_update(), pk=match_id)
            AuditLog.objects.create(actor=request.user, action=f"review:{new}", match=m, detail={
                "from": m.review_status, "risk_score": m.risk_score, "flags": [f["code"] for f in m.risk_flags], "note": note})
            Match.objects.filter(pk=m.pk).update(review_status=new)
        return Response({"id": m.id, "review_status": new})


class AppealDecideView(APIView):
    """POST staff/appeals/<id>/decide {decision: accept|reject, note} → accepting clears the match; the player is told either way."""
    permission_classes = [IsAdminUser]

    def post(self, request, appeal_id):
        decision = request.data.get("decision")
        if decision not in ("accept", "reject"):
            raise ValidationError({"decision": "Use accept or reject."})
        note = _note(request)
        with transaction.atomic():
            a = get_object_or_404(Appeal.objects.select_for_update().select_related("match", "user"), pk=appeal_id)
            if a.status != Appeal.Status.OPEN:
                raise ValidationError({"detail": "This appeal was already decided."})
            a.status = Appeal.Status.ACCEPTED if decision == "accept" else Appeal.Status.REJECTED
            a.decided_by, a.decision_note, a.decided_at = request.user, note, timezone.now()
            a.save(update_fields=["status", "decided_by", "decision_note", "decided_at"])
            if decision == "accept":
                Match.objects.filter(pk=a.match_id).update(review_status="cleared")
            AuditLog.objects.create(actor=request.user, action=f"appeal:{a.status}", match=a.match,
                                    detail={"appeal": a.id, "note": note, "match_review_status": "cleared" if decision == "accept" else a.match.review_status})
        notify(a.user, f"appeal_{a.status}", url=f"/matches/{a.match_id}", dedupe_key=f"appeal-{a.id}", map=a.match.map_name)
        return Response(_appeal_json(a))
