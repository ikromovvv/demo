from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import User

from .ingest import ingest_demo
from .models import Demo, DemoUpload, Match, MatchPositions


class ReplayQuotaFixtures:
    def setUp(self):
        super().setUp()
        self.high = User.objects.create_user("high", email="high@example.test", role=User.Role.PRO)
        self.low = User.objects.create_user("low", email="low@example.test")
        self.original = User.objects.create_user("original", email="original@example.test")

    def demo(self, name, replay_size, owner=None):
        digest = sha256(name.encode()).hexdigest()
        demo = Demo.objects.create(
            sha256=digest, original_name=name, file=f"demos/{name}", size_bytes=len(name),
            status=Demo.Status.ANALYZED,
        )
        match = Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=1)
        MatchPositions.objects.create(match=match, data={"step": 32, "rounds": {}}, size_bytes=replay_size)
        DemoUpload.objects.create(demo=demo, user=owner or self.original)
        return demo

    def upload(self, demo, users, *, required=None):
        file = SimpleUploadedFile(demo.original_name, demo.original_name.encode())
        return ingest_demo(file, demo.sha256, file.size, file.name, [owner.pk for owner in users],
                           required_user_id=required.pk if required else None)

    def denial(self, demo, owner):
        return DemoUpload.objects.get(demo=demo, user=owner).replay_denial


@override_settings(STORAGE_REPLAY_LINK_ENFORCE=True, STORAGE_REPLAY_FREE_BYTES="5", STORAGE_REPLAY_PRO_BYTES="10")
class ReplayQuotaTests(ReplayQuotaFixtures, TestCase):
    def test_shared_import_keeps_analytics_and_grants_exact_fit_only_for_eligible_owner(self):
        shared = self.demo("shared.dem", 6)
        self.demo("high-existing.dem", 4, owner=self.high)

        result = self.upload(shared, [self.low, self.high])

        self.assertEqual(result.admitted_user_ids, {self.low.pk, self.high.pk})
        self.assertEqual(self.denial(shared, self.low), DemoUpload.ReplayDenial.FULL)
        self.assertEqual(self.denial(shared, self.high), "")
        self.assertEqual(self.denial(shared, self.original), "")
        self.assertEqual(result.demo.match.positions.size_bytes, 6)

    def test_existing_unknown_and_incoming_unknown_are_not_counted_as_zero(self):
        self.demo("legacy.dem", None, owner=self.low)
        sized = self.demo("sized.dem", 1)
        unknown = self.demo("unknown.dem", None)

        self.upload(sized, [self.low])
        self.upload(unknown, [self.high])

        self.assertEqual(self.denial(sized, self.low), DemoUpload.ReplayDenial.UNKNOWN)
        self.assertEqual(self.denial(unknown, self.high), DemoUpload.ReplayDenial.UNKNOWN)

    def test_previous_grant_stays_and_denials_are_not_charged(self):
        previous = self.demo("previous.dem", 5, owner=self.low)
        refused = self.demo("refused.dem", 5)
        next_demo = self.demo("next.dem", 5)
        self.upload(refused, [self.low], required=self.low)
        self.assertEqual(self.denial(refused, self.low), DemoUpload.ReplayDenial.FULL)

        self.upload(previous, [self.low], required=self.low)
        self.assertEqual(self.denial(previous, self.low), "")
        DemoUpload.objects.filter(demo=previous, user=self.low).delete()
        self.upload(next_demo, [self.low], required=self.low)
        self.assertEqual(self.denial(next_demo, self.low), "")
        self.assertEqual(self.denial(refused, self.low), DemoUpload.ReplayDenial.FULL)

    def test_flag_off_reupload_clears_only_requesting_owners_denial(self):
        demo = self.demo("existing.dem", 100)
        self.upload(demo, [self.low, self.high])
        with override_settings(STORAGE_REPLAY_LINK_ENFORCE=False):
            self.upload(demo, [self.low, self.high], required=self.low)
        self.assertEqual(self.denial(demo, self.low), "")
        self.assertEqual(self.denial(demo, self.high), DemoUpload.ReplayDenial.FULL)

    def test_retry_grants_when_headroom_returns(self):
        held = self.demo("held.dem", 4, owner=self.low)
        target = self.demo("target.dem", 2)
        self.upload(target, [self.low], required=self.low)
        self.assertEqual(self.denial(target, self.low), DemoUpload.ReplayDenial.FULL)
        MatchPositions.objects.filter(match__demo=held).update(size_bytes=3)
        self.upload(target, [self.low], required=self.low)
        self.assertEqual(self.denial(target, self.low), "")

    def test_missing_replay_and_unconfigured_plan_do_not_block_link(self):
        no_positions = self.demo("no-positions.dem", 99)
        MatchPositions.objects.filter(match__demo=no_positions).delete()
        large = self.demo("large.dem", 99)
        with override_settings(STORAGE_REPLAY_PRO_BYTES=None):
            self.upload(no_positions, [self.low])
            self.upload(large, [self.high])
        waiting = DemoUpload.objects.get(demo=no_positions, user=self.low)
        self.assertEqual(waiting.replay_denial, "")
        self.assertTrue(waiting.replay_pending)
        self.assertEqual(self.denial(large, self.high), "")

    def test_new_demo_records_pending_only_for_configured_owners(self):
        payload = b"not-yet-parsed"
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media, STORAGE_REPLAY_PRO_BYTES=None):
            result = ingest_demo(SimpleUploadedFile("new.dem", payload), sha256(payload).hexdigest(),
                                 len(payload), "new.dem", [self.low.pk, self.high.pk])
            self.assertTrue(result.created)
            self.assertEqual((Path(media) / result.demo.file.name).read_bytes(), payload)
        self.assertEqual(set(result.demo.uploads.filter(replay_pending=True).values_list("user_id", flat=True)),
                         {self.low.pk})

    def test_restore_preserves_existing_replay_grant_and_checks_new_owner(self):
        restored = self.demo("restore.dem", 6, owner=self.low)
        Demo.objects.filter(pk=restored.pk).update(file="")
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            result = self.upload(restored, [self.original], required=self.original)
            self.assertEqual((Path(media) / result.demo.file.name).read_bytes(), b"restore.dem")
        self.assertEqual(self.denial(restored, self.low), "")
        self.assertEqual(self.denial(restored, self.original), DemoUpload.ReplayDenial.FULL)

    def test_legacy_insert_can_omit_replay_fields_after_migration(self):
        demo = self.demo("legacy-writer.dem", 4)
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO matches_demoupload (demo_id, user_id, created_at) VALUES (%s, %s, %s)",
                [demo.pk, self.low.pk, timezone.now()],
            )
        imported = DemoUpload.objects.get(demo=demo, user=self.low)
        self.assertEqual(imported.replay_denial, "")
        self.assertFalse(imported.replay_pending)

    def test_replay_queries_are_batched_and_do_not_fetch_json(self):
        destination = self.demo("batched.dem", 4)
        owners = [self.low, self.high, *User.objects.bulk_create([
            User(username=f"extra-{number}") for number in range(5)
        ])]
        with CaptureQueriesContext(connection) as queries:
            self.upload(destination, owners)
        replay_reads = [
            query["sql"] for query in queries.captured_queries
            if query["sql"].startswith("SELECT") and "matches_matchpositions" in query["sql"]
        ]
        self.assertEqual(len(replay_reads), 2)
        self.assertFalse(any('"matches_matchpositions"."data"' in sql for sql in replay_reads))
        self.assertEqual(destination.uploads.count(), len(owners) + 1)


@override_settings(STORAGE_REPLAY_LINK_ENFORCE=True, STORAGE_REPLAY_FREE_BYTES="5")
class ConcurrentReplayQuotaTests(ReplayQuotaFixtures, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_same_owner_cannot_claim_two_replays_with_one_slot(self):
        demos = [self.demo(name, 4) for name in ("one.dem", "two.dem")]
        start = Barrier(2)

        def upload(demo):
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '10s'")
                start.wait(timeout=10)
                return self.upload(demo, [self.low], required=self.low).admitted_user_ids
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(upload, demos)), [{self.low.pk}, {self.low.pk}])

        self.assertCountEqual([self.denial(demo, self.low) for demo in demos],
                              ["", DemoUpload.ReplayDenial.FULL])
        self.assertTrue(all(self.denial(demo, self.original) == "" for demo in demos))
