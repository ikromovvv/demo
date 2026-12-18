"""Opt-in regression for the public LaihoE/demoparser src/parser/test_demo.dem fixture."""

import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files import File
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User

from .models import Demo, DemoUpload, Match


FIXTURE_SHA256 = "84a1a4191302bdd2a3bbb5a727842093744b1fb1a228aeec630369e44b622cb2"


class RealDemoTests(TestCase):
    def setUp(self):
        fixture = os.getenv("DEMOLENS_TEST_DEMO")
        if not fixture:
            self.skipTest("Set DEMOLENS_TEST_DEMO to the local demoparser fixture")
        self.fixture = Path(fixture)
        try:
            with self.fixture.open("rb") as data:
                digest = hashlib.file_digest(data, "sha256").hexdigest()
        except OSError:
            raise AssertionError("DEMOLENS_TEST_DEMO must point to a readable local fixture") from None
        self.assertEqual(digest, FIXTURE_SHA256, "Unexpected demo fixture")
        media = self.enterContext(TemporaryDirectory(prefix="demolens-real-demo-"))
        self.enterContext(override_settings(
            MEDIA_ROOT=media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
            CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}},
            CELERY_TASK_ALWAYS_EAGER=True,
            CELERY_BROKER_URL="memory://",
            REDIS_URL=None,
            FACEIT_API_KEY="",
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            MOBILE_PUSH_ENABLED=False,
            TELEGRAM_BOT_TOKEN="",
            VAPID_PUBLIC_KEY="",
        ))

    def client_for(self, username):
        user = User.objects.create_user(username, email=f"{username}@example.test")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
        return client

    def upload(self, client, name):
        with self.fixture.open("rb") as data, self.captureOnCommitCallbacks(execute=True):
            return client.post("/api/v1/demos/upload", {"file": File(data, name=name)}, format="multipart")

    def test_real_demo_upload_parse_replay_and_owner_access(self):
        first = self.client_for("fixture-owner")
        second = self.client_for("fixture-co-owner")
        stranger = self.client_for("fixture-stranger")
        first_name = "first-private-label.dem"
        second_name = "duplicate-private-label.dem"

        created = self.upload(first, first_name)
        self.assertEqual(created.status_code, 201)
        demo = Demo.objects.get()
        self.assertEqual(demo.status, Demo.Status.ANALYZED)
        self.assertEqual(demo.sha256, FIXTURE_SHA256)
        self.assertEqual(demo.original_name, first_name)
        alias = f"demo-{demo.pk}.dem"
        self.assertEqual(created.json()["original_name"], alias)

        duplicate = self.upload(second, second_name)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.json()["id"], demo.pk)
        self.assertEqual(duplicate.json()["original_name"], alias)
        demo.refresh_from_db()
        self.assertEqual(demo.attempts, 1)
        self.assertEqual(Demo.objects.count(), 1)
        self.assertEqual(DemoUpload.objects.filter(demo=demo).count(), 2)

        match = Match.objects.get(demo=demo)
        demo_url = f"/api/v1/demos/{demo.pk}"
        match_url = f"/api/v1/matches/{match.pk}"
        with self.subTest(access="non-owner"):
            for url in ("/api/v1/demos", "/api/v1/matches"):
                response = stranger.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json()["results"]), 0)
            for url in (demo_url, match_url, match_url + "/positions?round=1", match_url + "/heatmap"):
                self.assertEqual(stranger.get(url).status_code, 404)

        for owner in (first, second):
            metadata = owner.get(demo_url)
            self.assertEqual(metadata.status_code, 200)
            self.assertEqual(metadata.json()["original_name"], alias)
            details = owner.get(match_url)
            self.assertEqual(details.status_code, 200)
            self.assertFalse(
                any(name.encode() in details.content for name in (first_name, second_name)),
                "Match response exposed a private upload name",
            )

        result = details.json()
        self.assertEqual((result["map_name"], result["rounds_played"]), ("de_mirage", 9))
        self.assertEqual(result["verification"], Match.Verification.UNVERIFIED)
        self.assertEqual(result["provenance"]["sha256"], FIXTURE_SHA256)
        self.assertTrue(result["provenance"]["parser_version"])
        player_ids = {player["steamid"] for player in result["players"]}
        self.assertEqual(len(result["players"]), 10)
        self.assertEqual(len(player_ids), 10)
        self.assertEqual(len(result["kills"]), 64)
        self.assertEqual(len(result["highlights"]), 28)

        rounds = result["rounds"]
        self.assertEqual([round_["number"] for round_ in rounds], list(range(1, 10)))
        live_samples = 0
        replay_kills = 0
        recorded_equipment = 0
        for round_ in rounds:
            number = round_["number"]
            with self.subTest(round=number):
                response = first.get(match_url + "/positions", {"round": number})
                self.assertEqual(response.status_code, 200)
                positions = response.json()
                self.assertEqual(positions["round"], number)
                self.assertEqual(positions["map"], "de_mirage")
                ticks = positions["t"]
                self.assertGreater(len(ticks), 1)
                self.assertGreaterEqual(positions["end_tick"], ticks[-1])
                self.assertTrue(all(a < b for a, b in zip(ticks, ticks[1:])))
                tracks = positions["p"]
                self.assertTrue(tracks and tracks.keys() <= player_ids)
                self.assertTrue(all(len(track) == len(ticks) for track in tracks.values()))
                equipment = positions.get("equipment", {})
                self.assertTrue(equipment.keys() <= tracks.keys())
                for changes in equipment.values():
                    self.assertTrue(all(0 <= index < len(ticks) for index, _ in changes))
                    self.assertTrue(all(a[0] < b[0] for a, b in zip(changes, changes[1:])))
                    recorded_equipment += sum(value is not None and value[2] is not None for _, value in changes)
                alive = sum(point is not None and point[3] > 0 for track in tracks.values() for point in track)
                self.assertGreater(alive, 0)
                live_samples += alive
                replay_kills += len(positions["kills"])
        self.assertEqual(replay_kills, 64)
        self.assertGreater(recorded_equipment, 0)

        heatmap = first.get(match_url + "/heatmap")
        self.assertEqual(heatmap.status_code, 200)
        grid = heatmap.json()
        self.assertEqual(grid["map"], "de_mirage")
        self.assertEqual(len(grid["grid"]), 48)
        self.assertTrue(all(len(row) == 48 for row in grid["grid"]))
        self.assertEqual((grid["samples"], sum(map(sum, grid["grid"]))), (live_samples, live_samples))
