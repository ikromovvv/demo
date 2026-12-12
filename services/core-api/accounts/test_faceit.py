import base64
import hashlib
import urllib.parse
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Demo, Match, PlayerMatchStat

from .models import User

FID = "8d6b4c2e-0000-4000-8000-000000000001"
SID = "76561198000000077"
INFO = {"id": FID, "nickname": "TestPlayer", "email": "p@example.test"}


@override_settings(PUBLIC_API_URL="http://api.test", FRONTEND_URL="http://web.test",
                   FACEIT_CLIENT_ID="cid", FACEIT_CLIENT_SECRET="secret", FACEIT_API_KEY="", FACEIT_REDIRECT_URI="")
class FaceitLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.c = APIClient()

    def start(self, client=None, next_="/matches/3"):
        r = (client or self.c).post("/api/v1/auth/faceit/start", {"next": next_}, format="json")
        self.assertEqual(r.status_code, 200)
        url = urllib.parse.urlparse(r.json()["url"])
        q = dict(urllib.parse.parse_qsl(url.query))
        self.assertEqual(f"{url.scheme}://{url.netloc}", "https://accounts.faceit.com")
        self.assertEqual(q["redirect_uri"], "http://api.test/api/v1/auth/faceit/callback")
        self.assertEqual(q["code_challenge_method"], "S256")
        self.assertNotIn("secret", r.json()["url"])
        return q

    def callback(self, state, **extra):
        return self.c.get("/api/v1/auth/faceit/callback", {"state": state, "code": "auth-code", **extra})

    def redirect_query(self, r):
        self.assertEqual(r.status_code, 302)
        loc = urllib.parse.urlparse(r["Location"])
        self.assertEqual(f"{loc.scheme}://{loc.netloc}{loc.path}", "http://web.test/auth/callback")
        return dict(urllib.parse.parse_qsl(loc.query))

    @mock.patch("accounts.faceit.fetch_steam_id", return_value=SID)
    @mock.patch("accounts.faceit.fetch_userinfo", return_value=INFO)
    @mock.patch("accounts.faceit.exchange_code", return_value="access")
    def test_sign_in_creates_user_with_pkce_and_steam_id(self, exchange, *_):
        q = self.start()
        out = self.redirect_query(self.callback(q["state"]))
        self.assertNotIn("token", out)
        self.assertEqual(out["next"], "/matches/3")
        # the verifier sent to the token endpoint matches the challenge given to FACEIT
        verifier = exchange.call_args.args[1]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, q["code_challenge"])
        r = self.c.post("/api/v1/auth/exchange", {"code": out["code"]}, format="json")
        self.assertEqual(r.status_code, 200)
        me = r.json()["user"]
        self.assertEqual((me["faceit_id"], me["faceit_nickname"], me["steam_id"]), (FID, "TestPlayer", SID))
        self.assertEqual(me["username"], "TestPlayer")
        self.assertFalse(me["has_password"])
        # second sign-in: same account
        q2 = self.start()
        out2 = self.redirect_query(self.callback(q2["state"]))
        r2 = self.c.post("/api/v1/auth/exchange", {"code": out2["code"]}, format="json")
        self.assertEqual(r2.json()["user"]["id"], me["id"])

    @mock.patch("accounts.faceit.fetch_steam_id", return_value=None)
    @mock.patch("accounts.faceit.fetch_userinfo", return_value=INFO)
    @mock.patch("accounts.faceit.exchange_code", return_value="access")
    def test_replayed_callback_rejected(self, *_):
        q = self.start()
        self.assertIn("code", self.redirect_query(self.callback(q["state"])))
        self.assertIn("already used", self.redirect_query(self.callback(q["state"]))["error"])

    @mock.patch("accounts.faceit.fetch_steam_id", return_value=SID)
    @mock.patch("accounts.faceit.fetch_userinfo", return_value=INFO)
    @mock.patch("accounts.faceit.exchange_code", return_value="access")
    def test_link_to_existing_account_claims_matches(self, *_):
        user = User.objects.create_user("alice", "alice@example.test", "a-long-test-password-1")
        demo = Demo.objects.create(sha256="f" * 64, original_name="m.dem", size_bytes=1)
        match = Match.objects.create(demo=demo, map_name="de_dust2", rounds_played=1, rating_formula="hltv_1_0")
        PlayerMatchStat.objects.create(match=match, steamid=SID, name="me", rounds=1, kills=1, deaths=0, assists=0,
                                       headshot_kills=0, damage=0, utility_damage=0, opening_kills=0, opening_deaths=0,
                                       clutch_attempts=0, clutch_wins=0, rating_formula="hltv_1_0")
        authed = APIClient()
        authed.force_authenticate(user)
        out = self.redirect_query(self.callback(self.start(client=authed)["state"]))
        self.assertEqual(out["linked"], "1")
        user.refresh_from_db()
        self.assertEqual((user.faceit_id, user.steam_id), (FID, SID))
        self.assertEqual(PlayerMatchStat.objects.get().user, user)

    @mock.patch("accounts.faceit.fetch_steam_id", return_value=SID)
    @mock.patch("accounts.faceit.fetch_userinfo", return_value=INFO)
    @mock.patch("accounts.faceit.exchange_code", return_value="access")
    def test_no_takeover_by_email_or_steam_id(self, *_):
        # Someone already has that email and that SteamID: FACEIT sign-in makes a NEW account
        # and takes neither.
        other = User.objects.create_user("victim", "p@example.test", "a-long-test-password-1", steam_id=SID)
        out = self.redirect_query(self.callback(self.start()["state"]))
        me = self.c.post("/api/v1/auth/exchange", {"code": out["code"]}, format="json").json()["user"]
        self.assertNotEqual(me["id"], other.id)
        self.assertIsNone(me["email"])
        self.assertIsNone(me["steam_id"])

    @mock.patch("accounts.faceit.fetch_steam_id", return_value=None)
    @mock.patch("accounts.faceit.fetch_userinfo", return_value=INFO)
    @mock.patch("accounts.faceit.exchange_code", return_value="access")
    def test_cannot_link_faceit_owned_by_someone_else(self, *_):
        User.objects.create_user("owner", "o@example.test", "a-long-test-password-1", faceit_id=FID)
        bob = User.objects.create_user("bob", "b@example.test", "a-long-test-password-1")
        authed = APIClient()
        authed.force_authenticate(bob)
        out = self.redirect_query(self.callback(self.start(client=authed)["state"]))
        self.assertIn("already linked", out["error"])

    def test_cancel_tampered_and_wrong_issuer(self):
        q = self.start()
        self.assertIn("cancelled", self.redirect_query(self.c.get("/api/v1/auth/faceit/callback",
                                                                  {"state": q["state"], "error": "access_denied"}))["error"])
        self.assertIn("expired", self.redirect_query(self.callback("tampered"))["error"])
        self.assertIn("provider", self.redirect_query(self.callback(self.start()["state"], iss="https://evil.example"))["error"])

    @override_settings(FACEIT_CLIENT_ID="", FACEIT_CLIENT_SECRET="")
    def test_not_configured(self):
        r = self.c.post("/api/v1/auth/faceit/start", {}, format="json")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["code"], "faceit_not_configured")
