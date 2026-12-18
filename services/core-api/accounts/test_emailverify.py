from unittest.mock import patch

from django.core import mail, signing
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .emailverify import MAX_REQUESTS_PER_HOUR, SALT, make_token
from .emails import send_for
from .models import Notification, User


class EmailVerification(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("ev", email="ev@example.com", password="x" * 12)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def test_link_is_mailed_and_confirms_without_signing_in(self):
        r = self.c.post("/api/v1/auth/email/verify-request")
        self.assertEqual((r.status_code, r.json()["sent"]), (200, True))
        self.assertEqual(mail.outbox[0].to, ["ev@example.com"])
        token = mail.outbox[0].body.split("token=")[1].split()[0]
        r = APIClient().post("/api/v1/auth/email/verify", {"token": token}, format="json")  # anonymous client
        self.assertEqual((r.status_code, r.json()["verified"]), (200, True))
        self.u.refresh_from_db()
        self.assertTrue(self.u.email_verified)
        self.assertTrue(self.c.post("/api/v1/auth/email/verify-request").json()["verified"])  # nothing more to send
        self.assertEqual(len(mail.outbox), 1)

    def test_verification_never_claims_delivery_for_console_or_zero_messages(self):
        with patch("accounts.emailverify.send_mail", return_value=0) as send:
            with self.settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
                response = self.c.post("/api/v1/auth/email/verify-request")
                self.assertEqual((response.status_code, response.json()["code"]), (503, "email_unavailable"))
                send.assert_not_called()
            self.assertEqual(self.c.post("/api/v1/auth/email/verify-request").json()["code"], "send_failed")

    def test_bad_expired_and_stale_tokens_are_refused(self):
        anon = APIClient()
        self.assertEqual(anon.post("/api/v1/auth/email/verify", {"token": "junk"}, format="json").json()["code"], "bad_token")
        self.assertEqual(anon.post("/api/v1/auth/email/verify", {}, format="json").status_code, 400)
        old = make_token(self.u)
        User.objects.filter(pk=self.u.pk).update(email="new@example.com")  # address changed after the link was sent
        self.assertEqual(anon.post("/api/v1/auth/email/verify", {"token": old}, format="json").status_code, 400)
        expired = signing.dumps({"u": self.u.pk, "e": "new@example.com"}, salt=SALT)
        with self.settings(), __import__("unittest").mock.patch("accounts.emailverify.MAX_AGE", -1):
            self.assertEqual(anon.post("/api/v1/auth/email/verify", {"token": expired}, format="json").status_code, 400)
        self.u.refresh_from_db()
        self.assertFalse(self.u.email_verified)

    def test_request_limits_and_no_email(self):
        for _ in range(MAX_REQUESTS_PER_HOUR):
            self.assertEqual(self.c.post("/api/v1/auth/email/verify-request").status_code, 200)
        self.assertEqual(self.c.post("/api/v1/auth/email/verify-request").status_code, 429)
        steam = User.objects.create_user("st", password="x" * 12)
        c = APIClient()
        c.force_authenticate(steam)
        self.assertEqual(c.post("/api/v1/auth/email/verify-request").json()["code"], "no_email")

    def test_notification_emails_wait_for_verification(self):
        User.objects.filter(pk=self.u.pk).update(email_notifications=True)
        self.u.refresh_from_db()
        n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_mirage"}, url="/matches/1")
        self.assertFalse(send_for(self.u, n))
        User.objects.filter(pk=self.u.pk).update(email_verified=True)
        self.u.refresh_from_db()
        self.assertTrue(send_for(self.u, n))
