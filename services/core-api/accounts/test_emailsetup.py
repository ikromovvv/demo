from datetime import timedelta
from hashlib import sha256
import re
import secrets
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .emailsetup import CODE_LIFETIME, MAX_ATTEMPTS, MAX_SENDS, RESEND_DELAY, SEND_WINDOW
from .models import EmailSetupChallenge, LoginSession, User

REQUEST = "/api/v1/auth/email/setup/request"
CONFIRM = "/api/v1/auth/email/setup/confirm"
PASSWORD = "/api/v1/auth/password/setup"
ME = "/api/v1/auth/me"
EMAIL = "example-owner@example.test"
STRONG = "Task-Box-4542!Again"


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EmailSetupTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user("provider-user")
        self.client = self.session(self.owner)

    def session(self, user):
        raw = secrets.token_urlsafe(32)
        LoginSession.objects.create(user=user, key_hash=sha256(raw.encode()).hexdigest(), last_seen=timezone.now())
        return APIClient(HTTP_AUTHORIZATION=f"Token {raw}")

    def send(self, email=EMAIL, client=None):
        return (client or self.client).post(REQUEST, {"email": email}, format="json")

    def confirm(self, code, client=None):
        return (client or self.client).post(CONFIRM, {"code": code}, format="json")

    def password(self, password=STRONG, client=None):
        return (client or self.client).post(PASSWORD, {"password": password}, format="json")

    def code(self):
        return re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()

    def test_disabled_delivery_never_creates_or_logs_a_code(self):
        for backend in ("console", "filebased", "dummy", "smtp"):
            with self.subTest(backend=backend), override_settings(
                EMAIL_BACKEND=f"django.core.mail.backends.{backend}.EmailBackend", EMAIL_HOST="",
            ), patch("accounts.emailsetup.send_mail") as send:
                response = self.send()
                self.assertEqual((response.status_code, response.json()["code"]), (503, "email_unavailable"))
                send.assert_not_called()
                self.assertFalse(EmailSetupChallenge.objects.exists())

    def test_code_attaches_email_then_enables_password_and_rotates_sessions(self):
        other_session = self.session(self.owner)
        self.assertEqual(self.password().json()["code"], "email_setup_required")
        response = self.send(EMAIL.upper())
        self.assertEqual((response.status_code, response.json()["retry_after"]), (200, 60))
        self.assertEqual(mail.outbox[0].to, [EMAIL])
        self.owner.refresh_from_db()
        self.assertFalse(self.owner.email)
        self.assertFalse(self.owner.has_usable_password())
        self.assertNotEqual(EmailSetupChallenge.objects.get().code_hash, self.code())
        self.assertEqual(self.confirm(self.code(), other_session).json()["code"], "code_expired")

        confirmed = self.confirm(self.code())
        self.assertTrue(confirmed.json()["user"]["email_verified"])
        self.assertTrue(confirmed.json()["password_setup"])
        self.assertEqual(self.confirm(self.code()).json()["code"], "code_expired")
        self.assertEqual(self.password(client=other_session).json()["code"], "email_setup_required")
        self.assertEqual(self.password("weak").status_code, 400)

        setup = self.password()
        self.assertEqual(setup.status_code, 200, setup.json())
        self.assertTrue(setup.json()["user"]["has_password"])
        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertEqual(other_session.get(ME).status_code, 401)
        fresh = APIClient(HTTP_AUTHORIZATION=f"Token {setup.json()['token']}")
        self.assertEqual(fresh.get(ME).status_code, 200)
        self.assertFalse(EmailSetupChallenge.objects.exists())
        self.assertEqual(self.password(client=fresh).json()["code"], "already_has_password")
        self.assertEqual(APIClient().post("/api/v1/auth/login", {"username": self.owner.username, "password": STRONG}, format="json").status_code, 200)

    def test_invalid_duplicate_or_replacement_address_does_not_send_email(self):
        User.objects.create_user("other", email=EMAIL.upper())
        self.assertEqual(self.send("not-an-email").status_code, 400)
        self.assertEqual(self.send().json()["code"], "address_unavailable")
        User.objects.filter(pk=self.owner.pk).update(email="already-set@example.test")
        self.assertEqual(self.send("a-different-address@example.test").json()["code"], "address_unavailable")
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(EmailSetupChallenge.objects.exists())

    def test_code_and_password_authorization_expire(self):
        self.assertEqual(self.send().status_code, 200)
        issued_at = EmailSetupChallenge.objects.get().sent_at
        with patch("accounts.emailsetup.timezone.now", return_value=issued_at + CODE_LIFETIME):
            self.assertEqual(self.confirm(self.code()).json()["code"], "code_expired")
            self.assertEqual(self.send().status_code, 200)
            self.assertEqual(self.confirm(self.code()).status_code, 200)
        with patch("accounts.emailsetup.timezone.now", return_value=issued_at + 2 * CODE_LIFETIME):
            self.assertEqual(self.password().json()["code"], "email_setup_required")

    def test_guessing_is_locked_and_resend_replaces_the_code(self):
        self.assertEqual(self.send().status_code, 200)
        first_code = self.code()
        incorrect = "000001" if first_code == "000000" else "000000"
        for _ in range(MAX_ATTEMPTS):
            self.assertEqual(self.confirm(incorrect).json()["code"], "bad_code")
        locked = self.confirm(first_code)
        self.assertEqual((locked.status_code, locked.json()["code"]), (429, "code_locked"))
        limited = self.send()
        self.assertEqual(limited.status_code, 429)
        self.assertGreater(int(limited["Retry-After"]), 0)
        issued_at = EmailSetupChallenge.objects.get().sent_at
        cache.clear()  # the test advances the database challenge clock past the DRF throttle window
        with patch("accounts.emailsetup.timezone.now", return_value=issued_at + RESEND_DELAY):
            self.assertEqual(self.send().status_code, 200)
            self.assertEqual(self.confirm(first_code).json()["code"], "bad_code")
            self.assertEqual(self.confirm(self.code()).status_code, 200)

    def test_hourly_limit_survives_resends_but_not_a_new_window(self):
        now = timezone.now()
        for index in range(MAX_SENDS):
            with patch("accounts.emailsetup.timezone.now", return_value=now + index * RESEND_DELAY):
                self.assertEqual(self.send().status_code, 200)
        with patch("accounts.emailsetup.timezone.now", return_value=now + MAX_SENDS * RESEND_DELAY):
            self.assertEqual(self.send().status_code, 429)
            self.assertEqual(len(mail.outbox), MAX_SENDS)
        with patch("accounts.emailsetup.timezone.now", return_value=now + SEND_WINDOW):
            self.assertEqual(self.send().status_code, 200)

    def test_verified_provider_email_still_requires_fresh_code_and_mail_failure_is_clean(self):
        User.objects.filter(pk=self.owner.pk).update(email=EMAIL, email_verified=True)
        self.assertEqual(self.password().json()["code"], "email_setup_required")
        with patch("accounts.emailsetup.send_mail", side_effect=RuntimeError("private SMTP details")):
            response = self.send()
        self.assertEqual(response.json()["code"], "send_failed")
        self.assertNotIn(b"private SMTP", response.content)
        self.assertEqual(self.confirm("000000").json()["code"], "code_expired")
        self.assertEqual(self.send().status_code, 429)
        self.assertFalse(EmailSetupChallenge.objects.get().code_hash)
        future = EmailSetupChallenge.objects.get().sent_at + RESEND_DELAY
        with patch("accounts.emailsetup.timezone.now", return_value=future):
            self.assertEqual(self.send().status_code, 200)
            self.assertEqual(self.confirm(self.code()).status_code, 200)
            self.assertEqual(self.password().status_code, 200)

    def test_signed_out_requests_do_not_change_accounts(self):
        for path, body in ((REQUEST, {"email": EMAIL}), (CONFIRM, {"code": "000000"}), (PASSWORD, {"password": STRONG})):
            self.assertEqual(APIClient().post(path, body, format="json").status_code, 401)
        self.assertFalse(EmailSetupChallenge.objects.exists())
