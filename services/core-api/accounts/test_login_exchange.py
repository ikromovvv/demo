import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, local
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from . import totp
from .models import LoginSession, RecoveryCode, User
from .security import new_recovery_codes
from .steam import issue_login_code

PROVIDER_EXCHANGE = "/api/v1/auth/exchange"
STEAM_EXCHANGE = "/api/v1/auth/steam/exchange"
INVALID = {"detail": "Invalid or expired sign-in code."}


def exchange(path, code, **data):
    return APIClient().post(path, {"code": code, **data}, format="json")


class LoginExchangeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("provider-user")

    def enable_totp(self):
        secret = totp.new_secret()
        self.user.totp_enabled = True
        self.user.totp_secret = totp.seal(secret)
        self.user.save(update_fields=["totp_enabled", "totp_secret"])
        return secret

    def test_missing_and_disabled_users_cannot_redeem_either_alias(self):
        for path in (PROVIDER_EXCHANGE, STEAM_EXCHANGE):
            with self.subTest(path=path):
                inactive_code = issue_login_code(self.user)
                User.objects.filter(pk=self.user.pk).update(is_active=False)
                denied = exchange(path, inactive_code)
                self.assertEqual((denied.status_code, denied.json()), (400, INVALID))
                User.objects.filter(pk=self.user.pk).update(is_active=True)
                self.assertEqual(exchange(path, inactive_code).json(), INVALID)

                missing = User.objects.create_user("removed", email="removed@example.test")
                missing_code = issue_login_code(missing)
                missing.delete()
                denied = exchange(path, missing_code)
                self.assertEqual((denied.status_code, denied.json()), (400, INVALID))
        self.assertFalse(LoginSession.objects.exists())

    def test_no_second_factor_preserves_the_response_and_cross_alias_replay_fails(self):
        code = issue_login_code(self.user)
        response = exchange(STEAM_EXCHANGE, code)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response.json()["user"]["id"], self.user.pk)
        auth = APIClient(HTTP_AUTHORIZATION=f"Token {response.json()['token']}")
        self.assertEqual(auth.get("/api/v1/auth/me").status_code, 200)
        self.assertEqual(exchange(PROVIDER_EXCHANGE, code).json(), INVALID)
        self.assertEqual(LoginSession.objects.filter(user=self.user).count(), 1)

    def test_wrong_and_missing_second_factor_are_retriable_on_either_alias(self):
        secret = self.enable_totp()
        code = issue_login_code(self.user)
        required = exchange(STEAM_EXCHANGE, code)
        wrong = exchange(PROVIDER_EXCHANGE, code, otp="wrong")
        localized = exchange(PROVIDER_EXCHANGE, code, otp="１２３４５６")
        self.assertEqual((required.status_code, required.json()["code"]), (400, "otp_required"))
        self.assertEqual((wrong.status_code, wrong.json()["code"]), (400, "otp_invalid"))
        self.assertEqual((localized.status_code, localized.json()["code"]), (400, "otp_invalid"))
        self.assertFalse(LoginSession.objects.exists())
        otp = totp._code(secret, int(time.time() // 30))
        self.assertEqual(exchange(PROVIDER_EXCHANGE, code, otp=otp).status_code, 200)
        self.assertEqual(exchange(STEAM_EXCHANGE, code).json(), INVALID)

    def test_recovery_codes_are_single_use_and_replay_does_not_burn_another(self):
        self.enable_totp()
        first, second = new_recovery_codes(self.user, n=2)
        code = issue_login_code(self.user)
        self.assertEqual(exchange(PROVIDER_EXCHANGE, code, otp=first).status_code, 200)
        self.assertEqual(exchange(STEAM_EXCHANGE, code, otp=second).json(), INVALID)
        retry = issue_login_code(self.user)
        self.assertEqual(exchange(STEAM_EXCHANGE, retry, otp=first).json()["code"], "otp_invalid")
        self.assertEqual(exchange(STEAM_EXCHANGE, retry, otp=second).status_code, 200)
        self.assertEqual(RecoveryCode.objects.filter(user=self.user, used_at__isnull=False).count(), 2)

    def test_cache_claim_lost_rolls_back_the_recovery_code_and_creates_no_session(self):
        self.enable_totp()
        (recovery,) = new_recovery_codes(self.user, n=1)
        code = issue_login_code(self.user)
        def expire(key):
            cache.delete(key)
            return False

        with patch("accounts.steam.cache", SimpleNamespace(get=cache.get, delete=expire)):
            self.assertEqual(exchange(PROVIDER_EXCHANGE, code, otp=recovery).json(), INVALID)
        self.assertFalse(LoginSession.objects.exists())
        self.assertFalse(RecoveryCode.objects.filter(user=self.user, used_at__isnull=False).exists())
        self.assertEqual(exchange(STEAM_EXCHANGE, issue_login_code(self.user), otp=recovery).status_code, 200)


class ConcurrentLoginExchangeTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_both_aliases_racing_one_code_issue_one_session_and_consume_one_recovery(self):
        cache.clear()
        user = User.objects.create_user("racing", totp_enabled=True)
        recoveries = new_recovery_codes(user, n=2)
        code = issue_login_code(user)
        key = f"login-code:{code}"
        first_read = Barrier(2)
        seen = local()

        def synchronized_get(name, *args, **kwargs):
            value = cache.get(name, *args, **kwargs)
            if name == key and not getattr(seen, "read", False):
                seen.read = True
                first_read.wait(timeout=5)
            return value

        def redeem(path, recovery):
            try:
                return exchange(path, code, otp=recovery)
            finally:
                connections.close_all()

        exchange_cache = SimpleNamespace(get=synchronized_get, delete=lambda name: cache.delete(name))
        with patch("accounts.steam.cache", exchange_cache), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(redeem, path, recovery)
                       for path, recovery in zip((PROVIDER_EXCHANGE, STEAM_EXCHANGE), recoveries)]
            results = [future.result(timeout=10) for future in futures]
        self.assertEqual(sorted(response.status_code for response in results), [200, 400])
        self.assertEqual(next(response.json() for response in results if response.status_code == 400), INVALID)
        self.assertEqual(LoginSession.objects.filter(user=user).count(), 1)
        self.assertEqual(RecoveryCode.objects.filter(user=user, used_at__isnull=False).count(), 1)
