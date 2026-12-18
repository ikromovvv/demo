import json
from types import SimpleNamespace

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.renderers import JSONRenderer
from rest_framework.test import APIClient

from .models import Clip, Highlight, Match
from .serializers import MatchListSerializer
from .test_leaderboard import player, saved_match, stat, upload


class MatchListPerformanceTests(TestCase):
    def setUp(self):
        self.viewer = player("list-viewer", steam_id="76561199000000001")
        self.other = player("list-other")
        self.client = APIClient()

    def fixture_match(self, index, *, shared=True):
        match = saved_match(f"list-fixture-{index:02d}-demo", kills=["event"] * 100,
                            provenance={"detail": "x" * 1024})
        upload(match, self.other)
        if shared:
            upload(match, self.viewer)
        stat(match, steamid=self.viewer.steam_id, kills=12, multi_kills={"detail": "x" * 1024})
        stat(match, user=self.viewer, steamid="signed-in", kills=11)
        stat(match, user=self.other, steamid="other", kills=30)
        # Rows can be inserted in a different order from their playback order.
        kinds = [(4, "3k"), (2, "ace"), (2, "4k"), (1, "clutch"), (3, "ace"), (1, "wallbang")]
        Highlight.objects.bulk_create([
            Highlight(match=match, type=kind, round_number=round_no, start_tick=i, end_tick=i + 1,
                      evidence_ticks=list(range(1000)))
            for i, (round_no, kind) in enumerate(kinds)
        ])
        owners = [(self.viewer, Clip.Status.READY), (self.viewer, Clip.Status.READY),
                  (self.viewer, Clip.Status.QUEUED), (self.other, Clip.Status.READY)]
        Clip.objects.bulk_create([
            Clip(match=match, requested_by=user, status=status, kind=Clip.Kind.MONTAGE, round_number=0,
                 start_tick=0, end_tick=5, sources=[{"fixture": "x" * 1024}], segments=[[0, 5]] * 100)
            for user, status in owners
        ])
        return match

    def list_matches(self, user):
        self.client.force_authenticate(user)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/v1/matches")
        self.assertEqual(response.status_code, 200)
        return response.json(), [query["sql"] for query in queries]

    def legacy_payload(self, user):
        queryset = (
            Match.objects.filter(demo__uploads__user=user).select_related("demo")
            .defer("kills", "provenance").prefetch_related("highlights", "players", "clips")[:20]
        )
        data = MatchListSerializer(queryset, many=True, context={"request": SimpleNamespace(user=user)}).data
        return json.loads(JSONRenderer().render(data))

    def test_list_matches_legacy_payload_with_fixed_queries_and_narrow_fields(self):
        self.fixture_match(0)
        single, single_queries = self.list_matches(self.viewer)
        self.assertEqual(single["results"], self.legacy_payload(self.viewer))
        for index in range(1, 20):
            self.fixture_match(index)
        private = self.fixture_match(20, shared=False)
        for user, expected_clips in [(self.viewer, 2), (self.other, 1)]:
            with self.subTest(user=user.username):
                page, queries = self.list_matches(user)
                self.assertEqual(len(page["results"]), 20)
                self.assertEqual(page["results"], self.legacy_payload(user))
                self.assertEqual(len(queries), len(single_queries))
                self.assertEqual(len(queries), 5)
                for heavy in ("sources", "segments", "evidence_ticks", "multi_kills"):
                    self.assertTrue(all(f'"{heavy}"' not in query for query in queries), heavy)
                for row in page["results"]:
                    self.assertEqual(row["clips"], expected_clips)
                    self.assertEqual(list(row["top_highlights"]), ["clutch", "ace", "4k", "3k"])
                    self.assertEqual(row["top_highlights"]["ace"], 2)
                    self.assertEqual(row["mine"]["steamid"], self.viewer.steam_id if user == self.viewer else "other")
                self.assertEqual(private.pk in {r["id"] for r in page["results"]}, user == self.other)

    def test_detail_retains_full_players_and_highlights(self):
        match = self.fixture_match(0)
        self.client.force_authenticate(self.viewer)
        response = self.client.get(f"/api/v1/matches/{match.pk}")
        self.assertEqual(response.status_code, 200)
        detail = response.json()
        self.assertEqual(len(detail["players"]), 3)
        self.assertEqual(len(detail["highlights"]), 6)
        self.assertEqual(detail["highlights"][0]["evidence_ticks"], list(range(1000)))
        self.assertEqual(detail["clips"], 2)

    def test_list_empty_relations_returns_empty_summary(self):
        match = saved_match("empty-match")
        upload(match, self.viewer)
        page, _ = self.list_matches(self.viewer)
        row, = page["results"]
        self.assertEqual((row["mine"], row["clips"], row["top_highlights"]), (None, 0, {}))
