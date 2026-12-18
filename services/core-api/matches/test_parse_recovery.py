import hashlib
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Notification, User

from .models import Demo, DemoUpload, Match
from .tasks import INITIAL_DISPATCH_GRACE, MAX_PARSE_ATTEMPTS, notify_demo_analysis, process_demo, recover_parses
from .tests import DEMO_BYTES, fake_result


class ParseRecoveryTests(TestCase):
    def setUp(self):
        self.media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.user = User.objects.create(username="recovery-user")
        self.demo = Demo.objects.create(
            sha256=hashlib.sha256(DEMO_BYTES).hexdigest(), original_name="test.dem", size_bytes=len(DEMO_BYTES),
        )
        self.demo.file.save("test.dem", ContentFile(DEMO_BYTES))
        DemoUpload.objects.create(user=self.user, demo=self.demo)

    def expire(self, field="parse_lease_until"):
        Demo.objects.filter(pk=self.demo.pk).update(**{field: timezone.now() - timedelta(seconds=1)})

    def test_recovery_dispatches_at_grace_boundary_with_current_attempt_generation(self):
        now = timezone.now()
        grace_cutoff = now - INITIAL_DISPATCH_GRACE
        demos = Demo.objects.filter(pk=self.demo.pk)
        # A reparse reuses the original upload time and retains the generation of prior attempts.
        demos.update(status=Demo.Status.DOWNLOADED, created_at=grace_cutoff + timedelta(microseconds=1), attempts=4)
        with (
            patch("matches.tasks.timezone.now", return_value=now),
            patch.object(process_demo, "apply_async") as dispatch,
        ):
            self.assertEqual(recover_parses(), 0)
            dispatch.assert_not_called()
            demos.update(created_at=grace_cutoff)
            self.assertEqual(recover_parses(), 1)
            dispatch.assert_called_once_with(args=(self.demo.pk, 4), expires=60)

    def test_transient_failure_retries_with_backoff_and_stops_at_limit(self):
        with patch("matches.tasks.run_parser", side_effect=TimeoutError("temporary parser failure")) as parser:
            for attempt, delay in enumerate((30, 120), start=1):
                before = timezone.now()
                self.assertEqual(process_demo(self.demo.pk), Demo.Status.PARSING)
                self.demo.refresh_from_db()
                self.assertIsNone(self.demo.parse_lease_until)
                self.assertGreaterEqual(self.demo.parse_retry_at, before + timedelta(seconds=delay))
                self.assertLessEqual(self.demo.parse_retry_at, timezone.now() + timedelta(seconds=delay))
                self.assertEqual(process_demo(self.demo.pk), Demo.Status.PARSING)
                self.assertEqual(recover_parses(), 0)
                self.assertEqual(parser.call_count, attempt)
                self.expire("parse_retry_at")

            self.assertEqual(process_demo(self.demo.pk), Demo.Status.FAILED)
            self.assertEqual(process_demo(self.demo.pk), Demo.Status.FAILED)
            self.assertEqual(parser.call_count, MAX_PARSE_ATTEMPTS)

        self.demo.refresh_from_db()
        self.assertIsNone(self.demo.parse_retry_at)
        self.assertIn("temporary parser failure", self.demo.error)

    def test_worker_loss_and_duplicate_delivery_produce_one_result_and_notification(self):
        def lost_worker(path):
            self.assertEqual(process_demo(self.demo.pk), Demo.Status.PARSING)
            self.assertEqual(recover_parses(), 0)
            raise SystemExit("worker lost")

        with patch("matches.tasks.run_parser", side_effect=lost_worker) as parser:
            with self.assertRaises(SystemExit):
                process_demo(self.demo.pk)
            self.assertEqual(parser.call_count, 1)

        self.expire()
        with patch.object(process_demo, "apply_async") as dispatch:
            self.assertEqual(recover_parses(), 1)
            dispatch.assert_called_once_with(args=(self.demo.pk, 1), expires=60)

        with patch("matches.tasks.run_parser", side_effect=fake_result) as parser:
            self.assertEqual(process_demo(self.demo.pk, 1), Demo.Status.ANALYZED)
            self.assertEqual(process_demo(self.demo.pk, 1), Demo.Status.ANALYZED)
            self.assertEqual(process_demo(self.demo.pk), Demo.Status.ANALYZED)
            parser.assert_called_once()
        self.demo.refresh_from_db()
        self.assertEqual(self.demo.attempts, 2)
        self.assertEqual(Match.objects.filter(demo=self.demo).count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.user, kind="analysis_done").count(), 1)

    def test_expired_success_cannot_overwrite_current_result(self):
        def stale_result(path):
            self.expire()
            with patch("matches.tasks.run_parser", side_effect=fake_result):
                self.assertEqual(process_demo(self.demo.pk, 1), Demo.Status.ANALYZED)
            result = fake_result(path)
            result["match"]["map"] = "de_stale"
            return result

        with patch("matches.tasks.run_parser", side_effect=stale_result):
            self.assertEqual(process_demo(self.demo.pk), Demo.Status.ANALYZED)
        self.assertEqual(Match.objects.get(demo=self.demo).map_name, "de_inferno")
        self.assertEqual(Notification.objects.filter(user=self.user, kind="analysis_done").count(), 1)

    def test_expired_failure_cannot_discard_current_attempts_backoff(self):
        def stale_failure(path):
            self.expire()
            with patch("matches.tasks.run_parser", side_effect=TimeoutError("current failure")):
                self.assertEqual(process_demo(self.demo.pk, 1), Demo.Status.PARSING)
            raise ValueError("stale failure")

        with patch("matches.tasks.run_parser", side_effect=stale_failure):
            self.assertEqual(process_demo(self.demo.pk), Demo.Status.PARSING)
        self.demo.refresh_from_db()
        self.assertEqual(self.demo.attempts, 2)
        self.assertIsNotNone(self.demo.parse_retry_at)
        self.assertEqual(self.demo.error, "TimeoutError: current failure")

    def test_exhausted_worker_loss_becomes_failed(self):
        Demo.objects.filter(pk=self.demo.pk).update(
            status=Demo.Status.PARSING, attempts=MAX_PARSE_ATTEMPTS, parse_attempts=MAX_PARSE_ATTEMPTS,
            parse_lease_until=timezone.now() - timedelta(seconds=1),
        )
        with patch("matches.tasks.run_parser") as parser:
            self.assertEqual(process_demo(self.demo.pk, MAX_PARSE_ATTEMPTS), Demo.Status.FAILED)
            parser.assert_not_called()
        self.demo.refresh_from_db()
        self.assertIn("Parse lease expired", self.demo.error)

    def test_pending_notification_survives_worker_loss_after_result_commit(self):
        with patch("matches.tasks.run_parser", side_effect=fake_result), patch(
            "matches.tasks.notify_demo_analysis", side_effect=SystemExit("worker lost")
        ):
            with self.assertRaises(SystemExit):
                process_demo(self.demo.pk)

        self.demo.refresh_from_db()
        self.assertEqual(self.demo.status, Demo.Status.ANALYZED)
        self.assertTrue(self.demo.parse_notification_pending)
        with patch.object(notify_demo_analysis, "apply_async") as dispatch:
            self.assertEqual(recover_parses(), 1)
            dispatch.assert_called_once_with(args=(self.demo.pk, 1), expires=60)

        notify_demo_analysis(self.demo.pk, 1)
        notify_demo_analysis(self.demo.pk, 1)
        self.demo.refresh_from_db()
        self.assertFalse(self.demo.parse_notification_pending)
        self.assertEqual(Notification.objects.filter(user=self.user, kind="analysis_done").count(), 1)
