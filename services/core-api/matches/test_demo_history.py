from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Demo, DemoUpload, Match


class DemoHistoryTests(TestCase):
    url = "/api/v1/demos"
    public_fields = {
        "id", "original_name", "size_bytes", "sha256", "source", "status", "error",
        "parser_version", "created_at", "processed_at", "match_id",
    }
    public_error = "Demo analysis failed. Please retry or contact support."

    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner", email="owner@example.test")
        self.other = users.create_user(username="other", email="other@example.test")
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

    def demo(self, number, owner=None, *, analyzed=True):
        demo = Demo.objects.create(
            original_name=f"{number}.dem", size_bytes=100, sha256=f"{number:064x}",
            source=Demo.Source.FACEIT, status=Demo.Status.ANALYZED if analyzed else Demo.Status.FAILED,
            processed_at=timezone.now() if analyzed else None,
            parser_version="fixture" if analyzed else "", error="" if analyzed else "internal parser path",
        )
        DemoUpload.objects.create(demo=demo, user=owner or self.owner)
        if analyzed:
            demo.match = Match.objects.create(
                demo=demo, rounds_played=1, map_name="de_mirage", rating_formula="fixture",
                kills=[{"tick": tick} for tick in range(512)], teams=[{"score": 1}],
                provenance={"data": "x" * 4096},
            )
        return demo

    def assert_projection(self, queries):
        sql = " ".join(query["sql"] for query in queries)
        for field in ("kills", "teams", "provenance", "risk_flags", "side_round_wins", "file", "error"):
            self.assertNotIn(f'"{field}"', sql)
        self.assertIn('"matches_match"."id"', sql)

    def test_list_is_two_queries_for_both_one_and_twenty_rows(self):
        DemoUpload.objects.create(user=self.other, demo=self.demo(1))
        self.demo(21, self.other)
        with CaptureQueriesContext(connection) as small_queries:
            small = self.client.get(self.url)
        self.assertEqual(small.status_code, 200)
        self.assertEqual(len(small_queries), 2)
        self.assert_projection(small_queries)
        self.assertEqual(small.json()["count"], 1)
        oldest = small.json()["results"][0]
        self.assertEqual(set(oldest), self.public_fields)
        for index in range(2, 20):
            self.demo(index)
        failed = self.demo(20, analyzed=False)
        with CaptureQueriesContext(connection) as many_queries:
            many = self.client.get(self.url)
        self.assertEqual(many.status_code, 200)
        self.assertEqual(len(many_queries), 2)
        self.assert_projection(many_queries)
        page = many.json()["results"]
        self.assertEqual(many.json()["count"], 20)
        self.assertEqual(page[-1], oldest)
        self.assertEqual((page[0]["id"], page[0]["match_id"], page[0]["error"]), (failed.pk, None, self.public_error))

    def test_detail_and_progress_respect_upload_scope(self):
        own = self.demo(1)
        pending = self.demo(2, analyzed=False)
        hidden = self.demo(3, self.other)
        with CaptureQueriesContext(connection) as queries:
            detail = self.client.get(f"{self.url}/{own.pk}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(queries), 1)
        self.assert_projection(queries)
        listing = self.client.get(self.url).json()["results"]
        self.assertEqual(detail.json(), listing[1])
        self.assertEqual(detail.json()["match_id"], own.match.pk)
        self.assertEqual(self.client.get(f"{self.url}/{hidden.pk}").status_code, 404)

        with CaptureQueriesContext(connection) as queries:
            progress = self.client.get(f"{self.url}/progress", {"ids": f"{own.pk},{hidden.pk},{pending.pk}"})
        self.assertEqual(progress.status_code, 200)
        self.assertEqual(len(queries), 1)
        self.assert_projection(queries)
        self.assertEqual(progress["Cache-Control"], "private, no-store")
        self.assertEqual(progress.json()["results"], [
            {"id": pending.pk, "status": "failed", "error": self.public_error, "match_id": None},
            {"id": own.pk, "status": "analyzed", "error": "", "match_id": own.match.pk},
        ])

    def test_reprocess_returns_the_match_created_during_dispatch(self):
        demo = self.demo(1, analyzed=False)

        def dispatch(demo_id):
            self.assertEqual(demo_id, demo.pk)
            Demo.objects.filter(pk=demo_id).update(status=Demo.Status.ANALYZED, parser_version="new")
            return Match.objects.create(demo_id=demo_id, rounds_played=1, map_name="de_mirage", rating_formula="fixture")

        with patch("matches.views.dispatch_demo", side_effect=dispatch) as enqueue:
            response = self.client.post(f"{self.url}/{demo.pk}/reprocess")
        self.assertEqual(response.status_code, 200)
        enqueue.assert_called_once_with(demo.pk)
        row = response.json()
        self.assertEqual(set(row), self.public_fields)
        self.assertEqual((row["status"], row["parser_version"], row["match_id"]),
                         (Demo.Status.ANALYZED, "new", Match.objects.get(demo=demo).pk))
