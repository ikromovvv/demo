"""Owner controls for unverified locally parsed summaries."""
from hashlib import sha256

from django.db import connection
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LocalSummary


def lock_summary_owner(owner_id: int) -> None:
    """Serialize summary writes with account erasure inside a transaction."""
    if connection.vendor == "postgresql":
        digest = sha256(f"demolens:local-summary:{owner_id}".encode("ascii")).digest()
        key = int.from_bytes(digest[:8], byteorder="big", signed=True)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])


def export_local_summaries(user):
    rows = LocalSummary.objects.filter(owner=user).order_by("pk").values(
        "id", "schema_version", "sha256", "file_size", "parser_version", "rounds", "highlights", "created_at",
    )
    return [{**row, "created_at": row["created_at"].isoformat()} for row in rows]


@method_decorator(never_cache, name="dispatch")
class LocalSummaryDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        deleted, _ = LocalSummary.objects.filter(owner=request.user, pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT if deleted else status.HTTP_404_NOT_FOUND)
