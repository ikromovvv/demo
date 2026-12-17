import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.db import transaction
from django.test import TestCase, override_settings
from redis.exceptions import ConnectionError
from rest_framework.test import APIClient

from accounts.models import Notification, User
from accounts.notifications import notify
from matches.models import Demo, DemoUpload
from matches.tasks import _claim_parse, _fail_parse, save_result
from matches.tests import DEMO_BYTES, fake_result

from .live_events import demo_changed, notification_changed


CHANNEL = "local-tests:live:v1"


@override_settings(REALTIME_ENABLED=True, REALTIME_CHANNEL=CHANNEL, REDIS_URL="redis://127.0.0.1:1/0")
class LiveEventsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("first", email="first@example.test")
        self.other = User.objects.create_user("second", email="second@example.test")
        self.viewer = User.objects.create_user("viewer", email="viewer@example.test")
        self.demo = Demo.objects.create(sha256="0" * 64, original_name="private.dem", size_bytes=0)
        DemoUpload.objects.bulk_create([
            DemoUpload(user=self.user, demo=self.demo),
            DemoUpload(user=self.other, demo=self.demo),
        ])
        self.redis = self.enterContext(patch("config.live_events._publisher"))
        self.pipeline = self.redis.return_value.pipeline.return_value.__enter__.return_value

    def hints(self):
        return [(call.args[0], json.loads(call.args[1])) for call in self.pipeline.publish.call_args_list]

    def test_disabled_or_no_redis_does_not_query_or_schedule(self):
        for settings in ({"REALTIME_ENABLED": False}, {"REDIS_URL": None}):
            with override_settings(**settings), self.assertNumQueries(0), self.captureOnCommitCallbacks(execute=True) as callbacks:
                demo_changed(self.demo.pk)
                notification_changed(self.user.pk)
            self.assertEqual(callbacks, [])
        self.redis.assert_not_called()

    def test_rollback_drops_hints(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks, transaction.atomic():
            demo_changed(self.demo.pk)
            notification_changed(self.user.pk)
            transaction.set_rollback(True)
        self.assertEqual(callbacks, [])
        self.redis.assert_not_called()

    def test_parser_updates_only_invalidate_owners_and_ignore_duplicate_claim(self):
        with self.captureOnCommitCallbacks(execute=True):
            demo, _ = _claim_parse(self.demo.pk, None)
            self.assertIsNotNone(demo)
            duplicate, _ = _claim_parse(self.demo.pk, None)
            self.assertIsNone(duplicate)
            self.assertEqual(_fail_parse(demo.pk, demo.attempts, ValueError("private parser error"), 1), Demo.Status.FAILED)
            with TemporaryDirectory() as directory:
                source = Path(directory) / "input.dem"
                source.write_bytes(DEMO_BYTES)
                save_result(demo, fake_result(source))
            self.redis.assert_not_called()

        self.assertCountEqual(self.hints(), [
            (CHANNEL, {"user_id": user.pk, "type": "demos"})
            for user in (self.user, self.other)
            for _ in range(3)
        ])
        self.assertEqual(self.pipeline.execute.call_count, 3)

    def test_notifications_only_invalidate_on_create_and_actual_read(self):
        client = APIClient()
        client.force_authenticate(self.user)
        other_notice = Notification.objects.create(user=self.other, kind="highlight")
        with self.captureOnCommitCallbacks(execute=True), patch("accounts.notifications._deliver"):
            notice = notify(self.user, "analysis_done", dedupe_key="once", map="private_map")
            self.assertIsNone(notify(self.user, "analysis_done", dedupe_key="once"))
            self.assertEqual(client.post("/api/v1/auth/notifications", {"read": [other_notice.pk]}, format="json").json()["unread"], 1)
            self.assertEqual(client.post("/api/v1/auth/notifications", {"read": [notice.pk]}, format="json").json()["unread"], 0)
            self.assertEqual(client.post("/api/v1/auth/notifications", {"all": True}, format="json").json()["unread"], 0)
            self.redis.assert_not_called()
        self.assertEqual(self.hints(), [(CHANNEL, {"user_id": self.user.pk, "type": "notifications"})] * 2)
        other_notice.refresh_from_db()
        self.assertIsNone(other_notice.read_at)

    def test_publish_error_does_not_block_writes_or_expose_redis_details(self):
        self.pipeline.execute.side_effect = ConnectionError("private Redis details")
        with self.assertLogs("config.live_events", level="WARNING") as logs:
            with self.captureOnCommitCallbacks(execute=True), patch("accounts.notifications._deliver"):
                notice = notify(self.user, "analysis_done", dedupe_key="saved")
        self.assertTrue(Notification.objects.filter(pk=notice.pk).exists())
        self.assertEqual(self.pipeline.execute.call_count, 1)
        self.assertNotIn("private Redis details", str(logs.output))
