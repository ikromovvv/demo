import time
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from . import mobile_auth, steam, totp
from .models import LoginSession, User
from .test_login_exchange import INVALID, PROVIDER_EXCHANGE, STEAM_EXCHANGE, exchange


ROOT = "/api/v1/auth"
MOBILE = ROOT + "/mobile"
VERIFIER = "b" * 43
STATE = "a" * 43
CHALLENGE = mobile_auth.challenge_for(VERIFIER)


def query(response):
    return parse_qs(urlsplit(response["Location"]).query)


@override_settings(
    MOBILE_SOCIAL_ENABLED=True,
    PUBLIC_API_URL="https://demo.example.test",
    FACEIT_REDIRECT_URI="", GOOGLE_REDIRECT_URI="", DISCORD_REDIRECT_URI="",
    FACEIT_CLIENT_ID="faceit-client", FACEIT_CLIENT_SECRET="faceit-secret",
    GOOGLE_CLIENT_ID="google-client", GOOGLE_CLIENT_SECRET="google-secret",
    DISCORD_CLIENT_ID="discord-client", DISCORD_CLIENT_SECRET="discord-secret",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "mobile-auth-tests"}},
)
class MobileAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("mobile-auth-user")
        cache.clear()

    def launch(self, provider):
        start = self.client.post(
            MOBILE + "/start", {"provider": provider, "state": STATE, "challenge": CHALLENGE}, content_type="application/json",
        )
        self.assertEqual(start.status_code, 200)
        self.assertEqual(start["Cache-Control"], "no-store")
        ticket = start.json()["ticket"]
        launch = self.client.get(MOBILE + "/launch", {"ticket": ticket})
        self.assertEqual(launch.status_code, 302)
        self.assertEqual(launch["Referrer-Policy"], "no-referrer")
        cookie = launch.cookies[mobile_auth.COOKIE]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(self.client.get(MOBILE + "/launch", {"ticket": ticket}).status_code, 400)
        return query(launch)

    def assert_callback_code(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"].split("?")[0], mobile_auth.CALLBACK)
        self.assertEqual(response["Cache-Control"], "no-store")
        args = query(response)
        self.assertEqual(set(args), {"code", "state"})
        self.assertEqual(args["state"], [STATE])
        return args["code"][0]

    def test_config_and_start_validation(self):
        self.assertEqual(self.client.get(MOBILE + "/providers").json()["providers"], ["steam", "faceit", "google", "discord"])
        with override_settings(GOOGLE_REDIRECT_URI="https://wrong.example.test/callback"):
            self.assertNotIn("google", self.client.get(MOBILE + "/providers").json()["providers"])
        with override_settings(PUBLIC_API_URL="http://demo.example.test"):
            self.assertEqual(self.client.get(MOBILE + "/providers").json(), {"providers": []})
        with override_settings(MOBILE_SOCIAL_ENABLED=False):
            self.assertEqual(self.client.get(MOBILE + "/providers").json(), {"providers": []})
        for data in ({"challenge": "bad"}, {"provider": "custom"}, {"redirect": "https://other.example"}, {"next": "/matches"}):
            response = self.client.post(
                MOBILE + "/start", {"provider": "steam", "state": STATE, "challenge": CHALLENGE, **data},
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 400)

    def test_oauth_callbacks_require_browser_and_route_to_the_same_app(self):
        for provider in ("google", "discord", "faceit"):
            with self.subTest(provider=provider):
                state = self.launch(provider)["state"][0]
                target = ROOT + ("/faceit/callback" if provider == "faceit" else f"/oauth/{provider}/callback")
                module = "faceit" if provider == "faceit" else "oauth"
                params = {"code": "synthetic-provider-code", "state": state}
                with (
                    patch(f"accounts.{module}.exchange_code", return_value="token") as provider_exchange,
                    patch(f"accounts.{module}.fetch_userinfo", return_value={"id": "user"}),
                    patch(f"accounts.{module}.link_or_login", return_value=self.user) as login,
                    patch("accounts.faceit.fetch_steam_id", return_value=None),
                ):
                    denied = APIClient().get(target, params)
                    self.assertEqual(query(denied), {"error": ["failed"], "state": [STATE]})
                    provider_exchange.assert_not_called()
                    response = self.client.get(target, params)
                    code = self.assert_callback_code(response)
                    self.assertEqual(login.call_args.args[1 if provider == "faceit" else 2], None)
                    self.assertEqual(query(self.client.get(target, params))["error"], ["failed"])
                    provider_exchange.assert_called_once()
                self.assertEqual(exchange(PROVIDER_EXCHANGE, code, verifier=VERIFIER).status_code, 200)

    def test_stale_browser_state_does_not_clear_a_new_launch_cookie(self):
        expired = self.launch("google")["state"][0]
        current = self.launch("google")["state"][0]
        target = ROOT + "/oauth/google/callback"
        with (
            patch("accounts.oauth.exchange_code", return_value="token") as exchange_code,
            patch("accounts.oauth.fetch_userinfo", return_value={"id": "user"}),
            patch("accounts.oauth.link_or_login", return_value=self.user),
        ):
            stale = self.client.get(target, {"code": "unused", "state": expired})
            self.assertEqual(query(stale), {"error": ["failed"], "state": [STATE]})
            self.assertNotIn(mobile_auth.COOKIE, stale.cookies)
            exchange_code.assert_not_called()
            current_response = self.client.get(target, {"code": "mock", "state": current})
            self.assert_callback_code(current_response)
            self.assertEqual(current_response.cookies[mobile_auth.COOKIE]["max-age"], 0)

    def steam_params(self):
        return_to = self.launch("steam")["openid.return_to"][0]
        state = parse_qs(urlsplit(return_to).query)["state"][0]
        identity = "https://steamcommunity.com/openid/id/76561199000000001"
        return {
            "state": state,
            "openid.return_to": return_to,
            "openid.mode": "id_res",
            "openid.op_endpoint": steam.STEAM_OPENID,
            "openid.claimed_id": identity,
            "openid.identity": identity,
            "openid.response_nonce": "synthetic-steam-nonce",
            "openid.signed": "op_endpoint,return_to,response_nonce,claimed_id,identity",
        }

    def test_steam_requires_exact_signed_return_to(self):
        valid = self.steam_params()
        wrong = {**valid, "openid.return_to": valid["openid.return_to"] + "&other=1"}
        with patch("accounts.steam.verify_with_steam", return_value=True) as verify:
            denied = self.client.get(ROOT + "/steam/callback", wrong)
            self.assertEqual(query(denied), {"error": ["failed"], "state": [STATE]})
            verify.assert_not_called()

    def test_steam_cannot_mix_signed_state_from_web_and_mobile(self):
        mobile = self.steam_params()
        web = self.client.post(ROOT + "/steam/start", {"next": "/matches"}, content_type="application/json")
        web_return_to = parse_qs(urlsplit(web.json()["url"]).query)["openid.return_to"][0]
        web_state = parse_qs(urlsplit(web_return_to).query)["state"][0]
        with patch("accounts.steam.verify_with_steam", return_value=True) as verify:
            web_redirect = self.client.get(ROOT + "/steam/callback", {**mobile, "state": web_state})
            self.assertNotIn("code", query(web_redirect))
            app_redirect = self.client.get(ROOT + "/steam/callback", {**mobile, "openid.return_to": web_return_to})
            self.assertEqual(query(app_redirect), {"error": ["failed"], "state": [STATE]})
            verify.assert_not_called()

    def test_steam_exchange_requires_binding_and_second_factor_and_is_single_use(self):
        params = self.steam_params()
        secret = totp.new_secret()
        self.user.totp_enabled = True
        self.user.totp_secret = totp.seal(secret)
        self.user.save(update_fields=["totp_enabled", "totp_secret"])
        with (
            patch("accounts.steam.verify_with_steam", return_value=True),
            patch("accounts.steam.link_or_login", return_value=self.user) as login,
        ):
            code = self.assert_callback_code(self.client.get(ROOT + "/steam/callback", params))
            login.assert_called_once_with("76561199000000001", None)
        self.assertIsNone(cache.get(f"login-code:{code}"))
        for path in (PROVIDER_EXCHANGE, STEAM_EXCHANGE):
            self.assertEqual(exchange(path, code).json(), INVALID)
            self.assertEqual(exchange(path, code, verifier="z" * 43).json(), INVALID)
        required = exchange(PROVIDER_EXCHANGE, code, verifier=VERIFIER)
        self.assertEqual(required.json()["code"], "otp_required")
        retry = exchange(STEAM_EXCHANGE, code, verifier=VERIFIER, otp="wrong")
        self.assertEqual(retry.json()["code"], "otp_invalid")
        self.assertFalse(LoginSession.objects.exists())
        otp = totp._code(secret, int(time.time() // totp.STEP))
        response = exchange(STEAM_EXCHANGE, code, verifier=VERIFIER, otp=otp)
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(exchange(PROVIDER_EXCHANGE, code, verifier=VERIFIER).json(), INVALID)

    def test_web_code_rejects_verifier_without_consuming_web_code(self):
        code = steam.issue_login_code(self.user)
        self.assertEqual(exchange(PROVIDER_EXCHANGE, code, verifier=VERIFIER).json(), INVALID)
        self.assertEqual(exchange(STEAM_EXCHANGE, code).status_code, 200)
