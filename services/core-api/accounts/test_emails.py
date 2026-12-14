from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .emails import MAX_PER_HOUR
from .models import User
from .notifications import notify


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", FRONTEND_URL="https://app.example.com")
class EmailTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("m", email="m@example.com", password="x" * 12)

    def test_off_by_default_so_nothing_is_sent(self):
        notify(self.u, "analysis_done", url="/matches/1", map="de_mirage")
        self.assertEqual(len(mail.outbox), 0)

    def test_opted_in_user_gets_a_localized_email_with_an_in_app_link_only(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=True, email_notifications=True, language="uz")
        self.u.refresh_from_db()
        notify(self.u, "analysis_done", url="/matches/9", dedupe_key="a:9", map="de_mirage")
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["m@example.com"])
        self.assertIn("mirage matchingiz tahlil qilindi", m.subject)
        self.assertIn("https://app.example.com/matches/9", m.body)
        self.assertIn("https://app.example.com/settings#notifications", m.body)
        notify(self.u, "analysis_done", url="/matches/9", dedupe_key="a:9", map="de_mirage")
        self.assertEqual(len(mail.outbox), 1)  # a repeated event is not mailed twice

    def test_event_data_cannot_inject_an_external_link(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=True, email_notifications=True)
        self.u.refresh_from_db()
        notify(self.u, "video_ready", url="https://evil.example/phish", map="de_dust2")
        self.assertNotIn("evil.example", mail.outbox[0].body)

    def test_switched_off_kind_and_missing_address_send_nothing(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=True, email_notifications=True, notify_off=["highlight"])
        self.u.refresh_from_db()
        notify(self.u, "highlight", map="de_mirage", label="ACE", round=3)
        self.assertEqual(len(mail.outbox), 0)
        s = User.objects.create_user("steam", password="x" * 12, email_notifications=True)  # Steam-only account, no email
        notify(s, "analysis_done", map="de_mirage")
        self.assertEqual(len(mail.outbox), 0)

    def test_hourly_cap(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=True, email_notifications=True)
        self.u.refresh_from_db()
        for i in range(MAX_PER_HOUR + 5):
            notify(self.u, "analysis_done", url=f"/matches/{i}", dedupe_key=f"k{i}", map="de_mirage")
        self.assertEqual(len(mail.outbox), MAX_PER_HOUR)

    def test_a_broken_mail_server_never_breaks_the_event(self):
        User.objects.filter(pk=self.u.pk).update(email_verified=True, email_notifications=True)
        self.u.refresh_from_db()
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="127.0.0.1", EMAIL_PORT=1):
            n = notify(self.u, "analysis_done", url="/matches/1", map="de_mirage")
        self.assertIsNotNone(n)  # the in-app notification still exists

    def test_user_can_toggle_it_in_settings_api(self):
        c = APIClient()
        c.force_authenticate(self.u)
        self.assertFalse(c.get("/api/v1/auth/me").json()["email_notifications"])
        self.assertEqual(c.patch("/api/v1/auth/me", {"email_notifications": True}, format="json").status_code, 400)  # unverified address
        User.objects.filter(pk=self.u.pk).update(email_verified=True)
        self.u.refresh_from_db()
        c.force_authenticate(self.u)
        r = c.patch("/api/v1/auth/me", {"email_notifications": True}, format="json")
        self.assertEqual((r.status_code, r.json()["email_notifications"]), (200, True))
