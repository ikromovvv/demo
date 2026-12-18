from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from .pro import series

ROW = dict(id="cs2-match-789", event_id="cs2-event-123", event_name="Open",
           team1_name="First", team2_name="Second", team1_score="2", team2_score="0",
           starts_at="2026-11-01T22:00:00Z", stage_name="Final", status="completed")


class ProTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_user("viewer", email="viewer@example.test"))

    def test_archive_ids_score_and_duplicates(self):
        old = dict(ROW, match_id="cs2-match-match-789", event_id="cs2-event-event-123")
        event, = series([ROW, old, {}, dict(ROW, id="790", starts_at="broken")])
        self.assertEqual(event["teams"], ["First", "Second"])
        match, = event["matches"]
        self.assertEqual((match["sa"], match["sb"]), (2, 0))

    def test_malformed_score_remains_unknown(self):
        row = dict(ROW, team1_score="²")
        self.assertIsNone(series([row])[0]["matches"][0]["sa"])

    @patch("tournaments.pro._read", side_effect=[[ROW], OSError()])
    def test_incomplete_results(self, fetch):
        res = self.client.get("/api/v1/pro/events").json()
        self.assertTrue(res["partial"])
        self.assertTrue(res["fetched"])
        self.assertEqual(res["events"][0]["count"], 1)

    @patch("tournaments.pro._read", return_value=[ROW])
    def test_cached_events_and_detail(self, fetch):
        self.assertEqual(self.client.get("/api/v1/pro/events").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/pro/events/123").json()["event"]["name"], "Open")
        self.assertEqual(self.client.get("/api/v1/pro/events/333").status_code, 404)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(self.client.post("/api/v1/pro/events").status_code, 405)

    @patch("tournaments.pro._read", side_effect=OSError())
    def test_unavailable_not_empty(self, fetch):
        self.assertEqual(self.client.get("/api/v1/pro/events").status_code, 503)
