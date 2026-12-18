import json
import os
from subprocess import CompletedProcess
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User

from .heatmap import _go_heatmap, build_heatmap
from .models import Demo, DemoUpload, Match, MatchPositions, Round


class HeatmapTests(SimpleTestCase):
    def test_full_bounds_include_dead_samples_and_unmatched_rounds(self):
        positions = {
            "1": {"p": {"t": [[0, 0, 0, 100], None, [0, 0, 0, 0]], "ct": [[10, 10, 0, 50, 20]]}},
            "9": {"p": {"t": [[-10, -10, 0, 0]]}},
        }
        teams = {1: {"t"}}
        self.assertIsNone(build_heatmap({"1": {"p": {"t": [None]}}}, teams, "", "all"))
        t_map = build_heatmap(positions, teams, "t", "T")
        self.assertEqual(t_map["bounds"], [-10, -10, 10, 10])
        self.assertEqual(t_map["grid"][24][24], 1)
        self.assertEqual(t_map["samples"], 1)
        self.assertEqual(build_heatmap(positions, teams, "", "CT")["grid"][-1][-1], 1)
        self.assertEqual(build_heatmap(positions, teams, "other", "all")["samples"], 0)

    def test_point_bounds_do_not_shift_constant_axis_to_last_bin(self):
        positions = {"1": {"p": {"t": [[-5, -5, 0, 100]]}}}
        output = build_heatmap(positions, {1: {"t"}}, "", "all")
        self.assertEqual(output["grid"][0][0], 1)


    def test_optional_go_binary_matches_python_including_filters(self):
        binary = os.getenv("HEATMAP_TEST_GO_BINARY")
        if not binary:
            self.skipTest("Set HEATMAP_TEST_GO_BINARY to the compiled helper path")
        rounds = {
            "1": {"t": [1, 33, 65, 97], "p": {"a": [[-200, 5, 0, 100], [2, 3, 0, 0], [], None], "b": [[4, 5, 0, 90, 30]]}},
            "2": {"p": {"a": [[24, 10, 0, 100]], "b": [[-12, 20, 0, 40]]}},
            "3": {"p": {"a": [[200, -5, 0, 100]]}},
        }
        rosters = [(1, ["a"], ["b"]), (2, ["b"], ["a"])]
        teams = {n: set(t) for n, t, _ in rosters}
        raw = json.dumps({"economy": [{"round": 1, "cash": 800}], "rounds": rounds, "events": {"1": []}})
        for player in ("", "a", "b", "missing"):
            for side in ("T", "CT", "all"):
                with self.subTest(player=player, side=side):
                    self.assertEqual(_go_heatmap(binary, raw, rosters, player, side),
                                     build_heatmap(rounds, teams, player, side))


class HeatmapCacheTests(TestCase):
    def test_cache_reads_after_owner_check_and_reparse_invalidates(self):
        if connection.vendor != "postgresql":
            self.skipTest("Position row version uses PostgreSQL MVCC")
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id(),
        }}))
        owner = User.objects.create_user("heatmap-owner", email="heatmap-owner@example.test")
        demo = Demo.objects.create(sha256="0" * 64, original_name="map.dem", size_bytes=1)
        DemoUpload.objects.create(user=owner, demo=demo)
        match = Match.objects.create(demo=demo, map_name="de_test", rounds_played=1, rating_formula="fixture")
        round_ = Round.objects.create(match=match, number=1, start_tick=1, end_tick=32, t_players=["t"])
        positions = MatchPositions.objects.create(
            match=match, data={"rounds": {"1": {"p": {"t": [[1, 1, 0, 100]]}}}},
        )
        api = APIClient()
        api.force_authenticate(owner)
        url = f"/api/v1/matches/{match.pk}/heatmap?side=T"
        self.assertEqual(api.get(url).json()["samples"], 1)
        with patch("matches.heatmap.build_heatmap", side_effect=AssertionError("Unexpected recomputation")):
            self.assertEqual(api.get(url).json()["samples"], 1)
            api.force_authenticate(User.objects.create_user("heatmap-stranger", email="heatmap-stranger@example.test"))
            with patch("matches.heatmap.cache") as heatmap_cache:
                self.assertEqual(api.get(url).status_code, 404)
                heatmap_cache.get.assert_not_called()
        api.force_authenticate(owner)

        positions.data["rounds"]["1"]["p"]["t"].append([2, 2, 0, 100])
        positions.save(update_fields=["data"])
        self.assertEqual(api.get(url).json()["samples"], 2)
        cache.clear()
        wrong_grid = [[0] * 48 for _ in range(48)]
        wrong_grid[0][0] = 3
        invalid_outputs = (
            {"grid": [[]] * 48, "bounds": [0, 0, 1, 1], "samples": 0},
            {"grid": wrong_grid, "bounds": [0, 0, 1, 1], "samples": 2},
            {"grid": wrong_grid, "bounds": [2, 0, 1, 1], "samples": 3},
            {"grid": wrong_grid, "bounds": [float("nan"), 0, 1, 1], "samples": 3},
        )
        for output in invalid_outputs:
            cache.clear()
            with patch.dict(os.environ, {"HEATMAP_GO_BINARY": "/mock/demolens-heatmap"}), patch(
                "matches.heatmap.GO_MIN_BYTES", 0
            ), patch("matches.heatmap.subprocess.run", return_value=CompletedProcess(
                (), 0, stdout=json.dumps(output).encode()
            )) as go:
                self.assertEqual(api.get(url).json()["samples"], 2)
                self.assertEqual(api.get(url).json()["samples"], 2)
                go.assert_called_once()
        round_.t_players = []
        round_.save(update_fields=["t_players"])
        self.assertEqual(api.get(url).json()["samples"], 0)

        cache.clear()
        with patch.dict(os.environ, {"HEATMAP_GO_BINARY": "/absent/demolens-heatmap"}), patch(
            "matches.heatmap.GO_MIN_BYTES", 0
        ):
            self.assertEqual(api.get(url).json()["samples"], 0)

        cache.clear()
        with patch("matches.heatmap.cache") as heatmap_cache:
            heatmap_cache.get.side_effect = ConnectionError
            heatmap_cache.set.side_effect = ConnectionError
            self.assertEqual(api.get(url).json()["samples"], 0)
        positions.delete()
        self.assertEqual(api.get(url).status_code, 404)
