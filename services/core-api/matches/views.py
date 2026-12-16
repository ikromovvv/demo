import hashlib

from django.conf import settings
from django.core.files.base import File
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q, Sum
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from adminpanel import flags
from .models import Demo, DemoUpload, Highlight, Match, PlayerMatchStat
from .serializers import DemoSerializer, HighlightSerializer, MatchDetailSerializer, MatchListSerializer, public_demo_error
from .tasks import dispatch_demo

CS2_DEMO_MAGIC = b"PBDEMS2\x00"


def _hash_upload(f) -> str:
    h = hashlib.sha256()
    for chunk in f.chunks():
        h.update(chunk)
    f.seek(0)
    return h.hexdigest()


class DemoUploadView(APIView):
    """Manual demo import (spec §5.2 fallback). Validates CS2 magic bytes, dedupes by sha256."""

    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def post(self, request):
        if not flags.is_on("uploads"):
            return Response({"detail": "Uploads are paused right now. Try again later.", "code": "uploads_paused"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        f = request.FILES.get("file")
        if f is None:
            raise ValidationError({"file": "Attach a .dem file."})
        if not f.name.lower().endswith(".dem"):
            raise ValidationError({"file": "Only .dem files are accepted."})
        if f.size > settings.DEMO_MAX_UPLOAD_BYTES:
            raise ValidationError({"file": f"File exceeds {settings.DEMO_MAX_UPLOAD_BYTES // (1024 * 1024)} MB."})
        head = f.read(8)
        f.seek(0)
        if head != CS2_DEMO_MAGIC:
            raise ValidationError({"file": "Not a CS2 demo (bad header). CS:GO demos are not supported."})

        from accounts.entitlements import storage_check

        digest = _hash_upload(f)
        full = storage_check(request.user, f.size)
        if full and not DemoUpload.objects.filter(user=request.user, demo__sha256=digest).exists():  # re-sending a demo you already hold adds nothing
            return Response({"code": "storage_quota", "detail": full}, status=status.HTTP_403_FORBIDDEN)
        created = False
        try:
            with transaction.atomic():
                demo, created = Demo.objects.get_or_create(
                    sha256=digest,
                    defaults={"original_name": f.name[:255], "size_bytes": f.size, "file": File(f, name=f.name)},
                )
        except IntegrityError:  # concurrent upload of the same file
            demo = Demo.objects.get(sha256=digest)
        if not created and not demo.file:  # same bytes (hash matched): restore a file the retention job removed
            f.seek(0)
            demo.file.save(f.name, File(f), save=False)
            demo.raw_retention_until = demo.retention_warned_at = None
            demo.save(update_fields=["file", "raw_retention_until", "retention_warned_at"])
        DemoUpload.objects.get_or_create(user=request.user, demo=demo)

        if created or Demo.objects.filter(pk=demo.pk, status=Demo.Status.FAILED).update(status=Demo.Status.DOWNLOADED):
            transaction.on_commit(lambda: dispatch_demo(demo.id))
        demo.refresh_from_db()
        return Response(DemoSerializer(demo).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class DemoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DemoSerializer

    def get_queryset(self):
        return Demo.objects.filter(uploads__user=self.request.user).select_related("match").order_by("-created_at")

    @action(detail=False, methods=["get"])
    def progress(self, request):
        """Batch status reads without fetching parser output or replay JSON."""
        ids = request.query_params.get("ids", "").split(",")
        if len(ids) > 50 or any(not (v.isascii() and v.isdecimal() and 0 < len(v) <= 19
                                    and 0 < int(v) < 2**63) for v in ids):
            raise ValidationError({"ids": "Select one to fifty demo IDs."})
        rows = self.get_queryset().filter(pk__in=set(map(int, ids))).values(
            "id", "status", "match__id",
        )
        return Response({"results": [{"id": r["id"], "status": r["status"], "error": public_demo_error(r["status"]),
                                      "match_id": r["match__id"]} for r in rows]},
                        headers={"Cache-Control": "private, no-store"})

    @action(detail=True, methods=["post"])
    def reprocess(self, request, pk=None):
        demo = self.get_object()
        if demo.status != Demo.Status.FAILED and not request.user.is_staff:
            raise ValidationError({"detail": "Only failed demos can be reprocessed."})
        if Demo.objects.filter(pk=demo.pk, status=demo.status).update(status=Demo.Status.DOWNLOADED):
            dispatch_demo(demo.id)
        demo.refresh_from_db()
        return Response(DemoSerializer(demo).data)


class MatchViewSet(viewsets.ReadOnlyModelViewSet):
    def get_queryset(self):
        qs = Match.objects.filter(demo__uploads__user=self.request.user).select_related("demo").prefetch_related("highlights")
        if self.action == "retrieve":
            qs = qs.prefetch_related("players", "rounds")
        else:
            qs = qs.defer("kills", "provenance").prefetch_related("players", "clips")
        return qs

    def get_serializer_class(self):
        return MatchDetailSerializer if self.action == "retrieve" else MatchListSerializer


class HighlightViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """List my highlights; PATCH {"feedback": "correct"|"wrong"} feeds precision tracking."""

    serializer_class = HighlightSerializer
    http_method_names = ["get", "patch"]

    def get_queryset(self):
        qs = Highlight.objects.filter(match__demo__uploads__user=self.request.user)
        if self.request.user.steam_id and self.request.query_params.get("mine") == "1":
            qs = qs.filter(steamid=self.request.user.steam_id)
        return qs.order_by("-match__created_at", "round_number")


class MyStatsView(APIView):
    """Career aggregate across matches where the user's linked Steam ID appears."""

    def get(self, request):
        if not request.user.steam_id and not request.user.faceit_id:
            return Response({"available": False, "reason": "Link your Steam or FACEIT account to see personal stats."})
        me = Q(user=request.user) | (Q(steamid=request.user.steam_id) if request.user.steam_id else Q(pk__in=[]))
        qs = PlayerMatchStat.objects.filter(me, match__demo__uploads__user=request.user).distinct()
        agg = qs.aggregate(matches=Count("id"), kills=Sum("kills"), deaths=Sum("deaths"), rounds=Sum("rounds"),
                           damage=Sum("damage"), hs=Sum("headshot_kills"), rating=Avg("rating"), kast=Avg("kast_pct"))
        if not agg["matches"]:
            return Response({"available": False, "reason": "No analyzed matches with your Steam ID yet."})
        return Response({
            "available": True,
            "matches": agg["matches"],
            "kd": round(agg["kills"] / max(agg["deaths"], 1), 2),
            "adr": round(agg["damage"] / agg["rounds"], 1) if agg["rounds"] else None,
            "hs_pct": round(100 * agg["hs"] / agg["kills"], 1) if agg["kills"] else None,
            "avg_rating": round(agg["rating"], 2) if agg["rating"] is not None else None,
            "kast_pct": round(agg["kast"], 1) if agg["kast"] is not None else None,
            "rating_formula": "hltv_1_0",
        })
