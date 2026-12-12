import urllib.parse
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Demo, Match, PlayerMatchStat

from .models import User
from .steam import STEAM_OPENID

SID = "76561198000000042"


@override_settings(PUBLIC_API_URL="http://api.test", FRONTEND_URL="http://web.test")
class SteamLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.c = APIClient()

    def start(self, client=None, next_="/matches/7"):
        r = (client or self.c).post("/api/v1/auth/steam/start", {"next": next_}, format="json")
        self.assertEqual(r.status_code, 200)
        url = urllib.parse.urlparse(r.json()["url"])
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", STEAM_OPENID)
        q = dict(urllib.parse.parse_qsl(url.query))
        self.assertEqual(q["openid.realm"], "http://api.test/")
        return q["openid.return_to"]

    def steam_reply(self, return_to, sid=SID, nonce="2026-12-11T10:00:00Zabc", **over):
        params = {
            "openid.ns": "http://specs.openid.net/auth/2.0",
            "openid.mode": "id_res",
            "openid.op_endpoint": STEAM_OPENID,
            "openid.claimed_id": f"https://steamcommunity.com/openid/id/{sid}",
            "openid.identity": f"https://steamcommunity.com/openid/id/{sid}",
            "openid.return_to": return_to,
            "openid.response_nonce": nonce,
            "openid.assoc_handle": "1234567890",
            "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle",
            "openid.sig": "fake",
            **over,
        }
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(return_to).query))["state"]
        return self.c.get("/api/v1/auth/steam/callback", {"state": state, **params})

    def redirect_query(self, r):
        self.assertEqual(r.status_code, 302)
        loc = urllib.parse.urlparse(r["Location"])
        self.assertEqual(f"{loc.scheme}://{loc.netloc}{loc.path}", "http://web.test/auth/callback")
        return dict(urllib.parse.parse_qsl(loc.query))

    @mock.patch("accounts.steam.verify_with_steam", return_value=True)
    def test_new_steam_user_signs_in_with_one_time_code(self, _):
        q = self.redirect_query(self.steam_reply(self.start()))
        self.assertIn("code", q)
        self.assertNotIn("token", q)  # token never in a URL
        self.assertEqual(q["next"], "/matches/7")
        r = self.c.post("/api/v1/auth/steam/exchange", {"code": q["code"]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["user"]["steam_id"], SID)
        self.assertFalse(r.json()["user"]["has_password"])
        # code is single use
        self.assertEqual(self.c.post("/api/v1/auth/steam/exchange", {"code": q["code"]}, format="json").status_code, 400)
        # second sign-in reuses the same account
        q2 = self.redirect_query(self.steam_reply(self.start(), nonce="n2"))
        r2 = self.c.post("/api/v1/auth/steam/exchange", {"code": q2["code"]}, format="json")
        self.assertEqual(r2.json()["user"]["id"], r.json()["user"]["id"])
        self.assertEqual(User.objects.filter(steam_id=SID).count(), 1)

    @mock.patch("accounts.steam.verify_with_steam", return_value=True)
    def test_link_to_existing_account_and_claim_past_matches(self, _):
        user = User.objects.create_user("alice", "alice@example.test", "a-long-test-password-1")
        demo = Demo.objects.create(sha256="x" * 64, original_name="m.dem", size_bytes=1)
        match = Match.objects.create(demo=demo, map_name="de_dust2", rounds_played=1, rating_formula="hltv_1_0")
        PlayerMatchStat.objects.create(match=match, steamid=SID, name="me", rounds=1, kills=1, deaths=0, assists=0,
                                       headshot_kills=0, damage=0, utility_damage=0, opening_kills=0, opening_deaths=0,
                                       clutch_attempts=0, clutch_wins=0, rating_formula="hltv_1_0")
        authed = APIClient()
        authed.force_authenticate(user)
        q = self.redirect_query(self.steam_reply(self.start(client=authed)))
        self.assertEqual(q["linked"], "1")
        user.refresh_from_db()
        self.assertEqual(user.steam_id, SID)
        self.assertEqual(PlayerMatchStat.objects.get().user, user)  # "YOU" now works on old matches

    @mock.patch("accounts.steam.verify_with_steam", return_value=True)
    def test_cannot_link_a_steam_id_owned_by_someone_else(self, _):
        User.objects.create_user("owner", "o@example.test", "a-long-test-password-1", steam_id=SID)
        bob = User.objects.create_user("bob", "b@example.test", "a-long-test-password-1")
        authed = APIClient()
        authed.force_authenticate(bob)
        q = self.redirect_query(self.steam_reply(self.start(client=authed)))
        self.assertIn("already linked", q["error"])
        bob.refresh_from_db()
        self.assertIsNone(bob.steam_id)

    @mock.patch("accounts.steam.verify_with_steam", return_value=False)
    def test_rejected_when_steam_does_not_confirm(self, _):
        q = self.redirect_query(self.steam_reply(self.start()))
        self.assertIn("error", q)
        self.assertFalse(User.objects.exists())

    @mock.patch("accounts.steam.verify_with_steam", return_value=True)
    def test_forged_or_replayed_responses_rejected(self, verify):
        rt = self.start()
        bad = [
            {"openid.op_endpoint": "https://evil.example/openid/login"},
            {"openid.claimed_id": "https://evil.example/openid/id/76561198000000042"},
            {"openid.identity": "https://steamcommunity.com/openid/id/76561198000000043"},
            {"openid.return_to": "http://evil.example/callback?state=x"},
            {"openid.mode": "cancel"},
        ]
        for i, over in enumerate(bad):
            q = self.redirect_query(self.steam_reply(rt, nonce=f"n{i}", **over))
            self.assertIn("error", q, over)
        verify.assert_not_called()  # local checks fail before calling Steam
        self.assertIn("code", self.redirect_query(self.steam_reply(rt, nonce="fresh")))
        self.assertIn("already used", self.redirect_query(self.steam_reply(rt, nonce="fresh"))["error"])

    def test_tampered_state_and_open_redirect(self):
        r = self.c.get("/api/v1/auth/steam/callback", {"state": "tampered"})
        self.assertIn("expired", self.redirect_query(r)["error"])
        r = self.c.post("/api/v1/auth/steam/start", {"next": "//evil.example"}, format="json")
        rt = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(r.json()["url"]).query))["openid.return_to"]
        with mock.patch("accounts.steam.verify_with_steam", return_value=True):
            self.assertEqual(self.redirect_query(self.steam_reply(rt))["next"], "/matches")

    def test_steam_only_user_cannot_unlink(self):
        u = User(username="s", steam_id=SID)
        u.set_unusable_password()
        u.save()
        c = APIClient()
        c.force_authenticate(u)
        self.assertEqual(c.post("/api/v1/auth/steam/unlink").status_code, 400)
