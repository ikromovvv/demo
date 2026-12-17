from datetime import timedelta
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from . import mobile_delivery as delivery
from .models import LoginSession, MobilePushSubscription, Notification, User
from .notifications import notify
from .tasks import check_mobile_push_receipt, fan_out_mobile_push, send_mobile_push

RECEIPT_ID = "c52e29a2-7fe9-47b2-9ac3-5c9e2bc2c78e"
UNREGISTERED = {"status": "error", "details": {"error": "DeviceNotRegistered"}}


@override_settings(
    MOBILE_PUSH_ENABLED=True,
    EXPO_ACCESS_TOKEN="",
    REDIS_URL="redis://127.0.0.1:1/0",
    CELERY_TASK_ALWAYS_EAGER=False,
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests-mobile-delivery"}},
)
class MobileDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user("owner", language="uz")
        self.session = LoginSession.objects.create(
            user=self.user, key_hash="test-session", last_seen=timezone.now(),
        )
        self.subscription = self.register(self.session)
        self.notice = self.make_notice()

    def register(self, session, token="ExpoPushToken[synthetic]"):
        return MobilePushSubscription.objects.create(session=session, token=token)

    def make_notice(self):
        return Notification.objects.create(
            user=self.user, kind="analysis_done", data={"map": "private map"}, url="/matches/7",
        )

    def test_enqueue_after_commit_dedupes_and_ignores_rolled_back_notices(self):
        with (
            patch.object(fan_out_mobile_push, "delay") as enqueue,
            patch("accounts.notifications._deliver"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            saved = notify(self.user, "video_ready", dedupe_key="mobile-test")
            self.assertIsNone(notify(self.user, "video_ready", dedupe_key="mobile-test"))
            with transaction.atomic():
                notify(self.user, "video_ready", dedupe_key="rollback")
                transaction.set_rollback(True)
            enqueue.assert_not_called()
        enqueue.assert_called_once_with(saved.pk)

    def test_delivery_disabled_with_an_eager_worker_or_no_broker(self):
        for options in ({"CELERY_TASK_ALWAYS_EAGER": True}, {"REDIS_URL": ""}):
            with (
                self.subTest(options=options),
                self.settings(**options),
                patch.object(fan_out_mobile_push, "delay") as enqueue,
                patch.object(send_mobile_push, "delay") as schedule,
                patch("accounts.mobile_delivery._post") as post,
                self.captureOnCommitCallbacks(execute=True),
            ):
                delivery.enqueue(self.notice.pk)
                delivery.fan_out(self.notice.pk)
                delivery.send(self.notice.pk, self.subscription.pk)
                delivery.check_receipt(self.subscription.pk, RECEIPT_ID)
            enqueue.assert_not_called()
            schedule.assert_not_called()
            post.assert_not_called()

    def test_fanout_rate_limit_and_duplicate_notice(self):
        with patch.object(send_mobile_push, "delay") as enqueue:
            delivery.fan_out(self.notice.pk)
            delivery.fan_out(self.notice.pk)
            enqueue.assert_called_once_with(self.notice.pk, self.subscription.pk)
            for _ in range(delivery.MAX_NOTICES_PER_HOUR + 2):
                delivery.fan_out(self.make_notice().pk)
            self.assertEqual(enqueue.call_count, delivery.MAX_NOTICES_PER_HOUR)

    @override_settings(EXPO_ACCESS_TOKEN="synthetic-access")
    def test_payload_only_contains_generic_text_and_expo_fields(self):
        with patch("accounts.mobile_delivery.requests.post") as request:
            request.return_value.status_code = 200
            request.return_value.json.return_value = {"data": {"status": "ok", "id": RECEIPT_ID}}
            self.assertEqual(delivery.send(self.notice.pk, self.subscription.pk), RECEIPT_ID)
            self.assertIsNone(delivery.send(self.notice.pk, self.subscription.pk))
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args, (delivery.SEND_URL,))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer synthetic-access")
        body = kwargs["json"]
        self.assertEqual(set(body), {"to", "title", "body", "channelId", "ttl"})
        self.assertEqual(body["body"], delivery.BODIES["uz"])
        self.assertEqual(body["channelId"], "demolens")
        self.assertLessEqual(body["ttl"], delivery.TTL_SECONDS)

    def test_send_skips_missing_notice_wrong_owner_and_late_registrations(self):
        wrong_user = User.objects.create_user("other", email="other@example.test")
        wrong_session = LoginSession.objects.create(
            user=wrong_user, key_hash="other-test-session", last_seen=timezone.now(),
        )
        wrong = self.register(wrong_session, "ExpoPushToken[wrong]")
        self.subscription.delete()
        recent = self.register(self.session)
        with patch("accounts.mobile_delivery._post") as post:
            delivery.send(self.notice.pk, wrong.pk)
            delivery.send(self.notice.pk, recent.pk)
            new_notice = self.make_notice()
            new_notice.delete()
            delivery.send(new_notice.pk, recent.pk)
        post.assert_not_called()

    def test_send_skips_old_session_opt_out_disabled_and_deleted_session(self):
        with patch("accounts.mobile_delivery._post") as post:
            self.session.last_seen -= timedelta(days=delivery.IDLE_DAYS + 1)
            self.session.save(update_fields=["last_seen"])
            delivery.send(self.notice.pk, self.subscription.pk)
            self.session.last_seen = timezone.now()
            self.session.save(update_fields=["last_seen"])
            self.user.notify_off = ["analysis_done"]
            self.user.save(update_fields=["notify_off"])
            delivery.send(self.notice.pk, self.subscription.pk)
            self.user.notify_off = []
            self.user.save(update_fields=["notify_off"])
            with self.settings(MOBILE_PUSH_ENABLED=False):
                delivery.send(self.notice.pk, self.subscription.pk)
            self.session.delete()
            delivery.send(self.notice.pk, self.subscription.pk)
        post.assert_not_called()

    def test_ticket_and_receipt_retire_only_the_original_registration(self):
        with patch("accounts.mobile_delivery._post", return_value=UNREGISTERED):
            delivery.send(self.notice.pk, self.subscription.pk)
        old_id = self.subscription.pk
        self.assertFalse(MobilePushSubscription.objects.filter(pk=old_id).exists())
        replacement = self.register(self.session)
        with patch("accounts.mobile_delivery._post", return_value={RECEIPT_ID: UNREGISTERED}) as post:
            delivery.check_receipt(old_id, RECEIPT_ID)
            post.assert_not_called()
            self.assertTrue(MobilePushSubscription.objects.filter(pk=replacement.pk).exists())
            delivery.check_receipt(replacement.pk, RECEIPT_ID)
            post.assert_called_once_with(delivery.RECEIPTS_URL, {"ids": [RECEIPT_ID]}, receipt=True)
        self.assertFalse(MobilePushSubscription.objects.filter(pk=replacement.pk).exists())

    def test_eager_delivery_does_not_send_or_poll_receipts(self):
        with (
            patch("accounts.mobile_delivery.send") as send,
            patch.object(check_mobile_push_receipt, "apply_async") as schedule,
        ):
            send_mobile_push.apply(args=(self.notice.pk, self.subscription.pk), throw=True)
        send.assert_not_called()
        schedule.assert_not_called()

    def test_worker_schedules_receipt_after_delay(self):
        with (
            patch("accounts.mobile_delivery.send", return_value=RECEIPT_ID),
            patch.object(check_mobile_push_receipt, "apply_async") as schedule,
        ):
            send_mobile_push.push_request(is_eager=False, retries=0)
            try:
                send_mobile_push.run(self.notice.pk, self.subscription.pk)
            finally:
                send_mobile_push.pop_request()
        schedule.assert_called_once_with(
            args=(self.subscription.pk, RECEIPT_ID), countdown=15 * 60,
        )

    def test_missing_receipt_can_retry_without_retiring_registration(self):
        with patch("accounts.mobile_delivery._post", return_value={}):
            with self.assertRaises(delivery.ProviderUnavailable):
                delivery.check_receipt(self.subscription.pk, RECEIPT_ID)
        self.assertTrue(MobilePushSubscription.objects.filter(pk=self.subscription.pk).exists())

    def test_explicit_throttling_is_retryable_and_timeouts_hide_secret(self):
        with patch("accounts.mobile_delivery.requests.post") as request:
            request.return_value.status_code = 429
            with self.assertRaises(delivery.ProviderUnavailable):
                delivery.send(self.notice.pk, self.subscription.pk)
            request.side_effect = requests.ReadTimeout("synthetic sensitive payload")
            with self.assertLogs("accounts.mobile_delivery", level="WARNING") as warnings:
                delivery.send(self.notice.pk, self.subscription.pk, attempt=1)
            self.assertNotIn("synthetic sensitive payload", str(warnings.output))
