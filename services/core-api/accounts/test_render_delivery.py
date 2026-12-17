from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, override_settings
from kombu.exceptions import OperationalError

from .models import Notification
from .notifications import notify
from .tasks import deliver_notification_channels


class RenderDeliveryTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("render-owner", email="owner@example.org")

    def test_enqueues_only_after_commit(self):
        with (
            override_settings(CELERY_TASK_ALWAYS_EAGER=False),
            patch.object(deliver_notification_channels, "apply_async") as enqueue,
            patch("accounts.notifications._deliver") as deliver,
            self.captureOnCommitCallbacks(execute=True),
        ):
            with transaction.atomic():
                notice = notify(self.owner, "video_failed", dedupe_key="render:1", enqueue_delivery=True)
                self.assertIsNone(
                    notify(self.owner, "video_failed", dedupe_key="render:1", enqueue_delivery=True)
                )
                enqueue.assert_not_called()
        enqueue.assert_called_once_with(args=(notice.pk,), retry=False)
        deliver.assert_not_called()

    def test_rollback_drops_notice_and_delivery(self):
        with (
            patch.object(deliver_notification_channels, "apply_async") as enqueue,
            self.captureOnCommitCallbacks(execute=True),
        ):
            with transaction.atomic():
                notice = notify(self.owner, "video_failed", enqueue_delivery=True)
                transaction.set_rollback(True)
        self.assertFalse(Notification.objects.filter(pk=notice.pk).exists())
        enqueue.assert_not_called()

    def test_unavailable_broker_keeps_notice_without_inline_delivery(self):
        with (
            override_settings(CELERY_TASK_ALWAYS_EAGER=False),
            patch.object(deliver_notification_channels, "apply_async", side_effect=OperationalError("offline")),
            patch("accounts.notifications._deliver") as deliver,
            self.assertLogs("accounts.notifications", level="WARNING"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            notice = notify(self.owner, "video_failed", enqueue_delivery=True)
        self.assertTrue(Notification.objects.filter(pk=notice.pk).exists())
        deliver.assert_not_called()

    def test_eager_execution_skips_provider_calls(self):
        with (
            override_settings(CELERY_TASK_ALWAYS_EAGER=True),
            patch.object(deliver_notification_channels, "apply_async") as enqueue,
            patch("accounts.notifications._deliver") as deliver,
            self.captureOnCommitCallbacks(execute=True),
        ):
            notice = notify(self.owner, "video_failed", enqueue_delivery=True)
            deliver_notification_channels.apply(args=(notice.pk,), throw=True)
        deliver.assert_not_called()
        enqueue.assert_not_called()

    def test_worker_reloads_current_preferences(self):
        notice = Notification.objects.create(user=self.owner, kind="video_failed")
        with patch("accounts.notifications._deliver") as deliver:
            deliver_notification_channels.run(notice.pk)
            deliver.assert_called_once_with(self.owner, notice)
            deliver.reset_mock()
            get_user_model().objects.filter(pk=self.owner.pk).update(notify_off=["video_failed"])
            deliver_notification_channels.run(notice.pk)
            get_user_model().objects.filter(pk=self.owner.pk).update(notify_off=[], is_active=False)
            deliver_notification_channels.run(notice.pk)
            notice.delete()
            deliver_notification_channels.run(notice.pk)
            deliver.assert_not_called()
