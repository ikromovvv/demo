from datetime import datetime, timedelta, timezone as dtz
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from matches.models import Match
from matches.test_analytics import STEAM, make_match

from . import digest
from .models import User

MON_9 = datetime(2026, 12, 14, 9, 30, tzinfo=dtz.utc)  # a Monday


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", FRONTEND_URL="https://app.example.com")
class DigestTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("dg", email="dg@example.com", password="x" * 12, steam_id=STEAM, email_verified=True, weekly_digest=True)
        self.m = make_match(self.u, "1-dg.dem", (13, 5, 1))
        Match.objects.filter(pk=self.m.pk).update(created_at=MON_9 - timedelta(days=2))

    def test_sends_a_summary_with_links_in_the_app_only(self):
        self.assertEqual(digest.send_due(MON_9), 1)
        msg = mail.outbox[0]
        self.assertIn("1 match", msg.subject)
        self.assertIn(f"https://app.example.com/matches/{self.m.id}", msg.body)
        self.assertIn("/settings#notifications", msg.body)
        self.assertEqual(msg.to, ["dg@example.com"])

    def test_console_does_not_consume_the_weekly_digest(self):
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
            self.assertEqual(digest.send_due(MON_9), 0)
        self.u.refresh_from_db()
        self.assertIsNone(self.u.last_digest_at)
        self.assertEqual(digest.send_due(MON_9), 1)

    def test_only_on_monday_morning_and_only_once_a_week(self):
        self.assertEqual(digest.send_due(MON_9 - timedelta(days=1)), 0)  # Sunday
        self.assertEqual(digest.send_due(MON_9.replace(hour=7)), 0)  # too early
        self.assertEqual(digest.send_due(MON_9), 1)
        self.assertEqual(digest.send_due(MON_9 + timedelta(hours=2)), 0)  # already sent
        self.assertEqual(digest.send_due(MON_9 + timedelta(days=7)), 0)  # a week on, but nothing was played in that week

    def test_uses_the_users_time_zone_and_language(self):
        c = APIClient()
        c.force_authenticate(self.u)
        self.assertEqual(c.patch("/api/v1/auth/me", {"timezone": "Asia/Tashkent", "language": "uz"}, format="json").status_code, 200)
        self.assertEqual(digest.send_due(MON_9.replace(hour=3, minute=30)), 0)  # 08:30 in Tashkent: too early
        self.assertEqual(digest.send_due(MON_9.replace(hour=4, minute=30)), 1)  # 09:30 in Tashkent
        self.assertIn("haftangiz", mail.outbox[0].subject)

    def test_switching_back_to_automatic_schedules_digest_in_utc(self):
        c = APIClient()
        c.force_authenticate(self.u)
        self.assertEqual(c.patch("/api/v1/auth/me", {"timezone": "Asia/Tashkent"}, format="json").status_code, 200)
        self.assertEqual(c.patch("/api/v1/auth/me", {"timezone_auto": True}, format="json").status_code, 200)
        self.assertEqual(digest.send_due(MON_9.replace(hour=4)), 0)
        self.assertEqual(digest.send_due(MON_9), 1)

    def test_report_display_zone_does_not_shift_match_selection_window(self):
        now = MON_9.replace(hour=22) - timedelta(days=1)
        week = now - timedelta(days=7)
        Match.objects.filter(pk=self.m.pk).update(created_at=week)
        self.u.timezone = "Asia/Tashkent"
        self.u.timezone_auto = False
        summary = digest.summary(self.u, now)
        self.assertEqual((summary["from"], summary["to"], summary["n"]), (week, now, 1))
        _, body = digest.render(self.u, summary)
        self.assertIn("(2026-12-07 - 2026-12-14)", body)
        self.assertFalse(digest.due(self.u, now))  # 03:30 Monday locally

        # A stale stored override cannot change automatic mode's UTC email schedule or dates.
        self.u.timezone_auto = True
        _, body = digest.render(self.u, summary)
        self.assertIn("(2026-12-06 - 2026-12-13)", body)
        self.assertFalse(digest.due(self.u, MON_9.replace(hour=4)))

    def test_off_unverified_or_quiet_users_get_nothing(self):
        User.objects.filter(pk=self.u.pk).update(weekly_digest=False)
        self.assertEqual(digest.send_due(MON_9), 0)
        User.objects.filter(pk=self.u.pk).update(weekly_digest=True, email_verified=False)
        self.assertEqual(digest.send_due(MON_9), 0)
        User.objects.filter(pk=self.u.pk).update(email_verified=True)
        Match.objects.filter(pk=self.m.pk).update(created_at=MON_9 - timedelta(days=10))
        self.assertEqual(digest.send_due(MON_9), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_change_against_the_week_before_and_best_match(self):
        s = digest.summary(self.u, MON_9)
        self.assertEqual((s["n"], s["delta"]), (1, None))
        m2 = make_match(self.u, "2-dg.dem", (13, 2, 1))
        Match.objects.filter(pk=m2.pk).update(created_at=MON_9 - timedelta(days=9))
        s = digest.summary(self.u, MON_9)
        self.assertIsNotNone(s["delta"])
        self.assertEqual(s["best"]["match"], self.m.id)

    def test_setting_needs_a_verified_address(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=False, weekly_digest=False)
        c = APIClient()
        c.force_authenticate(User.objects.get(pk=self.u.pk))
        self.assertEqual(c.patch("/api/v1/auth/me", {"weekly_digest": True}, format="json").status_code, 400)
        User.objects.filter(pk=self.u.pk).update(email_verified=True)
        c.force_authenticate(User.objects.get(pk=self.u.pk))
        self.assertTrue(c.patch("/api/v1/auth/me", {"weekly_digest": True}, format="json").json()["weekly_digest"])
