"""OAuth 2.0 Device Authorization Grant (RFC 8628) for the desktop agent (spec §4.2).

agent: POST device/code            -> device_code (secret), user_code (shown to the user), verification_uri
user : POST device/approve {code}  -> signed in on the website, approves the code
agent: POST device/token           -> authorization_pending | slow_down | expired_token | {access, refresh}
agent: POST device/refresh         -> rotated pair; an already-used refresh token revokes the device
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config.live_events import device_changed

from .models import Device, DeviceCode

CODE_TTL = timedelta(minutes=10)
ACCESS_TTL = timedelta(hours=1)
POLL_INTERVAL = 5
USER_CODE_ALPHABET = "BCDFGHJKLMNPQRSTVWXZ23456789"  # no vowels or look-alikes: never spells a word, hard to misread
MAX_DEVICES = 10


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user_code() -> str:
    raw = "".join(secrets.choice(USER_CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def _norm(code: str) -> str:
    c = "".join(ch for ch in str(code).upper() if ch.isalnum())
    return f"{c[:4]}-{c[4:]}" if len(c) == 8 else ""


def _issue(device: Device) -> dict:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    device.prev_refresh_hash = device.refresh_hash if device.pk else ""
    device.access_hash, device.refresh_hash = digest(access), digest(refresh)
    device.access_expires = timezone.now() + ACCESS_TTL
    return {"access_token": access, "refresh_token": refresh, "expires_in": int(ACCESS_TTL.total_seconds()),
            "token_type": "Device"}


def device_from_request(request) -> Device | None:
    """`Authorization: Device <access>` -> an active Device, or None."""
    given = request.headers.get("Authorization", "")
    if not given.startswith("Device "):
        return None
    d = Device.objects.filter(access_hash=digest(given[7:]), revoked_at__isnull=True,
                              access_expires__gt=timezone.now()).select_related("user").first()
    return d


class DeviceCodeView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "device_code"

    def post(self, request):
        device_code = secrets.token_urlsafe(32)
        for _ in range(5):
            code = _user_code()
            if not DeviceCode.objects.filter(user_code=code).exists():
                break
        DeviceCode.objects.filter(expires_at__lt=timezone.now()).delete()
        DeviceCode.objects.create(
            device_code_hash=digest(device_code), user_code=code, expires_at=timezone.now() + CODE_TTL,
            name=str(request.data.get("name") or "Desktop agent")[:64], os=str(request.data.get("os") or "")[:32],
            version=str(request.data.get("version") or "")[:32])
        return Response({"device_code": device_code, "user_code": code,
                         "verification_uri": f"{settings.FRONTEND_URL.rstrip('/')}/settings#devices",
                         "expires_in": int(CODE_TTL.total_seconds()), "interval": POLL_INTERVAL})


class DeviceApproveView(APIView):
    """Signed-in user approves the code shown by their agent. Only an exact, unexpired, unused code works."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "device_approve"

    def post(self, request):
        code = _norm(request.data.get("code", ""))
        dc = DeviceCode.objects.filter(user_code=code, expires_at__gt=timezone.now(), approved_by__isnull=True, redeemed=False).first() if code else None
        if not dc:
            return Response({"detail": "Code not found or expired."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.devices.filter(revoked_at__isnull=True).count() >= MAX_DEVICES:
            return Response({"detail": f"At most {MAX_DEVICES} devices; remove one first."}, status=status.HTTP_400_BAD_REQUEST)
        dc.approved_by = request.user
        dc.save(update_fields=["approved_by"])
        return Response({"name": dc.name, "os": dc.os})


class DeviceTokenView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = []  # paced by `interval` / slow_down below, as the RFC prescribes

    def post(self, request):
        from rest_framework.exceptions import ValidationError

        raw = request.data.get("device_code")
        if not isinstance(raw, str) or not raw:
            raise ValidationError({"detail": "device_code is required."})
        with transaction.atomic():
            dc = DeviceCode.objects.select_for_update().filter(device_code_hash=digest(raw)).first()
            now = timezone.now()
            if not dc or dc.redeemed or dc.expires_at <= now:
                return Response({"error": "expired_token"}, status=status.HTTP_400_BAD_REQUEST)
            too_fast = dc.last_polled_at and (now - dc.last_polled_at).total_seconds() < POLL_INTERVAL - 1
            dc.last_polled_at = now
            if too_fast:
                dc.save(update_fields=["last_polled_at"])
                return Response({"error": "slow_down"}, status=status.HTTP_400_BAD_REQUEST)
            if not dc.approved_by_id:
                dc.save(update_fields=["last_polled_at"])
                return Response({"error": "authorization_pending"}, status=status.HTTP_400_BAD_REQUEST)
            device = Device(user=dc.approved_by, name=dc.name, os=dc.os, version=dc.version)
            tokens = _issue(device)
            device.save()
            dc.redeemed = True
            dc.save(update_fields=["redeemed", "last_polled_at"])
            device_changed(device.user_id)
        return Response({**tokens, "device_id": device.id})


class DeviceRefreshView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "device_code"

    def post(self, request):
        raw = request.data.get("refresh_token")
        h = digest(raw) if isinstance(raw, str) and raw else ""
        with transaction.atomic():
            d = Device.objects.select_for_update().filter(refresh_hash=h, revoked_at__isnull=True).first() if h else None
            if not d:
                reused = Device.objects.filter(prev_refresh_hash=h, revoked_at__isnull=True).first() if h else None
                if reused:  # an old refresh token came back: someone copied it. Cut the device off.
                    reused.revoked_at = timezone.now()
                    reused.save(update_fields=["revoked_at"])
                    device_changed(reused.user_id)
                return Response({"error": "invalid_grant"}, status=status.HTTP_400_BAD_REQUEST)
            tokens = _issue(d)
            d.save()
        return Response(tokens)


class DevicesView(APIView):
    """GET → my devices. DELETE devices/<id> is DeviceDetailView."""

    def get(self, request):
        rows = [{"id": d.id, "name": d.name, "os": d.os, "version": d.version, "created_at": d.created_at,
                 "last_seen": d.last_seen, "health": d.health}
                for d in request.user.devices.filter(revoked_at__isnull=True)]
        return Response({"results": rows})


class DeviceDetailView(APIView):
    def delete(self, request, pk):
        n = request.user.devices.filter(pk=pk, revoked_at__isnull=True).update(revoked_at=timezone.now())
        if n:
            device_changed(request.user.pk)
        return Response(status=status.HTTP_204_NO_CONTENT if n else status.HTTP_404_NOT_FOUND)
