"""Signed outgoing webhooks (spec §5.12, §9 "webhook signature verification").

Delivery: POST JSON, headers
  X-DemoLens-Event, X-DemoLens-Delivery (id), X-DemoLens-Signature: t=<unix>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>
The receiver recomputes the HMAC and rejects old timestamps (replay). Safety: HTTPS only, the host must resolve only to
public addresses (checked when the hook is created and again right before each send), redirects are not followed, 5 s timeout,
the response body is ignored. A hook with 10 consecutive failures is switched off."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .entitlements import limit
from .models import WEBHOOK_EVENTS, WEBHOOK_MAX_FAILURES, User, Webhook, WebhookDelivery

log = logging.getLogger(__name__)
TIMEOUT_S = 5
USER_EVENTS = tuple(e for e in WEBHOOK_EVENTS if e != "ping")


def check_url(url: str) -> None:
    """Raise ValueError unless the URL is https and every address its host resolves to is public (blocks SSRF to localhost,
    the LAN and cloud metadata addresses)."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Use an https:// address.")
    if parts.username or parts.password:
        raise ValueError("The address must not contain credentials.")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError("That host name does not resolve.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("The address must be a public internet host.")


def sign(secret: str, ts: int, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):  # a redirect could point at an internal address
        return None


def _post(url: str, headers: dict, body: bytes) -> int:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with opener.open(req, timeout=TIMEOUT_S) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _webhook_slots(owner):
    # Reserve slots before filtering for enabled hooks or a particular event.
    return owner.webhooks.order_by("pk").values_list("pk", flat=True)[:limit(owner, "webhooks")]


def _hook_within_plan(hook: Webhook) -> bool:
    owner = hook.user
    return owner.is_active and owner.webhooks.filter(pk=hook.pk, pk__in=_webhook_slots(owner)).exists()


def _hook_for_use(owner, pk: int) -> Webhook:
    hook = get_object_or_404(Webhook.objects.select_related("user"), user=owner, pk=pk)
    if not _hook_within_plan(hook):
        raise PermissionDenied("Webhook unavailable under your current plan.")
    return hook


@shared_task(bind=True, max_retries=3)
def deliver(self, delivery_id: int) -> None:
    d = WebhookDelivery.objects.select_related("webhook__user").filter(pk=delivery_id).first()
    if not d or d.ok or not d.webhook.active or not _hook_within_plan(d.webhook):
        return
    hook = d.webhook
    d.attempts += 1
    body = json.dumps({"id": d.event_id, "event": d.event, "created": int(d.created_at.timestamp()), "data": d.payload}, sort_keys=True).encode()
    ts = int(time.time())
    headers = {"Content-Type": "application/json", "User-Agent": "DemoLens-Webhooks/1", "X-DemoLens-Event": d.event,
               "X-DemoLens-Delivery": str(d.id), "X-DemoLens-Signature": f"t={ts},v1={sign(hook.secret, ts, body)}"}
    code, err = None, ""
    try:
        check_url(hook.url)  # again at send time: DNS may have changed since the hook was created
        code = _post(hook.url, headers, body)
        ok = 200 <= code < 300
        if not ok:
            err = f"HTTP {code}"
    except Exception as e:  # noqa: BLE001  network errors, refused redirects, bad DNS
        ok, err = False, (str(getattr(e, "reason", e)) or type(e).__name__)[:200]
    d.ok, d.status_code, d.error = ok, code, err
    d.save(update_fields=["ok", "status_code", "error", "attempts"])
    if ok:
        if hook.consecutive_failures:
            Webhook.objects.filter(pk=hook.pk).update(consecutive_failures=0)
        return
    if d.attempts <= self.max_retries:
        raise self.retry(countdown=30 * 4 ** (d.attempts - 1))  # 30 s, 2 min, 8 min
    hook.consecutive_failures += 1
    hook.active = hook.consecutive_failures < WEBHOOK_MAX_FAILURES
    hook.save(update_fields=["consecutive_failures", "active"])
    log.warning("webhook %s failed after retries: %s", hook.pk, err)


def emit(user, event: str, event_id: str, data: dict) -> None:
    """Queue this event for each of the user's active hooks that subscribed to it. Never raises into the caller."""
    try:
        owner = User.objects.filter(pk=user.pk, is_active=True).first()
        if owner is None:
            return
        for hook in owner.webhooks.filter(pk__in=_webhook_slots(owner), active=True):
            if event not in hook.events:
                continue
            d, created = WebhookDelivery.objects.get_or_create(webhook=hook, event_id=event_id, defaults={"event": event, "payload": data})
            if created:
                deliver.delay(d.id)
    except Exception:  # noqa: BLE001
        log.exception("webhook emit failed for user %s", user.pk)


def _public(h: Webhook, *, suspended: bool = False) -> dict:
    return {"id": h.id, "url": h.url, "events": h.events, "active": h.active, "consecutive_failures": h.consecutive_failures,
            "created_at": h.created_at, "suspended": suspended}


class WebhooksView(APIView):
    """GET → my hooks (never the secret). POST {url, events} → create; the secret is in this response only."""

    def get(self, request):
        owner = get_object_or_404(User, pk=request.user.pk)
        hooks = owner.webhooks.annotate(within_plan=Q(pk__in=_webhook_slots(owner))).order_by("-created_at")
        return Response({"results": [_public(h, suspended=not h.within_plan) for h in hooks], "events": list(USER_EVENTS)})

    def post(self, request):
        url = str(request.data.get("url") or "").strip()
        events = request.data.get("events")
        if not isinstance(events, list) or not events or any(e not in USER_EVENTS for e in events):
            raise ValidationError({"events": f"Choose at least one of: {', '.join(USER_EVENTS)}."})
        try:
            check_url(url)
        except ValueError as e:
            raise ValidationError({"url": str(e)})
        with transaction.atomic():
            owner = User.objects.select_for_update().filter(pk=request.user.pk, is_active=True).first()
            if owner is None:
                raise NotAuthenticated()
            cap = limit(owner, "webhooks")
            if owner.webhooks.count() >= cap:
                raise ValidationError({"detail": f"Your plan allows {cap} webhooks."})
            secret = "whsec_" + secrets.token_urlsafe(32)
            hook = Webhook.objects.create(user=owner, url=url[:300], secret=secret, events=sorted(set(events)))
        return Response({**_public(hook), "secret": secret}, status=status.HTTP_201_CREATED)


class WebhookDetailView(APIView):
    def delete(self, request, pk):
        get_object_or_404(Webhook, pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        """POST → re-enable a hook that was switched off after repeated failures."""
        hook = _hook_for_use(request.user, pk)
        hook.active, hook.consecutive_failures = True, 0
        hook.save(update_fields=["active", "consecutive_failures"])
        return Response(_public(hook))


class WebhookTestView(APIView):
    """POST → send a signed `ping` now so the owner can check their receiver."""

    def post(self, request, pk):
        hook = _hook_for_use(request.user, pk)
        d = WebhookDelivery.objects.create(webhook=hook, event="ping", event_id=f"ping:{secrets.token_hex(6)}", payload={"hello": "world"})
        deliver.apply(args=[d.id])  # in-process, no retries: the owner is waiting for the answer
        d.refresh_from_db()
        return Response({"ok": d.ok, "status_code": d.status_code, "error": d.error})


class WebhookDeliveriesView(APIView):
    def get(self, request, pk):
        hook = get_object_or_404(Webhook, pk=pk, user=request.user)
        return Response({"results": [{"id": d.id, "event": d.event, "ok": d.ok, "status_code": d.status_code, "error": d.error,
                                      "attempts": d.attempts, "created_at": d.created_at} for d in hook.deliveries.all()[:20]]})
