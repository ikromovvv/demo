from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from .models import Clip
from .serializers import MatchDetailSerializer
from .test_leaderboard import player, saved_match, stat, upload


class MatchDetailPerformanceTests(TestCase):
    def setUp(self):
        self.viewer = player("detail-viewer")
        self.other = player("detail-other")
        self.stranger = player("detail-stranger")
        self.match = saved_match("shared-detail", kills=[{"tick": 32}])
        upload(self.match, self.viewer, self.other)
        stat(self.match, user=self.viewer, steamid="viewer")
        self.url = f"/api/v1/matches/{self.match.pk}"
        self.client = APIClient()
        self.client.force_authenticate(self.viewer)

    def heavy_clip(self, *, owner, status, match=None):
        return Clip(
            match=self.match if match is None else match,
            requested_by=owner,
            status=status,
            kind=Clip.Kind.MONTAGE,
            round_number=0,
            start_tick=32,
            end_tick=128,
            sources=[{"fixture": "x" * 1024}],
            segments=[[32, 128]] * 100,
            options={"fixture": "x" * 4096},
        )

    def detail(self, owner):
        self.client.force_authenticate(owner)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        queries = [query["sql"].upper() for query in captured]
        clip_query, = [sql for sql in queries if '"MATCHES_CLIP"' in sql]
        self.assertIn("COUNT(*)", clip_query)
        for column in ("MATCH_ID", "REQUESTED_BY_ID", "STATUS"):
            self.assertIn(f'"{column}"', clip_query)
        for column in ("OPTIONS", "SOURCES", "SEGMENTS", "FILE"):
            self.assertNotIn(f'"{column}"', clip_query)
        return response.json(), len(queries)

    def test_detail_counts_only_viewers_ready_clips_with_a_fixed_query_count(self):
        empty, empty_queries = self.detail(self.viewer)
        self.assertEqual(empty["clips"], 0)
        other_match = saved_match("other-detail")
        Clip.objects.bulk_create([
            *(self.heavy_clip(owner=self.viewer, status=Clip.Status.READY) for _ in range(3)),
            *(self.heavy_clip(owner=self.other, status=Clip.Status.READY) for _ in range(100)),
            *(self.heavy_clip(owner=self.viewer, status=Clip.Status.RENDERING) for _ in range(100)),
            self.heavy_clip(owner=self.viewer, status=Clip.Status.QUEUED),
            self.heavy_clip(owner=self.viewer, status=Clip.Status.FAILED),
            self.heavy_clip(owner=None, status=Clip.Status.READY),
            self.heavy_clip(owner=self.viewer, status=Clip.Status.READY, match=other_match),
        ])
        detail, queries = self.detail(self.viewer)
        self.assertEqual(queries, empty_queries)
        self.assertEqual(queries, 5)
        self.assertEqual(detail, {**empty, "clips": 3})
        other, _ = self.detail(self.other)
        self.assertEqual(other["clips"], 100)

        def legacy_count(serializer, match):
            user_id = serializer.context["request"].user.pk
            return sum(
                clip.status == Clip.Status.READY and clip.requested_by_id == user_id
                for clip in match.clips.all()
            )

        self.client.force_authenticate(self.viewer)
        with patch.object(MatchDetailSerializer, "get_clips", legacy_count):
            legacy = self.client.get(self.url)
        self.assertEqual(legacy.status_code, 200)
        self.assertEqual(detail, legacy.json())

    def test_unshared_match_detail_does_not_read_clip_counts(self):
        self.client.force_authenticate(self.stranger)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(any('"matches_clip"' in query["sql"] for query in captured))
