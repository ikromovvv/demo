from io import BytesIO
import json
from unittest.mock import patch
from uuid import uuid4

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from .models import Demo, DemoUpload, Match, MatchPositions


@override_settings(FACEIT_API_KEY="test-only", FACEIT_DOWNLOADS_TOKEN="test-download", FACEIT_AUTO_IMPORT_ENABLED=True)
class ComparisonTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user("fixture", email="fixture@example.test", faceit_id=str(uuid4()))
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.url = "/api/v1/faceit/compare"

    def player(self, name, fid):
        return BytesIO(json.dumps({"nickname": name, "player_id": fid, "email": "private",
                         "games": {"cs2": {"faceit_elo": 115, "skill_level": 1}}}).encode())

    @patch("matches.faceit_compare._open_faceit")
    @patch("matches.faceit_compare.history")
    def test_comparison(self, history, provider):
        provider.side_effect = [self.player("me", self.user.faceit_id), self.player("other", str(uuid4()))]
        history.side_effect = [[dict(kills=4, deaths=2, won=True), dict(kills=2, deaths=0, won=False)], []]
        result = self.api.get(self.url, {"nickname": "other"})
        self.assertEqual(result.status_code, 200)
        self.assertNotIn(b"private", result.content)
        self.assertNotIn(self.user.faceit_id.encode(), result.content)
        left, right = result.json()["left"], result.json()["right"]
        self.assertEqual((left["kills"], left["kd"], left["win_rate"]), (3, 3, 50))
        self.assertIsNone(right["kd"])
        self.assertIsNone(left["adr"])
        self.assertEqual(right["name"], "other")
        self.assertEqual(result["Cache-Control"], "private, no-store")

    @patch("matches.faceit_compare._open_faceit")
    def test_input_and_self(self, provider):
        self.assertEqual(self.api.get(self.url, {"nickname": "bad/name"}).status_code, 400)
        provider.assert_not_called()
        provider.side_effect = [self.player("me", self.user.faceit_id) for _ in range(2)]
        self.assertEqual(self.api.get(self.url, {"nickname": "me"}).status_code, 400)

    @patch("matches.faceit_history._stats", return_value=[])
    @patch("matches.faceit_history._open_faceit")
    def test_settings_rank(self, provider, stats):
        from .faceit_history import _auto_import_pause_key
        cache.set(_auto_import_pause_key("test-download"), "2026-12-20T00:00:00Z")
        provider.return_value = self.player("me", self.user.faceit_id)
        result = self.api.get("/api/v1/faceit/status").json()
        self.assertEqual((result["level"], result["elo"], result["matches"]), (1, 115, 0))
        self.assertFalse(result["automatic"])
        self.assertNotIn("email", result)
        self.assertTrue(result["retry_at"])

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch("matches.faceit_history._stats", return_value=[])
    @patch("matches.faceit_history._open_faceit")
    def test_background_status_reports_an_enrolled_native_scheduler(self, provider, stats):
        provider.return_value = self.player("me", self.user.faceit_id)
        url = "/api/v1/faceit/status"
        with self.settings(FACEIT_BACKGROUND_USER_IDS=(self.user.pk,)):
            self.assertFalse(self.api.get(url).json()["background"])
            with self.settings(FACEIT_NATIVE_BACKGROUND_SCHEDULER=True):
                self.assertTrue(self.api.get(url).json()["background"])
        with self.settings(FACEIT_NATIVE_BACKGROUND_SCHEDULER=True, FACEIT_BACKGROUND_USER_IDS=()):
            self.assertFalse(self.api.get(url).json()["background"])

    @patch("matches.faceit_compare._open_faceit")
    @patch("matches.faceit_compare.history", return_value=[])
    def test_lookup_limit_has_independent_window(self, history, provider):
        provider.return_value = self.player("me", self.user.faceit_id)
        for _ in range(12):
            self.assertEqual(self.api.get("/api/v1/auth/me").status_code, 200)
        for _ in range(12):
            self.assertEqual(self.api.get(self.url).status_code, 200)
        self.assertEqual(self.api.get(self.url).status_code, 429)
        self.assertEqual(self.api.get("/api/v1/auth/me").status_code, 200)

    def test_kill_map_access_and_missing_samples(self):
        demo = Demo.objects.create(sha256="0" * 64, original_name="map.dem", size_bytes=1)
        DemoUpload.objects.create(user=self.user, demo=demo)
        event = dict(round=1, attacker="a", victim="b")
        match = Match.objects.create(demo=demo, map_name="de_test", rounds_played=1, rating_formula="fixture",
                                     kills=[dict(event, tick=t) for t in (0, 33, 100)])
        MatchPositions.objects.create(match=match, data={"step": 32, "rounds": {
            "1": {"t": [1, 33], "p": {"a": [None, [1, 2, 0, 100]], "b": [[3, 4, 0, 50], [0, 0, 0, 0]]}}}})
        path = f"/api/v1/matches/{match.pk}/killmap"
        self.assertEqual(self.api.get(path).json()["points"], [
            {"event": 1, "role": "attacker", "x": 1, "y": 2}, {"event": 1, "role": "victim", "x": 3, "y": 4}])
        self.api.force_authenticate(User.objects.create_user("guest", email="guest@example.test"))
        self.assertEqual(self.api.get(path).status_code, 404)
