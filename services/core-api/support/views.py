"""Support tickets. Users see only their own and never staff-internal notes; staff work them from the admin panel (scope `support`)."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.notifications import notify
from adminpanel.perms import Scope
from matches.models import AuditLog, DemoUpload, Match

from .models import Ticket, TicketMessage

MAX_OPEN_PER_USER = 5
MAX_MESSAGES = 200


def _body(request) -> str:
    b = str(request.data.get("body") or "").strip()
    if not b:
        raise ValidationError({"body": "Write a message."})
    if len(b) > 4000:
        raise ValidationError({"body": "Keep it under 4000 characters."})
    return b


def _msg(m: TicketMessage, staff_view: bool) -> dict:
    out = {"id": m.id, "from_staff": m.from_staff, "body": m.body, "at": m.created_at}
    if staff_view:
        out.update({"internal": m.internal, "author": m.author.username if m.author else None})
    return out


def _ticket(t: Ticket, staff_view: bool = False) -> dict:
    out = {"id": t.id, "subject": t.subject, "category": t.category, "status": t.status, "match": t.match_id, "created_at": t.created_at, "updated_at": t.updated_at}
    if staff_view:
        out.update({"user": t.user.username, "user_id": t.user_id, "assignee": t.assignee.username if t.assignee else None})
    return out


def _detail(t: Ticket, staff_view: bool) -> dict:
    msgs = t.messages.select_related("author")
    if not staff_view:
        msgs = msgs.filter(internal=False)
    return {**_ticket(t, staff_view), "messages": [_msg(m, staff_view) for m in msgs]}


class MyTickets(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ticket"

    def get(self, request):
        return Response({"results": [_ticket(t) for t in Ticket.objects.filter(user=request.user)[:100]],
                         "categories": [{"value": v, "label": l} for v, l in Ticket.Category.choices]})

    def post(self, request):
        subject = str(request.data.get("subject") or "").strip()
        if not 3 <= len(subject) <= 120:
            raise ValidationError({"subject": "Give a subject of 3 to 120 characters."})
        category = request.data.get("category") or "other"
        if category not in Ticket.Category.values:
            raise ValidationError({"category": "Unknown category."})
        body = _body(request)
        match = None
        if request.data.get("match"):
            try:
                match = Match.objects.get(pk=int(request.data["match"]), demo__uploads__user=request.user)
            except (Match.DoesNotExist, ValueError, TypeError):
                raise ValidationError({"match": "That match is not one of yours."})
        with transaction.atomic():
            if Ticket.objects.filter(user=request.user).exclude(status=Ticket.Status.CLOSED).count() >= MAX_OPEN_PER_USER:
                raise ValidationError({"detail": f"You already have {MAX_OPEN_PER_USER} open tickets. Close one or wait for an answer.", "code": "too_many_open"})
            t = Ticket.objects.create(user=request.user, subject=subject, category=category, match=match)
            TicketMessage.objects.create(ticket=t, author=request.user, body=body)
        return Response(_detail(t, False), status=201)


class MyTicket(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ticket"

    def get(self, request, ticket_id):
        return Response(_detail(get_object_or_404(Ticket, pk=ticket_id, user=request.user), False))

    def post(self, request, ticket_id):
        """{body} → reply (reopens an answered or closed ticket); {close: true} → close it."""
        with transaction.atomic():
            t = get_object_or_404(Ticket.objects.select_for_update(), pk=ticket_id, user=request.user)
            if request.data.get("close") is True:
                Ticket.objects.filter(pk=t.pk).update(status=Ticket.Status.CLOSED)
            else:
                body = _body(request)
                if t.messages.count() >= MAX_MESSAGES:
                    raise ValidationError({"detail": "This ticket is full. Open a new one.", "code": "full"})
                TicketMessage.objects.create(ticket=t, author=request.user, body=body)
                Ticket.objects.filter(pk=t.pk).update(status=Ticket.Status.OPEN)
        t.refresh_from_db()
        return Response(_detail(t, False))


# ---------------------------------------------------------------- staff (scope: support)

class StaffTickets(APIView):
    permission_classes = [Scope]
    scope = "support"

    def get(self, request):
        qs = Ticket.objects.select_related("user", "assignee")
        st = request.query_params.get("status") or "active"
        qs = qs.exclude(status=Ticket.Status.CLOSED) if st == "active" else qs.filter(status=st) if st in Ticket.Status.values else qs
        q = str(request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(subject__icontains=q) | Q(user__username__icontains=q) | Q(user__email__icontains=q))
        if request.query_params.get("mine") == "1":
            qs = qs.filter(assignee=request.user)
        counts = dict(Ticket.objects.values_list("status").annotate(n=Count("id")))
        # waiting-for-staff first, oldest activity first within it
        rows = sorted(qs[:200], key=lambda t: (t.status != Ticket.Status.OPEN, t.updated_at if t.status == Ticket.Status.OPEN else -t.updated_at.timestamp()))
        return Response({"results": [_ticket(t, True) for t in rows], "counts": counts})


class StaffTicket(APIView):
    permission_classes = [Scope]
    scope = "support"

    def get(self, request, ticket_id):
        return Response(_detail(get_object_or_404(Ticket.objects.select_related("user", "assignee"), pk=ticket_id), True))

    def post(self, request, ticket_id):
        """{body, internal?} reply or note · {status} open/closed · {assign: "me"|null}"""
        with transaction.atomic():
            t = get_object_or_404(Ticket.objects.select_for_update().select_related("user"), pk=ticket_id)
            if "assign" in request.data:
                a = request.user if request.data["assign"] == "me" else None
                if request.data["assign"] not in ("me", None):
                    raise ValidationError({"assign": "Use \"me\" or null."})
                Ticket.objects.filter(pk=t.pk).update(assignee=a)
                AuditLog.objects.create(actor=request.user, action="ticket:assign", target_user=t.user, detail={"ticket": t.id, "to": a.username if a else None})
            if request.data.get("status") in ("open", "closed"):
                Ticket.objects.filter(pk=t.pk).update(status=request.data["status"])
                AuditLog.objects.create(actor=request.user, action=f"ticket:{request.data['status']}", target_user=t.user, detail={"ticket": t.id, "from": t.status})
            if request.data.get("body"):
                body = _body(request)
                internal = request.data.get("internal") is True
                TicketMessage.objects.create(ticket=t, author=request.user, from_staff=True, internal=internal, body=body)
                if not internal:
                    Ticket.objects.filter(pk=t.pk).update(status=Ticket.Status.ANSWERED, assignee=t.assignee or request.user)
                    transaction.on_commit(lambda: notify(t.user, "ticket_reply", url=f"/support?ticket={t.id}", subject=t.subject[:60], dedupe_key=f"ticket:{t.id}:{t.messages.count()}"))
        t.refresh_from_db()
        return Response(_detail(t, True))
