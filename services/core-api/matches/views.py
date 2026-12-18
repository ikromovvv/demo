import hashlib

from django.conf import settings
from django.db.models import Avg, Count, F, Prefetch, Q, Sum, Window
from django.db.models.functions import RowNumber
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from adminpanel import flags
from .ingest import StorageQuota, ingest_demo
from .models import Clip, Demo, DemoUpload, Highlight, Match, PlayerMatchStat
from .serializers import (HEADLINE_HIGHLIGHT_TYPES, DemoSerializer, HighlightSerializer, MatchDetailSerializer,
                          MatchListSerializer, public_demo_error)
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

        try:
            result = ingest_demo(f, _hash_upload(f), f.size, f.name, [request.user.pk],
                                 required_user_id=request.user.pk)
        except StorageQuota as exc:
            return Response({"code": "storage_quota", "detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response(DemoSerializer(result.demo).data,
                        status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK)


class DemoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DemoSerializer

    def get_queryset(self):
        return (
            Demo.objects.filter(uploads__user=self.request.user)
            .select_related("match")
            .only(
                "id", "original_name", "size_bytes", "sha256", "source", "status", "parser_version",
                "created_at", "processed_at", "match__id",
            )
            .order_by("-created_at")
        )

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
        user = self.request.user
        qs = Match.objects.filter(demo__uploads__user=user).select_related("demo")
        if self.action == "retrieve":
            return qs.prefetch_related("highlights", "players", "rounds")
        identity = Q(user_id=user.pk)
        if user.steam_id:
            identity |= Q(steamid=user.steam_id)
        players = PlayerMatchStat.objects.filter(identity).only(
            "id", "match_id", "user_id", "steamid", "kills", "deaths", "assists", "rating"
        )
        return qs.only(
            "id", "map_name", "rounds_played", "side_round_wins", "teams", "duration_seconds",
            "verification", "played_at", "created_at", "demo_id", "demo__original_name",
            "demo__size_bytes", "demo__sha256", "demo__source", "demo__status",
            "demo__parser_version", "demo__created_at", "demo__processed_at",
        ).prefetch_related(
            Prefetch("players", queryset=players, to_attr="list_players")
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        matches = list(queryset if page is None else page)
        if matches:
            by_id = {match.pk: match for match in matches}
            for match in matches:
                match.list_clip_count = 0
                match.list_highlight_counts = {}
            clip_counts = (
                Clip.objects.filter(match_id__in=by_id, requested_by=request.user, status=Clip.Status.READY)
                .order_by().values("match_id").annotate(total=Count("pk")).values_list("match_id", "total")
            )
            for match_id, total in clip_counts:
                by_id[match_id].list_clip_count = total

            # Retain each type's first appearance in the old round and tick order.
            highlight_partition = [F("match_id"), F("type")]
            highlight_order = ["round_number", "start_tick", "pk"]
            highlight_counts = (
                Highlight.objects.filter(match_id__in=by_id, type__in=HEADLINE_HIGHLIGHT_TYPES)
                .annotate(
                    total=Window(Count("pk"), partition_by=highlight_partition),
                    occurrence=Window(RowNumber(), partition_by=highlight_partition, order_by=highlight_order),
                )
                .filter(occurrence=1).order_by(*highlight_order)
                .values_list("match_id", "type", "total")
            )
            for match_id, kind, total in highlight_counts:
                by_id[match_id].list_highlight_counts[kind] = total

        data = self.get_serializer(matches, many=True).data
        return self.get_paginated_response(data) if page is not None else Response(data)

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
