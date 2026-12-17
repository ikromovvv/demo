from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.devices import digest
from accounts.models import Device, User

from .clips import CLAIM_TIMEOUT, MAX_ATTEMPTS, RESTART_GRACE
from .models import Clip
from .render_capacity import eligible_jobs
from .test_render_recovery import AGENT_AUTH, RecoveryFixtures


class CapacityFixtures(RecoveryFixtures):
    def _another_job(self, label):
        owner = User.objects.create_user(label, email=f"{label}@example.test")
        return self._queue(owner, self._match(owner, label))

    def _device_auth(self):
        Device.objects.create(
            user=self.owner, name="Desktop",
            access_hash=digest("capacity-device"), refresh_hash=digest("capacity-refresh"),
            access_expires=timezone.now() + timedelta(minutes=5),
        )
        return {"HTTP_AUTHORIZATION": "Device capacity-device"}


@override_settings(
    RENDER_AGENT_TOKEN="test-render-recovery",
    RENDER_OPERATOR_MAX_ACTIVE=2,
    RENDER_OPERATOR_MAX_ACTIVE_CREDITS=7,
)
class OperatorCapacityTests(CapacityFixtures, TestCase):
    def test_selects_highest_priority_job_that_fits_remaining_credits(self):
        first = self._queue()
        costly = self._another_job("costly")
        fitting = self._another_job("fitting")
        Clip.objects.filter(pk=first.pk).update(credit_cost=5, priority=3)
        Clip.objects.filter(pk=costly.pk).update(credit_cost=4, priority=2)
        Clip.objects.filter(pk=fitting.pk).update(credit_cost=2, priority=1)
        credits = User.objects.get(pk=costly.requested_by_id).credits

        self.assertEqual(self._claim()["id"], first.pk)
        self.assertEqual(self._claim("second")["id"], fitting.pk)
        self.assertIsNone(self._claim("third"))
        costly.refresh_from_db()
        self.assertEqual((costly.status, costly.attempts), (Clip.Status.QUEUED, 0))
        self.assertEqual(User.objects.get(pk=costly.requested_by_id).credits, credits)

        self.assertEqual(self._job(first, "release").status_code, 200)
        # Lower the released job's priority to exercise the freed credit budget.
        Clip.objects.filter(pk=first.pk).update(priority=1)
        self.assertEqual(self._claim("third")["id"], costly.pk)
        first.refresh_from_db()
        self.assertEqual(first.attempts, 0)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE=1)
    def test_legacy_claim_counts_toward_cap_and_private_claim_bypasses_it(self):
        private = self._queue()
        legacy = self._another_job("legacy")
        Clip.objects.filter(pk=legacy.pk).update(
            status=Clip.Status.RENDERING, claimed_at=timezone.now(), agent="legacy",
        )

        self.assertIsNone(self._claim())
        self.assertEqual(self._claim(auth=self._device_auth())["id"], private.pk)
        private.refresh_from_db()
        self.assertIs(private.operator_claim, False)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE=1)
    def test_private_claim_does_not_count_toward_cap(self):
        private = self._queue()
        operator = self._another_job("operator")
        self.assertEqual(self._claim(auth=self._device_auth())["id"], private.pk)
        self.assertEqual(self._claim()["id"], operator.pk)
        operator.refresh_from_db()
        self.assertIs(operator.operator_claim, True)

    def test_same_named_credentials_cannot_touch_each_others_claim(self):
        device_auth = self._device_auth()
        clip = self._queue()
        for claim_auth, other_auth in ((AGENT_AUTH, device_auth), (device_auth, AGENT_AUTH)):
            with self.subTest(claim_auth=claim_auth is AGENT_AUTH):
                self.assertEqual(self._claim(auth=claim_auth)["id"], clip.pk)
                self._silence(clip, RESTART_GRACE)
                self.assertIsNone(self._claim(auth=other_auth))
                base = f"/api/v1/render/jobs/{clip.pk}"
                self.assertEqual(APIClient().get(f"{base}/demo", **other_auth).status_code, 404)
                for action in ("alive", "release", "fail", "complete"):
                    response = APIClient().post(f"{base}/{action}", {"agent": "primary"}, **other_auth)
                    self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    APIClient().post(f"{base}/release", {"agent": "primary"}, **claim_auth).status_code, 200,
                )
        clip.refresh_from_db()
        self.assertEqual((clip.status, clip.attempts), (Clip.Status.QUEUED, 0))

    def test_device_restart_grace_cannot_refund_operator_claim_with_same_name(self):
        clip = self._queue()
        self.assertEqual(self._claim()["id"], clip.pk)
        Clip.objects.filter(pk=clip.pk).update(attempts=MAX_ATTEMPTS)
        self._silence(clip, RESTART_GRACE)

        self.assertIsNone(self._claim(auth=self._device_auth()))
        clip.refresh_from_db()
        self.assertEqual(clip.status, Clip.Status.RENDERING)
        self.assertFalse(clip.refunded)
        self.assertIsNone(self._claim())
        self._assert_failed(clip)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE=1)
    def test_exhausted_claim_refund_releases_slot(self):
        clip = self._queue()
        next_clip = self._another_job("next")
        Clip.objects.filter(pk=clip.pk).update(
            status=Clip.Status.RENDERING, operator_claim=True, attempts=MAX_ATTEMPTS,
            claimed_at=timezone.now(), agent="old",
        )
        self.assertIsNone(self._claim())
        self._silence(clip, CLAIM_TIMEOUT)
        self.assertEqual(self._claim()["id"], next_clip.pk)
        self._assert_failed(clip)
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)


@override_settings(
    RENDER_AGENT_TOKEN="test-render-recovery",
    RENDER_OPERATOR_MAX_ACTIVE=1,
    RENDER_OPERATOR_MAX_ACTIVE_CREDITS=7,
)
class ConcurrentOperatorCapacityTests(CapacityFixtures, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update_skip_locked")
    def test_two_operator_agents_cannot_take_the_last_slot(self):
        jobs = self._queue(), self._another_job("parallel")
        gate = Barrier(2, timeout=10)

        def claim(agent):
            try:
                gate.wait()
                return self._claim(agent)
            finally:
                connections.close_all()

        # Keep the winning transaction open until the other worker has
        # evaluated capacity while the slot still looks empty in the database.
        def overlap_admission(queryset):
            eligible = eligible_jobs(queryset)
            gate.wait()
            return eligible

        with (
            patch("matches.render_capacity.eligible_jobs", side_effect=overlap_admission),
            ThreadPoolExecutor(max_workers=2) as workers,
        ):
            first, second = workers.map(claim, ("alpha", "beta"))
        claimed = [job for job in (first, second) if job is not None]
        self.assertEqual(len(claimed), 1)
        self.assertIn(claimed[0]["id"], [job.pk for job in jobs])
        self.assertEqual(Clip.objects.filter(operator_claim=True, status=Clip.Status.RENDERING).count(), 1)
        self.assertEqual(Clip.objects.filter(status=Clip.Status.QUEUED, attempts=0).count(), 1)
