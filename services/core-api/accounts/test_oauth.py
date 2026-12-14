import urllib.parse
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from . import oauth
from .models import OAuthIdentity, User

CFG = dict(GOOGLE_CLIENT_ID="gid", GOOGLE_CLIENT_SECRET="gsecret", DISCORD_CLIENT_ID="did", DISCORD_CLIENT_SECRET="dsecret",
           PUBLIC_API_URL="https://app.test", FRONTEND_URL="https://app.test")
PW = "Chk-pass-12345!"


def fake_json(userinfo):
    def f(req, timeout=10):
        return {"access_token": "at"} if req.full_url.endswith(("/token",)) else userinfo
    return f


@override_settings(**CFG)
class OAuthTests(TestCase):
    def setUp(self):
        cache.clear()

    def begin(self, client, provider="google", token=None):
        if token:
            client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        r = client.post(f"/api/v1/auth/oauth/{provider}/start", {"next": "/settings"}, format="json")
        self.assertEqual(r.status_code, 200)
        url = urllib.parse.urlparse(r.json()["url"])
        q = urllib.parse.parse_qs(url.query)
        return q["state"][0], q

    def callback(self, client, state, provider="google", info=None, code="abc"):
        info = info or {"sub": "g-1", "name": "Gina", "email": "gina@example.com", "email_verified": True}
        with mock.patch("accounts.oauth._json", side_effect=fake_json(info)):
            return client.get(f"/api/v1/auth/oauth/{provider}/callback", {"code": code, "state": state})

    def finish(self, resp):
        loc = urllib.parse.urlparse(resp["Location"])
        q = urllib.parse.parse_qs(loc.query)
        self.assertIn("code", q, resp["Location"])
        r = APIClient().post("/api/v1/auth/exchange", {"code": q["code"][0]}, format="json")
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_providers_and_not_configured(self):
        self.assertEqual(APIClient().get("/api/v1/auth/oauth/providers").json(), {"google": True, "discord": True})
        with override_settings(GOOGLE_CLIENT_SECRET=""):
            self.assertEqual(APIClient().get("/api/v1/auth/oauth/providers").json()["google"], False)
            r = APIClient().post("/api/v1/auth/oauth/google/start", {}, format="json")
            self.assertEqual((r.status_code, r.json()["code"]), (503, "oauth_not_configured"))
        self.assertEqual(APIClient().post("/api/v1/auth/oauth/facebook/start", {}, format="json").status_code, 404)

    def test_authorize_url_has_pkce_and_minimal_scopes(self):
        _, q = self.begin(APIClient())
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["scope"], ["openid email profile"])
        self.assertEqual(q["redirect_uri"], ["https://app.test/api/v1/auth/oauth/google/callback"])
        _, d = self.begin(APIClient(), "discord")
        self.assertEqual(d["scope"], ["identify email"])

    def test_sign_up_then_sign_in_again(self):
        c = APIClient()
        state, _ = self.begin(c)
        out = self.finish(self.callback(c, state))
        u = User.objects.get(pk=out["user"]["id"])
        self.assertEqual((u.username, u.email, u.email_verified, u.has_usable_password()), ("Gina", "gina@example.com", True, False))
        self.assertEqual(out["user"]["oauth"], {"google": "Gina"})
        self.assertEqual(self.finish(self.callback(*self._again()))["user"]["id"], u.pk)
        self.assertEqual(User.objects.count(), 1)

    def _again(self):
        c = APIClient()
        state, _ = self.begin(c)
        return c, state

    def test_never_merges_by_email(self):
        existing = User.objects.create_user("owner", email="gina@example.com", password=PW)
        c = APIClient()
        out = self.finish(self.callback(c, self.begin(c)[0]))
        self.assertNotEqual(out["user"]["id"], existing.pk)
        self.assertIsNone(out["user"]["email"])  # the address belongs to someone else
        self.assertEqual(User.objects.count(), 2)

    def test_unverified_email_is_ignored(self):
        c = APIClient()
        info = {"sub": "g-9", "name": "Nova", "email": "nova@example.com", "email_verified": False}
        out = self.finish(self.callback(c, self.begin(c)[0], info=info))
        self.assertIsNone(out["user"]["email"])

    def test_discord_fields(self):
        c = APIClient()
        info = {"id": "555", "username": "bolt", "global_name": "Bolt", "email": "b@example.com", "verified": True}
        out = self.finish(self.callback(c, self.begin(c, "discord")[0], "discord", info))
        self.assertEqual((out["user"]["username"], out["user"]["oauth"]), ("Bolt", {"discord": "Bolt"}))

    def test_link_to_signed_in_account_and_conflicts(self):
        me = User.objects.create_user("me", email="me@example.com", password=PW)
        tok = APIClient().post("/api/v1/auth/login", {"username": "me", "password": PW}, format="json").json()["token"]
        c = APIClient()
        self.finish(self.callback(c, self.begin(c, token=tok)[0]))
        self.assertTrue(OAuthIdentity.objects.filter(user=me, provider="google", subject="g-1").exists())
        # another account cannot take the same Google account
        other = User.objects.create_user("other", password=PW)
        tok2 = APIClient().post("/api/v1/auth/login", {"username": "other", "password": PW}, format="json").json()["token"]
        c2 = APIClient()
        r = self.callback(c2, self.begin(c2, token=tok2)[0])
        self.assertIn("already+linked", r["Location"])
        # and `me` cannot link a second, different Google account
        c3 = APIClient()
        r = self.callback(c3, self.begin(c3, token=tok)[0], info={"sub": "g-2", "name": "Other"})
        self.assertIn("different+Google", r["Location"])

    def test_cookie_binding_blocks_login_csrf(self):
        a = APIClient()
        state, _ = self.begin(a)  # the attacker started the flow in their browser
        victim = APIClient()  # the victim's browser has no cookie
        r = self.callback(victim, state)
        self.assertIn("not+started+in+this+browser", r["Location"])
        self.assertEqual(User.objects.count(), 0)

    def test_replay_and_forged_state(self):
        c = APIClient()
        state, _ = self.begin(c)
        self.finish(self.callback(c, state))
        replay = self.callback(c, state)["Location"]  # cookie and verifier are both spent
        self.assertIn("error=", replay)
        self.assertNotIn("code=", replay)
        self.assertIn("expired", self.callback(c, "forged")["Location"])

    def test_state_for_another_provider_is_refused(self):
        c = APIClient()
        state, _ = self.begin(c, "google")
        self.assertIn("Unexpected", self.callback(c, state, "discord")["Location"])

    def test_provider_error_and_suspended_user(self):
        c = APIClient()
        state, _ = self.begin(c)
        r = c.get("/api/v1/auth/oauth/google/callback", {"error": "access_denied", "state": state})
        self.assertIn("cancelled", r["Location"])
        c = APIClient()
        self.finish(self.callback(c, self.begin(c)[0]))
        User.objects.update(is_active=False)
        c = APIClient()
        self.assertIn("suspended", self.callback(c, self.begin(c)[0])["Location"])

    def test_unlink_needs_another_way_in(self):
        c = APIClient()
        out = self.finish(self.callback(c, self.begin(c)[0]))
        api = APIClient(HTTP_AUTHORIZATION=f"Token {out['token']}")
        r = api.post("/api/v1/auth/oauth/google/unlink")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "last_method"))
        u = User.objects.get(pk=out["user"]["id"])
        u.set_password(PW)
        u.save()
        self.assertEqual(api.post("/api/v1/auth/oauth/google/unlink").status_code, 200)
        self.assertFalse(OAuthIdentity.objects.exists())

    def test_provider_counts_as_a_way_in_for_steam_unlink(self):
        u = User.objects.create_user("st", steam_id="76561198000000001")
        u.set_unusable_password()
        u.save()
        api = APIClient()
        api.force_authenticate(u)
        self.assertEqual(api.post("/api/v1/auth/steam/unlink").status_code, 400)
        OAuthIdentity.objects.create(user=u, provider="google", subject="g-7")
        self.assertEqual(api.post("/api/v1/auth/steam/unlink").status_code, 200)
