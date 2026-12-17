from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from rest_framework.test import APIClient

from accounts.models import User

from .models import Clip, Highlight
from .test_crosscheck import STEAM
from .test_render_recovery import AGENT_AUTH, RecoveryFixtures


class MP4Fixtures(RecoveryFixtures):
    def setUp(self):
        super().setUp()
        self.owner.steam_id = STEAM
        self.owner.save(update_fields=["steam_id"])
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(
            MEDIA_ROOT=self.media, RENDER_AGENT_TOKEN="test-render-recovery",
            STORAGE_MP4_ENFORCE=True, STORAGE_MP4_FREE_BYTES="10", STORAGE_MP4_PRO_BYTES=None,
        ))
        self.poster = self.enterContext(patch("matches.clips.make_poster"))

    def _export(self, **overrides):
        client = APIClient()
        client.force_authenticate(self.owner)
        round_fields = {} if "sources" in overrides else {"round_number": 1}
        return client.post(f"/api/v1/matches/{self.match.pk}/clips", {
            "kind": "round", "steamid": STEAM, **round_fields, **overrides,
        }, format="json")

    def _existing(self, **overrides):
        return Clip.objects.create(**{
            "match": self.match, "requested_by": self.owner, "kind": Clip.Kind.ROUND,
            "round_number": 1, "steamid": STEAM, "player_name": "Player",
            "start_tick": 100, "end_tick": 800, "status": Clip.Status.READY,
            "file": "clips/legacy.mp4", "size_bytes": 10, **overrides,
        })

    def _rendering(self, **overrides):
        return self._existing(**{
            "status": Clip.Status.RENDERING, "agent": "primary", "operator_claim": True,
            "file": "", "size_bytes": None, "credit_cost": 2, "attempts": 1, **overrides,
        })

    def _complete(self, clip, size, agent="primary"):
        client = APIClient()
        return client.post(f"/api/v1/render/jobs/{clip.pk}/complete", {
            "agent": agent, "file": SimpleUploadedFile("clip.mp4", b"x" * size),
        }, **AGENT_AUTH)

    def _balance(self):
        return User.objects.get(pk=self.owner.pk).credits

    def _files(self):
        return [path for path in self.media.rglob("*") if path.is_file()]


class MP4QuotaTests(MP4Fixtures, TestCase):
    def test_queue_rejects_new_retry_and_quote_at_limit_but_reuses_duplicate(self):
        existing = self._queue()
        self._existing()
        balance = self._balance()
        duplicate = self._export()
        self.assertEqual((duplicate.status_code, duplicate.json()["id"]), (200, existing.pk))
        new = self._export(options={"template": "hype"})
        self.assertEqual((new.status_code, new.json()["code"]), (400, "mp4_storage_full"))
        existing.status = Clip.Status.FAILED
        existing.save(update_fields=["status"])
        retry = self._export()
        self.assertEqual((retry.status_code, retry.json()["code"]), (400, "mp4_storage_full"))
        other = self._match(self.owner, "second")
        for match in (self.match, other):
            Highlight.objects.create(
                match=match, steamid=STEAM, round_number=1, type="kill", label="Kill",
                start_tick=150, end_tick=220, detector="fixture",
            )
        quote = self._export(kind="montage", sources=[
            {"match_id": self.match.pk, "rounds": [1]},
            {"match_id": other.pk, "rounds": [1]},
        ], preview=True)
        self.assertEqual((quote.status_code, quote.json().get("code")), (400, "mp4_storage_full"), quote.content)
        self.assertEqual(self._balance(), balance)
        self.assertEqual(Clip.objects.count(), 2)

    def test_unknown_existing_size_blocks_new_export_and_terminal_completion(self):
        self._existing(size_bytes=None)
        denied = self._export()
        self.assertEqual((denied.status_code, denied.json()["code"]), (400, "mp4_storage_unknown"))
        clip = self._rendering()
        balance = self._balance()
        denied = self._complete(clip, 5)
        self.assertEqual((denied.status_code, denied.json()["code"]), (409, "mp4_storage_unknown"))
        self.assertEqual(self._complete(clip, 5).status_code, 404)
        clip.refresh_from_db()
        self.assertEqual(clip.error, "MP4 storage usage is unknown.")
        self.assertEqual(clip.status, Clip.Status.FAILED)
        self.assertTrue(clip.refunded)
        self.assertEqual(self._balance(), balance + clip.credit_cost)
        self.assertEqual(self._files(), [])
        self.poster.assert_not_called()

    def test_completion_counts_requester_ready_files_only_and_allows_exact_fit(self):
        other = User.objects.create_user("other-mp4", email="other-mp4@example.test")
        self._existing(requested_by=other, size_bytes=10)
        self._existing(file="", size_bytes=None)
        self._existing(status=Clip.Status.QUEUED, size_bytes=100)
        self._existing(size_bytes=3)
        clip = self._rendering()
        self.assertEqual(self._complete(clip, 7, agent="wrong").status_code, 404)
        with self.captureOnCommitCallbacks(execute=True):
            done = self._complete(clip, 7)
        self.assertEqual(done.status_code, 200, done.content)
        clip.refresh_from_db()
        self.assertEqual((clip.status, clip.size_bytes), (Clip.Status.READY, 7))
        self.assertEqual(len(self._files()), 1)
        self.poster.assert_called_once()

    def test_orphan_completion_cannot_bypass_enforcement(self):
        clip = self._rendering(requested_by=None)
        response = self._complete(clip, 5)
        self.assertEqual((response.status_code, response.json()["code"]), (409, "mp4_storage_unknown"))
        self.assertEqual(self._files(), [])

    def test_known_overage_rejects_before_storing_and_preserves_existing_clip(self):
        existing = self._existing(size_bytes=5)
        rejected = self._rendering()
        balance = self._balance()
        response = self._complete(rejected, 6)
        self.assertEqual((response.status_code, response.json()["code"]), (409, "mp4_storage_full"))
        self.assertEqual(self._balance(), balance + rejected.credit_cost)
        existing.refresh_from_db()
        self.assertEqual((existing.status, existing.file.name, existing.size_bytes),
                         (Clip.Status.READY, "clips/legacy.mp4", 5))
        self.assertEqual(self._files(), [])
        self.poster.assert_not_called()

    def test_enforcement_leaves_unconfigured_plan_unlimited(self):
        self.owner.role = User.Role.PRO
        self.owner.save(update_fields=["role"])
        self._existing(size_bytes=None)
        self._queue()
        self.assertEqual(self._complete(self._rendering(), 11).status_code, 200)

    @override_settings(STORAGE_MP4_ENFORCE=False)
    def test_flag_off_keeps_configured_limits_advisory(self):
        self._existing(size_bytes=None)
        self._existing()
        self._queue()
        self.assertEqual(self._complete(self._rendering(), 11).status_code, 200)


class ConcurrentMP4QuotaTests(MP4Fixtures, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_completions_only_store_one_clip_and_refund_the_other(self):
        clips = [self._rendering(), self._rendering()]
        balance = self._balance()
        start = Barrier(2)

        def complete(clip):
            try:
                start.wait(timeout=10)
                response = self._complete(clip, 6)
                return response.status_code, response.json().get("code")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(complete, clips), [(200, None), (409, "mp4_storage_full")])

        ready = Clip.objects.get(status=Clip.Status.READY)
        rejected = Clip.objects.get(status=Clip.Status.FAILED)
        self.assertEqual(ready.size_bytes, 6)
        self.assertEqual(rejected.error, "MP4 storage limit exceeded.")
        self.assertTrue(rejected.refunded)
        self.assertFalse(rejected.file)
        self.assertEqual(self._balance(), balance + rejected.credit_cost)
        self.assertEqual(len(self._files()), 1)
        self.poster.assert_called_once()
