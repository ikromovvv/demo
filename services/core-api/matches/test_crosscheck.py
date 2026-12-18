from datetime import datetime, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User

from .faceit_history import _history_key, crosscheck, pair_rows
from .models import Demo, DemoUpload, Match, PlayerMatchStat

STEAM = "76561199000000001"


def make_match(user, name, kda, score=(13, 9), map_name="de_mirage"):
    demo = Demo.objects.create(sha256=name.ljust(64, "0"), original_name=name, size_bytes=1)
    DemoUpload.objects.create(user=user, demo=demo)
    m = Match.objects.create(
        demo=demo, map_name=map_name, rounds_played=sum(score), rating_formula="hltv_1_0",
        teams=[{"name": "a", "start_side": "T", "players": [STEAM], "score": score[0]},
               {"name": "b", "start_side": "CT", "players": ["x"], "score": score[1]}])
    k, d, a = kda
    PlayerMatchStat.objects.create(match=m, steamid=STEAM, name="me", user=user, rounds=sum(score), kills=k, deaths=d,
                                   assists=a, headshot_kills=0, damage=0, utility_damage=0, opening_kills=0,
                                   opening_deaths=0, clutch_attempts=0, clutch_wins=0, rating=1.0)
    return m


def row(mid, kda, score=(13, 9), map_name="de_mirage"):
    return {"faceit_match_id": mid, "map": map_name, "score": list(score), "won": score[0] > score[1],
            "kills": kda[0], "deaths": kda[1], "assists": kda[2], "adr": 80.0, "finished_at": 1}


class CrosscheckTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("p", password="x" * 12, steam_id=STEAM, faceit_id="f1")

    def test_levels_follow_the_difference_from_faceit(self):
        a = make_match(self.u, "1-aaaa.dem", (10, 10, 3))
        b = make_match(self.u, "1-bbbb.dem", (10, 10, 3))
        c = make_match(self.u, "1-cccc.dem", (10, 10, 3))
        rows = [row("1-aaaa", (10, 10, 3)), row("1-bbbb", (11, 10, 3)), row("1-cccc", (20, 5, 0))]
        pair_rows(self.u, rows)
        diffs = crosscheck(self.u, rows)
        self.assertEqual(diffs, {a.id: 0, b.id: 1, c.id: 18})
        for m, level in ((a, "verified"), (b, "partially_verified"), (c, "unverified")):
            m.refresh_from_db()
            self.assertEqual(m.verification, level)
        self.assertEqual(Match.objects.get(pk=b.pk).provenance["faceit_check"]["diff"], 1)

    def test_pairing_does_not_confuse_a_win_with_a_loss_of_the_same_score(self):
        win = make_match(self.u, "faceit.dem", (13, 12, 1), score=(13, 3), map_name="de_dust2")
        loss_row = row("1-loss", (7, 15, 4), score=(3, 13), map_name="de_dust2")
        win_row = row("1-win", (13, 12, 1), score=(13, 3), map_name="de_dust2")
        pair_rows(self.u, [loss_row, win_row])
        self.assertIsNone(loss_row["match_id"])
        self.assertEqual(win_row["match_id"], win.id)

    def test_agent_demos_pair_by_faceit_id_even_if_stats_differ(self):
        m = make_match(self.u, "1-zzzz.dem", (1, 1, 1))
        r = row("1-zzzz", (30, 5, 5))
        pair_rows(self.u, [r])
        self.assertEqual(r["match_id"], m.id)

    def test_heuristic_pairing_requires_map_score_and_kills_but_accepts_zero(self):
        m = make_match(self.u, "manual.dem", (0, 0, 0))
        good = row("1-aaaa", (0, 0, 0))
        rows = [{**good, key: value} for key, value in (("map", ""), ("score", None), ("kills", None))]
        pair_rows(self.u, [*rows, good])
        self.assertEqual([r["match_id"] for r in rows], [None, None, None])
        self.assertEqual(good["match_id"], m.id)
        self.assertEqual(crosscheck(self.u, [good]), {m.id: 0})

    def test_heuristic_pairing_requires_the_player_on_one_team(self):
        make_match(self.u, "manual.dem", (4, 5, 0))
        self.u.steam_id = "missing"
        r = row("1-aaaa", (4, 5, 0))
        pair_rows(self.u, [r])
        self.assertIsNone(r["match_id"])

    def test_incomplete_kda_keeps_filename_link_and_existing_evidence(self):
        m = make_match(self.u, "1-aaaa.dem", (0, 0, 0))
        r = row("1-aaaa", (0, None, 0), map_name="")
        r["score"] = None
        pair_rows(self.u, [r])
        self.assertEqual(r["match_id"], m.id)
        self.assertEqual(crosscheck(self.u, [r]), {})
        m.refresh_from_db()
        self.assertEqual(m.verification, Match.Verification.UNVERIFIED)
        self.assertNotIn("faceit_check", m.provenance)

        self.assertEqual(crosscheck(self.u, [{**r, "deaths": 0}]), {m.id: 0})
        m.refresh_from_db()
        previous = m.provenance["faceit_check"]
        self.assertEqual(crosscheck(self.u, [r]), {})
        m.refresh_from_db()
        self.assertEqual(m.verification, Match.Verification.VERIFIED)
        self.assertEqual(m.provenance["faceit_check"], previous)

    @override_settings(FACEIT_API_KEY="fixture")
    def test_only_reported_valid_date_is_recorded_on_filename_match(self):
        mid = "1-00000000-0000-0000-0000-000000000001"
        m = make_match(self.u, f"{mid}.dem", (0, 0, 0))
        c = APIClient()
        c.force_authenticate(self.u)
        key = _history_key(self.u.faceit_id)
        self.addCleanup(cache.delete, key)
        for timestamp, expected in (
            (None, None), ("Infinity", None), ("1760000000123", datetime.fromtimestamp(1760000000, timezone.utc)),
        ):
            with self.subTest(timestamp=timestamp):
                cache.delete(key)
                with patch("matches.faceit_history._stats", return_value=[
                    {"stats": {"Match Id": mid, "Match Finished At": timestamp}},
                ]):
                    response = c.get("/api/v1/faceit/matches?sparse=1")
                self.assertEqual(response.status_code, 200)
                item = response.json()["results"][0]
                self.assertEqual(item["match_id"], m.id)
                self.assertEqual(item["finished_at"], int(expected.timestamp()) if expected else None)
                m.refresh_from_db()
                self.assertEqual(m.played_at, expected)
