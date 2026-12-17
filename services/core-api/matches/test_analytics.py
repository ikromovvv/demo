import tempfile
from pathlib import Path
from unittest import skipUnless

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import User

from .models import Match
from .test_crosscheck import STEAM, make_match


class AnalyticsTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("a", email="a@example.com", password="x" * 12, steam_id=STEAM)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def test_empty_account_has_nothing_available(self):
        self.assertFalse(self.c.get("/api/v1/analytics").json()["available"])

    def test_career_maps_and_results(self):
        make_match(self.u, "1-a.dem", (20, 10, 2), score=(13, 5), map_name="de_mirage")
        make_match(self.u, "1-b.dem", (10, 20, 2), score=(5, 13), map_name="de_mirage")
        make_match(self.u, "1-c.dem", (15, 15, 2), score=(13, 11), map_name="de_dust2")
        a = self.c.get("/api/v1/analytics").json()
        self.assertEqual(a["career"]["matches"], 3)
        self.assertEqual(a["career"]["kd"], 1.0)  # 45 kills / 45 deaths
        by_map = {m["map"]: m for m in a["maps"]}
        self.assertEqual(by_map["de_mirage"]["win_rate"], 50.0)
        self.assertEqual(by_map["de_dust2"]["win_rate"], 100.0)
        self.assertEqual([s["result"] for s in a["series"]], ["win", "loss", "win"])
        self.assertIsNone(a["form"]["previous5"])  # fewer than 6 matches: no earlier window to compare with

    def test_leaderboard_counts_only_eligible_matches_and_hides_private_users(self):
        for i in range(3):
            m = make_match(self.u, f"1-l{i}.dem", (15, 10, 2))
            Match.objects.filter(pk=m.pk).update(verification="verified")
        Match.objects.filter(demo__original_name="1-l2.dem").update(verification="unverified")
        r = self.c.get("/api/v1/leaderboard").json()
        self.assertEqual(r["me"]["matches"], 2)  # the unverified one is not ranked
        self.assertEqual(r["me"]["excluded"]["unverified"], 1)
        self.assertEqual(r["me"]["needs"], 1)
        self.assertEqual(r["results"], [])  # below the minimum, so not listed yet
        other = APIClient()
        other.force_authenticate(User.objects.create_user("b", email="b@example.com", password="x" * 12))
        self.assertEqual(other.get("/api/v1/leaderboard").json()["results"], [])  # a's stats are private

    def test_public_user_is_listed_once_enough_matches_count(self):
        for i in range(3):
            m = make_match(self.u, f"1-p{i}.dem", (15, 10, 2))
            Match.objects.filter(pk=m.pk).update(verification="verified")
        User.objects.filter(pk=self.u.pk).update(stats_visibility="public")
        other = APIClient()
        other.force_authenticate(User.objects.create_user("b", email="b@example.com", password="x" * 12))
        rows = other.get("/api/v1/leaderboard").json()["results"]
        self.assertEqual([(r["user"], r["rank"], r["me"]) for r in rows], [("a", 1, False)])


class HighlightLibraryTests(TestCase):
    def test_lists_only_my_highlights_with_filter(self):
        from .models import Highlight

        u = User.objects.create_user("h", email="h@example.com", password="x" * 12, steam_id=STEAM)
        m = make_match(u, "1-h.dem", (10, 10, 1))
        for typ, steam in (("ace", STEAM), ("3k", STEAM), ("ace", "76561190000000009")):
            Highlight.objects.create(match=m, type=typ, round_number=3, steamid=steam, label=typ.upper(), start_tick=1,
                                     end_tick=2, evidence_ticks=[1, 2], detector="t")
        c = APIClient()
        c.force_authenticate(u)
        r = c.get("/api/v1/highlight-library").json()
        self.assertEqual(r["counts"], {"ace": 1, "3k": 1})  # the other player's ace is not mine
        self.assertEqual([h["type"] for h in c.get("/api/v1/highlight-library?type=ace").json()["results"]], ["ace"])
        self.assertIsNone(r["results"][0]["clip_url"])


class PublicProfileTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("Prof", email="p@example.com", password="x" * 12, steam_id=STEAM)
        make_match(self.u, "1-pp.dem", (15, 10, 2))
        self.c = APIClient()  # anonymous visitor

    def set(self, **kw):
        User.objects.filter(pk=self.u.pk).update(**kw)

    def test_private_by_default_and_indistinguishable_from_missing(self):
        self.assertEqual(self.c.get("/api/v1/players/Prof").status_code, 404)
        self.assertEqual(self.c.get("/api/v1/players/nobody").status_code, 404)

    def test_each_section_needs_its_own_consent(self):
        self.set(profile_visibility="public")
        r = self.c.get("/api/v1/players/prof").json()  # case-insensitive
        self.assertEqual(r["sections"], {"stats": False, "matches": False, "highlights": False})
        self.assertNotIn("stats", r)
        self.assertNotIn("matches", r)
        self.assertIsNone(r["steam_id"])  # Steam ID only with consent
        self.set(stats_visibility="public", match_visibility="public", show_steam_id=True)
        r = self.c.get("/api/v1/players/Prof").json()
        self.assertEqual(r["stats"]["matches"], 1)
        self.assertEqual(r["matches"][0]["result"], "win")  # 13-9 from the player's side
        self.assertNotIn("match_id", r["matches"][0])  # no way into the private match page
        self.assertEqual(r["steam_id"], STEAM)

    def test_friends_is_not_public(self):
        self.set(profile_visibility="friends")
        self.assertEqual(self.c.get("/api/v1/players/Prof").status_code, 404)


class PositionsTests(TestCase):
    def setUp(self):
        from .models import MatchPositions, Round

        self.u = User.objects.create_user("pos", email="pos@example.com", password="x" * 12, steam_id=STEAM)
        self.m = make_match(self.u, "1-pos.dem", (5, 5, 1))
        Round.objects.create(match=self.m, number=1, winner="T", start_tick=100, end_tick=164, t_players=[STEAM], ct_players=["x"])
        MatchPositions.objects.create(match=self.m, data={"step": 32, "rounds": {"1": {"t": [100, 132, 164], "p": {
            STEAM: [[0, 0, 0, 100], [10, 20, 0, 100], [20, 40, 0, 0]], "x": [[100, 100, 0, 100], None, [100, 100, 0, 100]]}}}, "events": {"1": [{"tick": 120, "end": 300, "kind": "smoke", "x": 5, "y": 5, "steamid": STEAM}, {"tick": 130, "end": None, "kind": "plant", "x": 1, "y": 1, "steamid": STEAM}]},
            "utility": {STEAM: {"smokes": 1, "flashes": 3, "hes": 0, "fires": 0, "enemies_blinded": 2, "enemy_blind_s": 4.5, "team_blinded": 0, "team_blind_s": 0}}})
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def test_round_positions_with_bounds_and_names(self):
        r = self.c.get(f"/api/v1/matches/{self.m.id}/positions?round=1").json()
        self.assertEqual(r["bounds"], [0, 0, 100, 100])
        self.assertEqual(r["t_players"], [STEAM])
        self.assertEqual(r["events"][0]["kind"], "smoke")
        self.assertEqual(len(r["p"][STEAM]), 3)
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/positions?round=9").status_code, 404)
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/positions").status_code, 400)

    def add_second_round(self):
        from .models import Round

        Round.objects.create(
            match=self.m, number=12, winner="CT", start_tick=500, end_tick=564,
            t_players=["x"], ct_players=[STEAM],
        )
        pos = self.m.positions
        pos.data["rounds"]["12"] = {"t": [500, 532, 564], "p": {STEAM: [None, [-5, 145, 90, 0, 40], None]}}
        pos.data["events"]["12"] = [{"tick": 520, "end": None, "kind": "plant", "x": -5, "y": 145, "steamid": None}]
        pos.save(update_fields=["data"])
        return pos

    def test_cached_bounds_preserve_round_response_and_use_all_rounds(self):
        pos = self.add_second_round()
        url = f"/api/v1/matches/{self.m.id}/positions?round=12"
        legacy = self.c.get(url)
        self.assertEqual(legacy.status_code, 200)
        self.assertEqual(legacy.json()["bounds"], [-5, 0, 100, 145])
        self.assertEqual(legacy.json()["t"], [500, 532, 564])
        self.assertEqual(legacy.json()["p"], pos.data["rounds"]["12"]["p"])
        self.assertEqual(legacy.json()["events"], pos.data["events"]["12"])
        self.assertEqual(legacy.json()["winner"], "CT")

        pos.data["bounds"] = [-5, 0, 100, 145]
        pos.save(update_fields=["data"])
        projected = self.c.get(url)
        self.assertEqual(projected.status_code, 200)
        self.assertEqual(projected.json(), legacy.json())
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/positions?round=1").json()["bounds"],
                         [-5, 0, 100, 145])

    def test_empty_bounds_preserve_response_and_default_events(self):
        pos = self.m.positions
        pos.data = {"step": 32, "rounds": {"1": {"t": [100], "p": {STEAM: [None]}}}}
        pos.save(update_fields=["data"])
        url = f"/api/v1/matches/{self.m.id}/positions?round=1"
        legacy = self.c.get(url)
        self.assertEqual(legacy.status_code, 200)
        self.assertIsNone(legacy.json()["bounds"])
        self.assertEqual(legacy.json()["events"], [])

        pos.data["bounds"] = None
        pos.save(update_fields=["data"])
        projected = self.c.get(url)
        self.assertEqual(projected.status_code, 200)
        self.assertEqual(projected.json(), legacy.json())

    @skipUnless(connection.vendor == "postgresql", "PostgreSQL JSON projection")
    def test_postgresql_projects_a_cached_round_with_one_positions_query(self):
        pos = self.add_second_round()
        pos.data["bounds"] = [-5, 0, 100, 145]
        pos.save(update_fields=["data"])

        with CaptureQueriesContext(connection) as queries:
            response = self.c.get(f"/api/v1/matches/{self.m.id}/positions?round=12")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["p"], pos.data["rounds"]["12"]["p"])
        selects = [item["sql"] for item in queries if "matches_matchpositions" in item["sql"]]
        self.assertEqual(len(selects), 1)
        for key in ("rounds", "12", "events", "bounds"):
            self.assertIn(key, selects[0])

    def test_reparse_saves_global_bounds_and_removes_obsolete_positions(self):
        from .models import MatchPositions
        from .tasks import save_result
        from .tests import fake_result

        with tempfile.TemporaryDirectory() as directory:
            demo_path = Path(directory) / "fixture.dem"
            demo_path.write_bytes(b"synthetic replay fixture")
            result = fake_result(demo_path)
        result["positions"] = {
            "step": 32,
            "rounds": {
                "1": {"t": [100, 132], "p": {"a1": [[25, 5, 0, 100], None]}},
                "12": {"t": [500], "p": {"b1": [[-10, 40, 0, 0, 60]]}},
            },
            "events": {},
        }
        match = save_result(self.m.demo, result)
        self.assertEqual(match.pk, self.m.pk)
        self.assertEqual(MatchPositions.objects.get(match=match).data["bounds"], [-10, 5, 25, 40])
        self.assertEqual(self.c.get(f"/api/v1/matches/{match.pk}/positions?round=1").json()["bounds"],
                         [-10, 5, 25, 40])

        result.pop("positions")
        self.assertEqual(save_result(self.m.demo, result).pk, match.pk)
        self.assertFalse(MatchPositions.objects.filter(match=match).exists())
        self.assertEqual(self.c.get(f"/api/v1/matches/{match.pk}/positions?round=1").status_code, 404)

    def test_other_users_cannot_read_them(self):
        other = APIClient()
        other.force_authenticate(User.objects.create_user("o2", email="o2@example.com", password="x" * 12))
        self.assertEqual(other.get(f"/api/v1/matches/{self.m.id}/positions?round=1").status_code, 404)
        pos = self.m.positions
        pos.data["bounds"] = [0, 0, 100, 100]
        pos.save(update_fields=["data"])
        with CaptureQueriesContext(connection) as queries:
            response = other.get(f"/api/v1/matches/{self.m.id}/positions?round=1")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(any("matches_matchpositions" in item["sql"] for item in queries))
        self.assertEqual(other.get(f"/api/v1/matches/{self.m.id}/heatmap").status_code, 404)

    def test_heatmap_skips_dead_samples_and_filters_by_player_and_side(self):
        r = self.c.get(f"/api/v1/matches/{self.m.id}/heatmap?steamid={STEAM}").json()
        self.assertEqual(r["samples"], 2)  # the third sample has hp 0
        self.assertEqual(sum(sum(row) for row in r["grid"]), 2)
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/heatmap?side=CT").json()["samples"], 2)  # only "x" is CT, one gap
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/heatmap?side=T").json()["samples"], 2)

    def test_missing_flash_effects_are_not_zero(self):
        pos = self.m.positions
        pos.data["utility"][STEAM] = {"flashes": 6}
        pos.save()
        data = self.c.get(f"/api/v1/matches/{self.m.id}/utility").json()
        me = next(p for p in data["players"] if p["steamid"] == STEAM)
        self.assertEqual(me["flashes"], 6)
        for key in ("enemies_blinded", "team_blinded", "team_blind_s", "enemy_blind_s"):
            self.assertIsNone(me[key])

    def test_utility_summary_and_throws(self):
        r = self.c.get(f"/api/v1/matches/{self.m.id}/utility").json()
        me = next(p for p in r["players"] if p["steamid"] == STEAM)
        self.assertEqual((me["flashes"], me["enemies_blinded"], me["enemy_blind_s"]), (3, 2, 4.5))
        self.assertEqual(me["rounds"], 1)
        self.assertEqual([t["kind"] for t in r["throws"]], ["smoke"])  # the bomb plant is not a throw
        other = APIClient()
        other.force_authenticate(User.objects.create_user("o3", email="o3@example.com", password="x" * 12))
        self.assertEqual(other.get(f"/api/v1/matches/{self.m.id}/utility").status_code, 404)
