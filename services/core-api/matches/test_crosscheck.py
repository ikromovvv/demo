from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import User

from .faceit_history import _state_key, crosscheck, pair_rows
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


def faceit_id(index):
    return f"1-00000000-0000-0000-0000-{index:012d}"


class CrosscheckTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("p", password="x" * 12, steam_id=STEAM, faceit_id="f1")

    def test_levels_follow_the_difference_from_faceit(self):
        a = make_match(self.u, "1-00000000-0000-0000-0000-000000000001.dem", (10, 10, 3))
        b = make_match(self.u, "1-00000000-0000-0000-0000-000000000002.dem", (10, 10, 3))
        c = make_match(self.u, "1-00000000-0000-0000-0000-000000000003.dem", (10, 10, 3))
        rows = [row("1-00000000-0000-0000-0000-000000000001", (10, 10, 3)), row("1-00000000-0000-0000-0000-000000000002", (11, 10, 3)), row("1-00000000-0000-0000-0000-000000000003", (20, 5, 0))]
        pair_rows(self.u, rows)
        diffs = crosscheck(self.u, rows)
        self.assertEqual(diffs, {a.id: 0, b.id: 1, c.id: 18})
        for m, level in ((a, "verified"), (b, "partially_verified"), (c, "unverified")):
            m.refresh_from_db()
            self.assertEqual(m.verification, level)
        self.assertEqual(Match.objects.get(pk=b.pk).provenance["faceit_check"]["diff"], 1)

    def test_pairing_does_not_confuse_a_win_with_a_loss_of_the_same_score(self):
        win = make_match(self.u, "faceit.dem", (13, 12, 1), score=(13, 3), map_name="de_dust2")
        loss_row = row("1-00000000-0000-0000-0000-000000000004", (7, 15, 4), score=(3, 13), map_name="de_dust2")
        win_row = row("1-00000000-0000-0000-0000-000000000005", (13, 12, 1), score=(13, 3), map_name="de_dust2")
        pair_rows(self.u, [loss_row, win_row])
        self.assertIsNone(loss_row["match_id"])
        self.assertEqual(win_row["match_id"], win.id)

    def test_agent_demos_pair_by_faceit_id_even_if_stats_differ(self):
        m = make_match(self.u, "1-00000000-0000-0000-0000-000000000006.dem", (1, 1, 1))
        r = row("1-00000000-0000-0000-0000-000000000006", (30, 5, 5))
        pair_rows(self.u, [r])
        self.assertEqual(r["match_id"], m.id)

    def test_manual_pairing_requires_unique_candidates_on_both_sides(self):
        match = make_match(self.u, "manual.dem", (10, 10, 3))
        rows = [row(faceit_id(11), (10, 10, 3)), row(faceit_id(12), (11, 10, 3))]
        for ordered in (rows, rows[::-1]):
            pair_rows(self.u, ordered)
            self.assertEqual([r["match_id"] for r in ordered], [None, None])
        pair_rows(self.u, rows[:1])
        self.assertEqual(rows[0]["match_id"], match.pk)

        make_match(self.u, "other-manual.dem", (12, 11, 3))
        pair_rows(self.u, rows[:1])
        self.assertIsNone(rows[0]["match_id"])

    def test_exact_ids_are_reserved_and_duplicate_provider_or_local_ids_are_ambiguous(self):
        mid = "1-abcdefab-0000-0000-0000-000000000013"
        exact = make_match(self.u, f"{mid.upper()}.dem", (10, 10, 3))
        manual = make_match(self.u, "manual-second.dem", (10, 10, 3))
        rows = [row(faceit_id(14), (10, 10, 3)), row(mid, (30, 3, 11))]
        pair_rows(self.u, rows)
        self.assertEqual([r["match_id"] for r in rows], [manual.pk, exact.pk])

        duplicate_provider = [row(mid, (10, 10, 3)), row(mid.upper(), (10, 10, 3))]
        pair_rows(self.u, duplicate_provider)
        self.assertEqual([r["match_id"] for r in duplicate_provider], [None, None])
        make_match(self.u, f"{mid}.dem", (9, 9, 3))
        pair_rows(self.u, rows[1:])
        self.assertIsNone(rows[1]["match_id"])

    def test_manual_pairing_rejects_missing_or_ambiguous_roster_and_foreign_uploads(self):
        foreign = User.objects.create_user("neighbor", email="neighbor@example.test")
        match = make_match(self.u, "foreign.dem", (10, 10, 3))
        DemoUpload.objects.filter(demo_id=match.demo_id, user=self.u).update(user=foreign)
        candidate = row(faceit_id(15), (10, 10, 3))
        pair_rows(self.u, [candidate])
        self.assertIsNone(candidate["match_id"])

        DemoUpload.objects.create(demo_id=match.demo_id, user=self.u)
        for teams in ([], [{"players": None}, {}],
                      [{"players": [STEAM], "score": 13}, {"players": [STEAM], "score": 9}]):
            with self.subTest(teams=teams):
                Match.objects.filter(pk=match.pk).update(teams=teams)
                pair_rows(self.u, [candidate])
                self.assertIsNone(candidate["match_id"])

    @override_settings(FACEIT_API_KEY="test-only")
    def test_sparse_metadata_has_null_metrics_and_never_writes_verification_or_played_at(self):
        mid = faceit_id(16)
        match = make_match(self.u, f"{mid}.dem", (0, 0, 0))
        cache.set(f"faceit-history:{self.u.faceit_id}", [row(mid, (0, 0, 0))])
        self.addCleanup(cache.delete, f"faceit-history:{self.u.faceit_id}")
        provider = [
            None, {"stats": ["malformed"]},
            {"stats": {"Match Id": mid, "Map": None, "Score": "13/9", "Deaths": "bad",
                       "Kills": "0", "ADR": "NaN", "Match Finished At": 1_700_000_000_000}},
            {"stats": {"Match Id": faceit_id(17), "Map": "de_mirage", "Score": "13/9", "Result": "1",
                       "Kills": "7", "Deaths": "4", "Assists": "0", "ADR": "81", "Match Finished At": "inf"}},
        ]
        client = APIClient()
        client.force_authenticate(self.u)
        with patch("matches.faceit_history._stats", return_value=provider) as fetch:
            response = client.get("/api/v1/faceit/matches")
            self.assertEqual(response.status_code, 200)
            fetch.assert_called_once_with(self.u.faceit_id)
        sparse, valid = response.json()["results"]
        self.assertEqual(sparse["match_id"], match.pk)
        self.assertEqual(sparse["map"], "")
        self.assertEqual([sparse[key] for key in ("score", "won", "kills", "deaths", "assists", "adr", "finished_at")],
                         [None, None, 0, None, None, None, 1_700_000_000])
        self.assertEqual([valid[key] for key in ("score", "won", "kills", "deaths", "assists", "adr", "finished_at")],
                         [[13, 9], True, 7, 4, 0, 81.0, None])
        self.assertNotIn("_schema", sparse)
        match.refresh_from_db()
        self.assertEqual(match.verification, Match.Verification.UNVERIFIED)
        self.assertNotIn("faceit_check", match.provenance)
        self.assertIsNone(match.played_at)

    def test_repeated_crosscheck_avoids_bulk_match_fields_and_per_match_reads_or_writes(self):
        fixtures = []
        for index in range(21, 41):
            mid = faceit_id(index)
            match = make_match(self.u, f"{mid}.dem", (10, 10, 3))
            Match.objects.filter(pk=match.pk).update(kills=[{"large-data": "x" * 8192}])
            fixtures.append(row(mid, (10, 10, 3)))
        for rows in (fixtures[:1], fixtures):
            pair_rows(self.u, rows)
            self.assertEqual(len(crosscheck(self.u, rows, remember_played_at=True)), len(rows))
            with CaptureQueriesContext(connection) as queries:
                pair_rows(self.u, rows)
                self.assertEqual(len(crosscheck(self.u, rows, remember_played_at=True)), len(rows))
            self.assertEqual(len(queries), 2)
            for query in queries:
                self.assertTrue(query["sql"].startswith("SELECT"))
                self.assertNotIn('"matches_match"."kills"', query["sql"])

    @override_settings(FACEIT_API_KEY="test-only")
    def test_import_states_use_one_cache_batch_for_unpaired_rows(self):
        rows = [row(faceit_id(i), (10, 10, 3)) for i in (18, 19)]
        states = {_state_key(self.u.pk, rows[0]["faceit_match_id"]): "importing",
                  _state_key(self.u.pk, rows[1]["faceit_match_id"]): "failed"}
        client = APIClient()
        client.force_authenticate(self.u)
        with patch("matches.faceit_history.history", return_value=rows), \
                patch("matches.faceit_history.cache.get_many", return_value=states) as get:
            response = client.get("/api/v1/faceit/matches")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([r["import_state"] for r in response.json()["results"]], ["importing", "failed"])
        get.assert_called_once_with(list(states))
