import time
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from . import totp
from .models import RecoveryCode, User
from .security import make_reset_token

PW = "Old-pass-12345!"
NEW = "Brand-new-pass-678!"


class TotpTests(TestCase):
    def test_rfc6238_vector(self):
        # RFC 6238 appendix B, SHA-1, secret "12345678901234567890", T=59 -> 94287082 (8 digits); our 6-digit tail is 287082
        import base64
        secret = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(totp._code(secret, 59 // 30), "287082")

    def test_window_and_replay(self):
        s = totp.new_secret()
        now = 1_700_000_000
        code = totp._code(s, now // 30)
        step = totp.verify(s, code, now=now)
        self.assertEqual(step, now // 30)
        self.assertIsNone(totp.verify(s, code, now=now, after_step=step))  # same step twice
        self.assertIsNotNone(totp.verify(s, code, now=now + 30))  # a step late still fine
        self.assertIsNone(totp.verify(s, code, now=now + 120))  # too old
        self.assertIsNone(totp.verify(s, "12345", now=now))

    def test_seal_roundtrip(self):
        s = totp.new_secret()
        self.assertNotEqual(totp.seal(s), s)
        self.assertEqual(totp.unseal(totp.seal(s)), s)
        self.assertIsNone(totp.unseal("garbage"))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", FRONTEND_URL="http://web.test")
class ResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("rita", email="rita@example.com", password=PW)
        self.c = APIClient()

    def test_forgot_sends_link_only_for_known_address_but_answers_the_same(self):
        r1 = self.c.post("/api/v1/auth/password/forgot", {"email": "rita@example.com"}, format="json")
        r2 = self.c.post("/api/v1/auth/password/forgot", {"email": "nobody@example.com"}, format="json")
        self.assertEqual((r1.status_code, r1.json()), (200, {"sent": True}))
        self.assertEqual((r2.status_code, r2.json()), (200, {"sent": True}))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("http://web.test/reset-password?token=", mail.outbox[0].body)

    def test_forgot_is_capped_per_address(self):
        for _ in range(6):
            self.c.post("/api/v1/auth/password/forgot", {"email": "rita@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 3)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_forgot_unavailable_is_uniform_and_never_logs_a_reset_link(self):
        with mock.patch("accounts.security.send_mail") as send:
            for email in ("rita@example.com", "nobody@example.com", ""):
                response = self.c.post("/api/v1/auth/password/forgot", {"email": email}, format="json")
                self.assertEqual((response.status_code, response.json()["code"]), (503, "email_unavailable"))
            send.assert_not_called()

    def test_reset_sets_password_ends_sessions_and_token_is_single_use(self):
        Token.objects.create(user=self.u)
        tok = make_reset_token(self.u)
        r = self.c.post("/api/v1/auth/password/reset", {"token": tok, "password": NEW}, format="json")
        self.assertEqual(r.status_code, 200)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password(NEW))
        self.assertTrue(self.u.email_verified)
        self.assertFalse(Token.objects.filter(user=self.u).exists())
        again = self.c.post("/api/v1/auth/password/reset", {"token": tok, "password": "Another-pass-999!"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["code"], "bad_token")

    def test_reset_rejects_weak_password_expired_and_forged_tokens(self):
        tok = make_reset_token(self.u)
        self.assertEqual(self.c.post("/api/v1/auth/password/reset", {"token": tok, "password": "short"}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/password/reset", {"token": "forged", "password": NEW}, format="json").status_code, 400)
        with mock.patch("django.core.signing.time.time", return_value=time.time() + 7200):
            r = self.c.post("/api/v1/auth/password/reset", {"token": tok, "password": NEW}, format="json")
        self.assertEqual(r.status_code, 400)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password(PW))

    def test_change_password(self):
        self.c.force_authenticate(self.u)
        bad = self.c.post("/api/v1/auth/password/change", {"current": "nope", "password": NEW}, format="json")
        self.assertEqual(bad.status_code, 400)
        ok = self.c.post("/api/v1/auth/password/change", {"current": PW, "password": NEW}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(APIClient(HTTP_AUTHORIZATION="Token " + ok.json()["token"]).get("/api/v1/auth/me").status_code, 200)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password(NEW))


class TwoFactorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("tina", email="tina@example.com", password=PW)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def _enable(self):
        secret = self.c.post("/api/v1/auth/2fa/setup").json()["secret"]
        self.u.refresh_from_db()  # force_authenticate hands the view this same object; real requests reload the user each time
        r = self.c.post("/api/v1/auth/2fa/enable", {"code": totp._code(secret, int(time.time() // 30))}, format="json")
        self.assertEqual(r.status_code, 200)
        self.u.refresh_from_db()
        return secret, r.json()["recovery_codes"]

    def _login(self, otp=None):
        body = {"username": "tina", "password": PW}
        if otp is not None:
            body["otp"] = otp
        return APIClient().post("/api/v1/auth/login", body, format="json")

    def test_setup_does_not_activate_until_confirmed(self):
        s = self.c.post("/api/v1/auth/2fa/setup").json()
        self.assertIn("otpauth://totp/", s["uri"])
        self.assertEqual(self._login().status_code, 200)  # not enabled yet
        bad = self.c.post("/api/v1/auth/2fa/enable", {"code": "000000"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.u.refresh_from_db()
        self.assertFalse(self.u.totp_enabled)
        self.assertNotIn(s["secret"], self.u.totp_secret)  # stored encrypted

    def test_login_requires_code_once_enabled(self):
        secret, codes = self._enable()
        self.assertEqual(len(codes), 8)
        r = self._login()
        self.assertEqual((r.status_code, r.json()["code"]), (400, "otp_required"))
        self.assertEqual(self._login("123456").json()["code"], "otp_invalid")
        # a fresh time step (the enabling step is already burned)
        nxt = totp._code(secret, int(time.time() // 30) + 1)
        with mock.patch("accounts.totp.time.time", return_value=time.time() + 30):
            ok = self._login(nxt)
        self.assertEqual(ok.status_code, 200)
        self.assertIn("token", ok.json())

    def test_a_code_cannot_be_replayed(self):
        secret, _ = self._enable()
        used = totp._code(secret, int(time.time() // 30))  # the step used to enable
        self.assertEqual(self._login(used).json()["code"], "otp_invalid")

    def test_recovery_code_works_once(self):
        _, codes = self._enable()
        self.assertEqual(self._login(codes[0]).status_code, 200)
        self.assertEqual(self._login(codes[0]).status_code, 400)
        self.assertEqual(RecoveryCode.objects.filter(user=self.u, used_at__isnull=False).count(), 1)

    def test_lockout_after_five_wrong_codes(self):
        self._enable()
        for _ in range(5):
            self.assertEqual(self._login("111111").json()["code"], "otp_invalid")
        self.assertEqual(self._login("111111").json()["code"], "otp_locked")

    def test_disable_needs_password_and_code(self):
        secret, codes = self._enable()
        self.assertEqual(self.c.post("/api/v1/auth/2fa/disable", {"password": "wrong", "code": codes[0]}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/2fa/disable", {"password": PW, "code": "000000"}, format="json").status_code, 400)
        ok = self.c.post("/api/v1/auth/2fa/disable", {"password": PW, "code": codes[1]}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.u.refresh_from_db()
        self.assertFalse(self.u.totp_enabled)
        self.assertEqual(self.u.totp_secret, "")
        self.assertEqual(RecoveryCode.objects.filter(user=self.u).count(), 0)
        self.assertEqual(self._login().status_code, 200)

    def test_status_and_me_flag(self):
        self.assertFalse(self.c.get("/api/v1/auth/2fa/status").json()["enabled"])
        self._enable()
        st = self.c.get("/api/v1/auth/2fa/status").json()
        self.assertEqual((st["enabled"], st["recovery_left"]), (True, 8))
        self.assertTrue(self.c.get("/api/v1/auth/me").json()["totp_enabled"])
