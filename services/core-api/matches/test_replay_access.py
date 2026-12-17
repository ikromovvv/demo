from django.test import TestCase, override_settings
from rest_framework.test import APIClient, APIRequestFactory

from accounts.models import User

from .analytics import _visible
from .coach import _match_findings
from .models import DemoUpload, MatchPositions, PlayerMatchStat, Round
from .test_crosscheck import STEAM, make_match


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class ReplayAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("replay-owner", email="owner@example.test", steam_id=STEAM)
        self.newcomer = User.objects.create_user("replay-newcomer", email="newcomer@example.test", steam_id="other")
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(self.owner)
        self.newcomer_client = APIClient()
        self.newcomer_client.force_authenticate(self.newcomer)
        self.match = self.add_match("shared")
        self.url = f"/api/v1/matches/{self.match.pk}"

    def add_match(self, name):
        match = make_match(self.owner, name, (5, 5, 1))
        DemoUpload.objects.create(user=self.newcomer, demo=match.demo, replay_denial="replay_storage_full")
        PlayerMatchStat.objects.create(
            match=match, user=self.newcomer, steamid="other", name="Other", kast_pct=40,
            rounds=22, kills=5, deaths=5, assists=1, headshot_kills=0, damage=0, utility_damage=0,
            opening_kills=0, opening_deaths=0, clutch_attempts=0, clutch_wins=0,
        )
        Round.objects.create(
            match=match, number=1, winner="T", start_tick=100, end_tick=164, t_players=[STEAM], ct_players=["other"],
        )
        MatchPositions.objects.create(
            match=match, size_bytes=400,
            data={
                "step": 32, "bounds": [0, 0, 20, 20],
                "rounds": {"1": {"t": [100, 132], "p": {STEAM: [[0, 0, 0, 100], [20, 20, 0, 100]]}}},
                "events": {"1": [{"tick": 110, "kind": "smoke", "x": 5, "y": 6, "steamid": STEAM}]},
                "utility": {key: {"flashes": 8, "enemies_blinded": 1} for key in (STEAM, "other")},
                "economy": [{"round": 1}],
            },
        )
        return match

    def test_denial_is_owner_specific_and_precedes_position_and_cache_reads(self):
        for path in ("/positions?round=1", "/utility", "/heatmap"):
            with self.subTest(path=path):
                url = self.url + path
                if path.startswith("/positions"):
                    with self.assertNumQueries(4):
                        granted = self.owner_client.get(url)
                else:
                    granted = self.owner_client.get(url)
                self.assertEqual(granted.status_code, 200, granted.content)
                with self.assertNumQueries(1):
                    denied = self.newcomer_client.get(url)
                self.assertEqual(denied.status_code, 403)
                self.assertEqual(set(denied.json()), {"code", "detail"})
                self.assertEqual(denied.json()["code"], "replay_storage_full")
        meters_url = "/api/v1/auth/entitlements"
        self.assertEqual(self.owner_client.get(meters_url).json()["storage_by_type"]["replay"]["known_bytes"], 400)
        self.assertEqual(self.newcomer_client.get(meters_url).json()["storage_by_type"]["replay"]["count"], 0)
        self.assertEqual(self.newcomer_client.get(self.url + "/economy").status_code, 200)
        self.assertEqual(self.newcomer_client.get(self.url).status_code, 200)

    def test_pending_link_hides_available_positions_until_settled(self):
        link = DemoUpload.objects.get(demo=self.match.demo, user=self.newcomer)
        link.replay_denial = ""
        link.replay_pending = True
        link.save(update_fields=["replay_denial", "replay_pending"])
        for path in ("/positions?round=1", "/utility", "/heatmap"):
            self.assertEqual(self.newcomer_client.get(self.url + path).status_code, 404)
        self.assertFalse(self.newcomer_client.get(self.url + "/coach").json()["has_utility"])
        link.replay_denial = "replay_storage_unknown"
        link.replay_pending = False
        link.save(update_fields=["replay_denial", "replay_pending"])
        self.assertEqual(self.newcomer_client.get(self.url + "/positions?round=1").json()["code"], "replay_storage_unknown")
        link.replay_denial = ""
        link.save(update_fields=["replay_denial"])
        self.assertEqual(self.newcomer_client.get(self.url + "/positions?round=1").status_code, 200)

    def test_coach_and_ai_grounding_keep_unrelated_findings_without_using_denied_utility(self):
        self.add_match("shared-2")
        self.add_match("shared-3")
        response = self.newcomer_client.get(self.url + "/coach").json()
        self.assertFalse(response["has_utility"])
        self.assertIn("low_kast", {item["id"] for item in response["findings"]})
        self.assertTrue(self.owner_client.get(self.url + "/coach").json()["has_utility"])

        career = self.newcomer_client.get("/api/v1/coach").json()
        self.assertEqual(career["analysed"], 3)
        self.assertEqual([item["id"] for item in career["issues"]], ["low_kast"])
        self.assertIn("flash_waste", {item["id"] for item in self.owner_client.get("/api/v1/coach").json()["issues"]})

        # Both explanation and chat use this helper with the authenticated match.
        request = APIRequestFactory().get(self.url)
        request.user = self.newcomer
        visible_match = _visible(request, self.match.pk)
        stat = PlayerMatchStat.objects.get(match=visible_match, user=self.newcomer)
        self.assertEqual([item["id"] for item in _match_findings(visible_match, stat)], ["low_kast"])
