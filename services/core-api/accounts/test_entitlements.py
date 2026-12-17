from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Demo, DemoUpload

from . import entitlements as ent
from .models import User


class EntitlementTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("e", email="e@example.com", password="x" * 12)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def demo(self, name, size, user=None):
        d = Demo.objects.create(sha256=name.ljust(64, "0"), original_name=name, size_bytes=size, file=f"demos/{name}")  # a stored file: removed ones do not count
        DemoUpload.objects.create(user=user or self.u, demo=d)
        return d

    def test_plan_follows_role_and_pro_is_bigger_everywhere(self):
        self.assertEqual(ent.plan_of(self.u), "free")
        for k in ("api_keys", "webhooks", "ai_budget_x", "storage_bytes"):
            self.assertGreater(ent.PLANS["pro"][k], ent.PLANS["free"][k], k)
        self.u.role = "pro"
        self.assertEqual(ent.plan_of(self.u), "pro")

    def test_storage_counts_my_uploads_and_warns_at_80_percent(self):
        quota = ent.PLANS["free"]["storage_bytes"]
        self.demo("1-a.dem", int(quota * 0.5))
        self.demo("1-b.dem", 10 ** 6, user=User.objects.create_user("o", email="o@example.com", password="x" * 12))  # not mine
        r = self.c.get("/api/v1/auth/entitlements").json()
        self.assertEqual((r["plan"], r["storage"]["used"], r["storage"]["warn"], r["storage"]["full"]), ("free", int(quota * 0.5), False, False))
        self.demo("1-c.dem", int(quota * 0.35))
        r = self.c.get("/api/v1/auth/entitlements").json()
        self.assertTrue(r["storage"]["warn"])
        self.assertEqual(r["billing"], "not_available")

    def test_a_full_store_refuses_new_demos_and_deletes_nothing(self):
        self.demo("1-big.dem", ent.PLANS["free"]["storage_bytes"])
        self.assertIn("full", ent.storage_check(self.u, 1))
        self.assertIsNone(ent.storage_check(self.u, 0))
        self.assertEqual(Demo.objects.count(), 1)
        self.u.role = "pro"
        self.assertIsNone(ent.storage_check(self.u, 10 ** 9))  # Pro has room

    def test_upload_over_quota_is_403_but_resending_a_held_demo_is_fine(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from matches.views import CS2_DEMO_MAGIC
        data = CS2_DEMO_MAGIC + b"x" * 64
        with override_settings(DEMO_MAX_UPLOAD_BYTES=10 ** 6):
            self.demo("1-full.dem", ent.PLANS["free"]["storage_bytes"])
            r = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("2-new.dem", data)}, format="multipart")
            self.assertEqual((r.status_code, r.json()["code"]), (403, "storage_quota"))
            import hashlib
            Demo.objects.filter(sha256="1-full.dem".ljust(64, "0")).update(sha256=hashlib.sha256(data).hexdigest())
            r = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("2-new.dem", data)}, format="multipart")
            self.assertNotEqual(r.status_code, 403)  # already held: not new storage

    @override_settings(AI_MONTHLY_BUDGET_USD=1.0)
    def test_ai_allowance_scales_with_plan(self):
        self.assertEqual(ent.ai_budget_usd(self.u), 1.0)
        self.u.role = "pro"
        self.assertEqual(ent.ai_budget_usd(self.u), 5.0)

    def test_expired_shared_demo_requires_capacity_for_existing_owners(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from django.core.files.uploadedfile import SimpleUploadedFile
        from matches.views import CS2_DEMO_MAGIC

        payload = CS2_DEMO_MAGIC + b"a" * 64
        other = User.objects.create_user("shared", email="shared@example.com")
        held = self.demo("expired.dem", len(payload))
        Demo.objects.filter(pk=held.pk).update(file=None, sha256=hashlib.sha256(payload).hexdigest())
        DemoUpload.objects.create(user=other, demo=held)
        filling = self.demo("other-full.dem", ent.PLANS["free"]["storage_bytes"], user=other)

        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            denied = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("again.dem", payload)},
                                 format="multipart")
            self.assertEqual((denied.status_code, denied.json()["code"]), (403, "storage_quota"))
            self.assertEqual(denied.json()["detail"], "This shared demo cannot be restored within storage limits.")
            self.assertFalse(list(Path(media).rglob("*")))
            self.assertEqual(held.uploads.count(), 2)
            Demo.objects.filter(pk=filling.pk).update(file=None)
            admitted = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("again.dem", payload)},
                                   format="multipart")
            self.assertEqual(admitted.status_code, 200, admitted.content)
            held.refresh_from_db()
            self.assertEqual((Path(media) / held.file.name).read_bytes(), payload)
            self.assertEqual([ent.storage_used(user) for user in (self.u, other)], [len(payload), len(payload)])

    def test_failed_database_write_cleans_new_blob_and_suppresses_dispatch(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.db import IntegrityError
        from matches.ingest import ingest_demo
        from matches.views import CS2_DEMO_MAGIC

        payload = CS2_DEMO_MAGIC + b"race"
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media), \
                patch("matches.ingest.DemoUpload.objects.bulk_create", side_effect=IntegrityError), \
                self.captureOnCommitCallbacks(execute=False) as callbacks:
            with self.assertRaises(IntegrityError):
                ingest_demo(SimpleUploadedFile("data.dem", payload), hashlib.sha256(payload).hexdigest(),
                            len(payload), "data.dem", [self.u.pk])
            self.assertFalse(Demo.objects.exists())
            self.assertFalse(any(path.is_file() for path in Path(media).rglob("*")))
        self.assertEqual(callbacks, [])

    @override_settings(STORAGE_REPLAY_FREE_BYTES="100", STORAGE_MP4_FREE_BYTES="50", STORAGE_REPLAY_PRO_BYTES="10")
    def test_storage_meters_keep_shared_replays_and_only_count_owned_finished_mp4s(self):
        from matches.models import Clip, Match, MatchPositions

        other = User.objects.create_user("other", email="other@example.com", role=User.Role.PRO)
        held = self.demo("retained.dem", 40)
        DemoUpload.objects.create(user=other, demo=held)
        shared = Match.objects.create(demo=held, map_name="de_mirage", rounds_played=1)
        MatchPositions.objects.create(match=shared, data={"step": 32, "rounds": {}}, size_bytes=80)
        Demo.objects.filter(pk=held.pk).update(file="")
        private = Match.objects.create(demo=self.demo("legacy.dem", 55), map_name="de_dust2", rounds_played=1)
        MatchPositions.objects.create(match=private, data={"step": 32, "rounds": {}})
        common = dict(match=shared, kind=Clip.Kind.MOMENT, round_number=1, steamid="123",
                      player_name="player", start_tick=0, end_tick=1)
        Clip.objects.create(**common, requested_by=self.u, status=Clip.Status.READY, file="clip.mp4", size_bytes=50)
        Clip.objects.create(**common, requested_by=self.u, status=Clip.Status.READY, file="legacy.mp4")
        Clip.objects.create(**common, requested_by=self.u, status=Clip.Status.QUEUED, file="queued.mp4", size_bytes=500)
        Clip.objects.create(**common, requested_by=self.u, status=Clip.Status.READY, file="", size_bytes=500)
        Clip.objects.create(**common, requested_by=other, status=Clip.Status.READY, file="other.mp4", size_bytes=70)
        url = "/api/v1/auth/entitlements"
        result = self.c.get(url).json()
        self.assertEqual(result["storage"]["used"], 55)
        self.assertEqual(result["storage_by_type"], {
            "raw": {"count": 1, "known_bytes": 55, "unknown_count": 0, "limit_bytes": ent.PLANS["free"]["storage_bytes"],
                    "warn": False, "full": False},
            "replay": {"count": 2, "known_bytes": 80, "unknown_count": 1, "limit_bytes": 100,
                       "warn": True, "full": False},
            "mp4": {"count": 2, "known_bytes": 50, "unknown_count": 1, "limit_bytes": 50, "warn": True, "full": True},
        })
        self.c.force_authenticate(other)
        other_meters = self.c.get(url).json()["storage_by_type"]
        self.assertEqual(other_meters["raw"]["count"], 0)
        self.assertEqual(other_meters["replay"], {
            "count": 1, "known_bytes": 80, "unknown_count": 0, "limit_bytes": 10, "warn": True, "full": True,
        })
        self.assertEqual(other_meters["mp4"], {
            "count": 1, "known_bytes": 70, "unknown_count": 0, "limit_bytes": None, "warn": False, "full": False,
        })

    @override_settings(STORAGE_REPLAY_FREE_BYTES="unknown", STORAGE_MP4_FREE_BYTES="9007199254740992")
    def test_storage_meters_handle_invalid_optional_limits(self):
        meters = self.c.get("/api/v1/auth/entitlements").json()["storage_by_type"]
        for kind in ("replay", "mp4"):
            self.assertEqual(meters[kind], {
                "count": 0, "known_bytes": 0, "unknown_count": 0, "limit_bytes": None, "warn": False, "full": False,
            })

    def test_storage_meter_query_count_is_constant(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from matches.models import Match, MatchPositions

        url = "/api/v1/auth/entitlements"

        def add_replay(index):
            demo = self.demo(f"count-{index}.dem", 40)
            match = Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=1)
            MatchPositions.objects.create(match=match, data={"step": 32, "rounds": {}}, size_bytes=50)

        add_replay(0)
        with CaptureQueriesContext(connection) as first_queries:
            small = self.c.get(url).json()
        for index in range(1, 300):
            add_replay(index)
        with CaptureQueriesContext(connection) as final_queries:
            large = self.c.get(url).json()
        self.assertEqual(small["storage_by_type"]["replay"]["count"], 1)
        self.assertEqual(large["storage_by_type"]["replay"]["count"], 300)
        self.assertEqual(large["storage"]["used"], 12_000)
        self.assertEqual(len(first_queries), 2)
        self.assertEqual(len(final_queries), 2)
        media_queries = [query["sql"] for query in final_queries if any(
            table in query["sql"] for table in ("matches_demoupload", "matches_matchpositions", "matches_clip"))]
        self.assertEqual(len(media_queries), 1)
        self.assertTrue(all("SUM(" in sql and "COUNT(" in sql for sql in media_queries))
        self.assertNotRegex(media_queries[0].lower(), r"\bdata\b")
