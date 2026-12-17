from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.devices import digest
from accounts.models import Device, Notification, User

from .clips import CLAIM_TIMEOUT, MAX_ATTEMPTS, RESTART_GRACE
from .models import Clip, Round
from .tasks import expire_clip_queue
from .test_crosscheck import STEAM, make_match

AGENT_AUTH = {"HTTP_AUTHORIZATION": "Agent test-render-recovery"}


class RecoveryFixtures:
    def setUp(self):
        self.owner = User.objects.create_user("render-owner", email="render-owner@example.test")
        self.match = self._match(self.owner, "owner")

    def _match(self, owner, label):
        match = make_match(owner, f"1-{label}.dem", (15, 10, 2))
        match.demo.file = f"demos/{label}.dem"
        match.demo.save(update_fields=["file"])
        Round.objects.create(match=match, number=1, start_tick=100, end_tick=800)
        return match

    def _queue(self, owner=None, match=None):
        owner = owner or self.owner
        match = match or self.match
        client = APIClient()
        client.force_authenticate(owner)
        response = client.post(f"/api/v1/matches/{match.pk}/clips", {
            "kind": "round",
            "round_number": 1,
            "steamid": STEAM,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return Clip.objects.get(pk=response.json()["id"])

    def _claim(self, agent="primary", auth=None):
        response = APIClient().post(
            "/api/v1/render/claim", {"agent": agent}, format="json", **(auth or AGENT_AUTH),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["job"]

    def _job(self, clip, action):
        return APIClient().post(f"/api/v1/render/jobs/{clip.pk}/{action}", {
            "agent": "primary",
        }, format="json", **AGENT_AUTH)

    def _silence(self, clip, interval):
        Clip.objects.filter(pk=clip.pk).update(claimed_at=timezone.now() - interval - timedelta(seconds=2))

    def _assert_failed(self, clip):
        clip.refresh_from_db()
        self.assertEqual(clip.status, Clip.Status.FAILED)
        self.assertEqual(clip.attempts, MAX_ATTEMPTS)
        self.assertTrue(clip.refunded)
        self.assertIsNotNone(clip.finished_at)
        self.assertTrue(clip.error)


@override_settings(RENDER_AGENT_TOKEN="test-render-recovery")
class RenderRecoveryTests(RecoveryFixtures, TestCase):
    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, REDIS_URL="redis://127.0.0.1:1/0")
    def test_claim_recovers_exhausted_job_without_waiting_for_notification_providers(self):
        exhausted = self._queue()
        Clip.objects.filter(pk=exhausted.pk).update(attempts=MAX_ATTEMPTS)
        other = User.objects.create_user("next-render-owner", email="next-render-owner@example.test")
        next_job = self._queue(other, self._match(other, "next"))

        with (
            patch("accounts.notifications._deliver", side_effect=TimeoutError("provider stalled")) as deliver,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.assertEqual(self._claim()["id"], next_job.pk)

        deliver.assert_not_called()
        notice = Notification.objects.get(user=self.owner, kind="video_failed")
        self.assertEqual(notice.url, f"/matches/{self.match.pk}")
        self._assert_failed(exhausted)
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)
        next_job.refresh_from_db()
        self.assertEqual((next_job.status, next_job.attempts), (Clip.Status.RENDERING, 1))

    def test_same_clip_refunds_and_notifies_once_on_each_failed_export(self):
        notices = Notification.objects.filter(user=self.owner, kind="video_failed")
        clip_id = None
        with patch("accounts.notifications._deliver"), patch("accounts.mobile_delivery.enqueue"):
            for cycle in (1, 2):
                clip = self._queue()
                if clip_id is None:
                    clip_id = clip.pk
                self.assertEqual(clip.pk, clip_id)
                self.assertEqual(clip.attempts, 0)
                self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits - clip.credit_cost)

                for attempt in range(1, MAX_ATTEMPTS + 1):
                    self.assertEqual(self._claim()["id"], clip.pk)
                    clip.refresh_from_db()
                    self.assertEqual(clip.attempts, attempt)
                    self._silence(clip, CLAIM_TIMEOUT)

                with self.captureOnCommitCallbacks(execute=True):
                    if cycle == 1:
                        self.assertIsNone(self._claim())
                    else:
                        self.assertEqual(expire_clip_queue(), 1)
                    self.assertIsNone(self._claim())
                    self.assertEqual(expire_clip_queue(), 0)
                    self.assertEqual(self._job(clip, "fail").status_code, 404)

                self._assert_failed(clip)
                self.assertEqual(notices.count(), cycle)
                self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)

    def test_three_disconnects_stop_render_and_new_request_gets_fresh_budget(self):
        clip = self._queue()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.assertEqual(self._claim()["id"], clip.pk)
            clip.refresh_from_db()
            self.assertEqual(clip.attempts, attempt)
            self._silence(clip, RESTART_GRACE)
            self.assertIsNone(self._claim("other-desktop"))

        with patch("accounts.notifications.notify") as notify, self.captureOnCommitCallbacks(execute=True):
            self.assertIsNone(self._claim())
            self.assertIsNone(self._claim())
            self.assertEqual(expire_clip_queue(), 0)
        self.assertEqual([call.args[1] for call in notify.call_args_list], ["video_failed"])
        self._assert_failed(clip)
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)

        next_clip = self._queue()
        self.assertEqual((next_clip.status, next_clip.attempts, next_clip.refunded), (Clip.Status.QUEUED, 0, False))
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits - next_clip.credit_cost)

    def test_release_on_last_attempt_returns_job_to_queue(self):
        clip = self._queue()
        Clip.objects.filter(pk=clip.pk).update(attempts=MAX_ATTEMPTS - 1)
        self.assertEqual(self._claim()["id"], clip.pk)
        self.assertEqual(self._job(clip, "release").status_code, 200)
        clip.refresh_from_db()
        self.assertEqual((clip.status, clip.attempts), (Clip.Status.QUEUED, MAX_ATTEMPTS - 1))
        self.assertEqual(expire_clip_queue(), 0)
        self.assertEqual(self._claim()["id"], clip.pk)

    def test_device_poll_only_recovers_own_jobs(self):
        other = User.objects.create_user("other-owner", email="other-owner@example.test")
        other_clip = self._queue(other, self._match(other, "other"))
        own_clip = self._queue()
        Clip.objects.filter(pk__in=[other_clip.pk, own_clip.pk]).update(
            attempts=MAX_ATTEMPTS, status=Clip.Status.RENDERING, agent="primary",
            claimed_at=timezone.now() - CLAIM_TIMEOUT - timedelta(seconds=2),
        )
        Device.objects.create(
            user=self.owner,
            name="Test desktop",
            access_hash=digest("recovery-device-token"),
            refresh_hash=digest("recovery-refresh-token"),
            access_expires=timezone.now() + timedelta(minutes=5),
        )
        self.assertIsNone(self._claim(auth={"HTTP_AUTHORIZATION": "Device recovery-device-token"}))
        self._assert_failed(own_clip)
        other_clip.refresh_from_db()
        self.assertEqual(other_clip.status, Clip.Status.RENDERING)
        self.assertFalse(other_clip.refunded)

    def test_periodic_recovery_refunds_legacy_queued_and_stale_rendering(self):
        clip = self._queue()
        other = User.objects.create_user("other-owner", email="other-owner@example.test")
        queued = self._queue(other, self._match(other, "other"))
        Clip.objects.filter(pk=clip.pk).update(
            attempts=MAX_ATTEMPTS, status=Clip.Status.RENDERING,
            claimed_at=timezone.now() - CLAIM_TIMEOUT - timedelta(seconds=2),
        )
        Clip.objects.filter(pk=queued.pk).update(attempts=MAX_ATTEMPTS)
        with patch("accounts.notifications.notify") as notify, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(expire_clip_queue(), 2)
            self.assertEqual(expire_clip_queue(), 0)
        for job in (clip, queued):
            self._assert_failed(job)
        self.assertCountEqual([call.args[0].pk for call in notify.call_args_list], [self.owner.pk, other.pk])
        for owner in (self.owner, other):
            self.assertEqual(User.objects.get(pk=owner.pk).credits, owner.credits)


@override_settings(RENDER_AGENT_TOKEN="test-render-recovery")
class ConcurrentRenderRecoveryTests(RecoveryFixtures, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update_skip_locked")
    def test_two_claims_and_periodic_recovery_refund_and_notify_once(self):
        clip = self._queue()
        Clip.objects.filter(pk=clip.pk).update(
            attempts=MAX_ATTEMPTS, status=Clip.Status.RENDERING, agent="primary",
            claimed_at=timezone.now() - CLAIM_TIMEOUT - timedelta(seconds=2),
        )
        gate = Barrier(3, timeout=10)

        def compete(operation):
            try:
                gate.wait()
                return operation()
            finally:
                connections.close_all()

        with patch("accounts.notifications.notify") as notify, ThreadPoolExecutor(max_workers=3) as workers:
            claim_one = workers.submit(compete, self._claim)
            claim_two = workers.submit(compete, lambda: self._claim("other-desktop"))
            periodic = workers.submit(compete, expire_clip_queue)
            self.assertIsNone(claim_one.result(timeout=15))
            self.assertIsNone(claim_two.result(timeout=15))
            self.assertIn(periodic.result(timeout=15), (0, 1))

        self._assert_failed(clip)
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)
        self.assertEqual([call.args[1] for call in notify.call_args_list], ["video_failed"])

    @skipUnlessDBFeature("has_select_for_update_skip_locked")
    def test_concurrent_keepalive_prevents_recovery_of_last_attempt(self):
        clip = self._queue()
        Clip.objects.filter(pk=clip.pk).update(attempts=MAX_ATTEMPTS - 1)
        self.assertEqual(self._claim()["id"], clip.pk)
        self._silence(clip, CLAIM_TIMEOUT)

        def periodic():
            try:
                return expire_clip_queue()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as workers:
            with transaction.atomic():
                # Leave the keepalive uncommitted so recovery sees a stale timestamp
                # but cannot lock the live job while the heartbeat saves.
                self.assertEqual(self._job(clip, "alive").status_code, 200)
                self.assertEqual(workers.submit(periodic).result(timeout=15), 0)
        self.assertEqual(expire_clip_queue(), 0)
        clip.refresh_from_db()
        self.assertEqual(clip.status, Clip.Status.RENDERING)
        self.assertFalse(clip.refunded)
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits - clip.credit_cost)
