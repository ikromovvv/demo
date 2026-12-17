"""Accept only private and unverified summaries from linked desktop devices."""

import json
import re

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import permissions, status
from rest_framework.exceptions import APIException, ParseError
from rest_framework.parsers import BaseParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .devices import DeviceSelfView, _authorized_devices
from .models import LocalSummary
from .summary_privacy import lock_summary_owner

MAX_BODY = 4096
MAX_COUNTER = 2**63 - 1
COUNTERS = ("file_size", "rounds", "highlights")
FIELDS = frozenset(("schema_version", "sha256", "parser_version", *COUNTERS))
DIGEST = re.compile(r"[0-9a-f]{64}")
PARSER_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)+")


class BodyTooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "Summary exceeds 4096 bytes."


def _unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate member")
        data[key] = value
    return data


class SummaryParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        raw = stream.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise BodyTooLarge()
        try:
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        except (ValueError, RecursionError):
            raise ParseError("Invalid summary JSON.") from None

        if (
            not isinstance(data, dict)
            or data.keys() != FIELDS
            or data["schema_version"] != "1"
            or not isinstance(data["sha256"], str)
            or not DIGEST.fullmatch(data["sha256"])
            or not isinstance(data["parser_version"], str)
            or len(data["parser_version"]) > 32
            or not PARSER_VERSION.fullmatch(data["parser_version"])
            or any(type(data[key]) is not int or not 0 <= data[key] <= MAX_COUNTER for key in COUNTERS)
        ):
            raise ParseError("Invalid summary fields.")
        return data


@method_decorator(never_cache, name="dispatch")
class DeviceSummaryView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    parser_classes = [SummaryParser]

    def post(self, request):
        if not settings.LOCAL_SUMMARY_SYNC_ENABLED:
            return Response(status=status.HTTP_404_NOT_FOUND)
        identity = _authorized_devices(request).values_list("pk", "user_id").first()
        if identity is None:
            return DeviceSelfView.unauthorized()
        data = request.data
        if not data:
            raise ParseError("Summary is required.")
        return self._save(request, identity, data)

    @transaction.atomic
    def _save(self, request, identity, data):
        device_id, owner_id = identity
        # Account deletion takes the same lock before collecting private rows.
        # It also serializes writes from different devices for this owner.
        lock_summary_owner(owner_id)
        device = _authorized_devices(request).select_for_update().filter(pk=device_id, user_id=owner_id).first()
        if device is None or device.access_expires <= timezone.now():
            return DeviceSelfView.unauthorized()
        summary, created = LocalSummary.objects.get_or_create(
            owner_id=owner_id,
            sha256=data["sha256"],
            parser_version=data["parser_version"],
            defaults=data,
        )
        if not created and any(getattr(summary, key) != value for key, value in data.items()):
            return Response({"detail": "Summary conflicts with an existing record."}, status=status.HTTP_409_CONFLICT)
        return Response({"id": summary.pk}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
