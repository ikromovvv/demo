from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import KnownDevice, LoginSession, Notification, User
from .sessions import IDLE_DAYS, describe

PW = "Chk-pass-12345!"
CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
SAFARI_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"


class SessionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("sess", email="sess@example.com", password=PW)

    def login(self, ua=CHROME_WIN):
        r = APIClient().post("/api/v1/auth/login", {"username": "sess", "password": PW}, format="json", HTTP_USER_AGENT=ua)
        self.assertEqual(r.status_code, 200)
        return r.json()["token"]

    def api(self, token, ua=CHROME_WIN):
        return APIClient(HTTP_AUTHORIZATION=f"Token {token}", HTTP_USER_AGENT=ua)

    def test_describe(self):
        self.assertEqual(describe(CHROME_WIN), ("Chrome", "Windows"))
        self.assertEqual(describe(SAFARI_IOS), ("Safari", "iOS"))
        self.assertEqual(describe(""), ("Unknown browser", "Unknown OS"))

    def test_each_login_is_its_own_session_and_token_is_stored_hashed(self):
        t1, t2 = self.login(), self.login(SAFARI_IOS)
        self.assertNotEqual(t1, t2)
        self.assertEqual(LoginSession.objects.filter(user=self.u).count(), 2)
        self.assertFalse(LoginSession.objects.filter(key_hash=t1).exists())
        self.assertEqual(self.api(t1).get("/api/v1/auth/me").status_code, 200)
        self.assertEqual(self.api("nonsense").get("/api/v1/auth/me").status_code, 401)

    def test_list_marks_current(self):
        t1, t2 = self.login(), self.login(SAFARI_IOS)
        rows = self.api(t1).get("/api/v1/auth/sessions").json()["results"]
        self.assertEqual(len(rows), 2)
        cur = [r for r in rows if r["current"]]
        self.assertEqual(len(cur), 1)
        self.assertEqual((cur[0]["browser"], cur[0]["os"]), ("Chrome", "Windows"))
        self.assertTrue(any(r["os"] == "iOS" for r in rows))

    def test_logout_only_ends_this_session(self):
        t1, t2 = self.login(), self.login()
        self.assertEqual(self.api(t1).post("/api/v1/auth/logout").status_code, 204)
        self.assertEqual(self.api(t1).get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(self.api(t2).get("/api/v1/auth/me").status_code, 200)

    def test_revoke_one_and_not_current(self):
        t1, t2 = self.login(), self.login(SAFARI_IOS)
        c = self.api(t1)
        rows = c.get("/api/v1/auth/sessions").json()["results"]
        cur = next(r for r in rows if r["current"])
        other = next(r for r in rows if not r["current"])
        self.assertEqual(c.delete(f"/api/v1/auth/sessions/{cur['id']}").status_code, 400)
        self.assertEqual(c.delete(f"/api/v1/auth/sessions/{other['id']}").status_code, 204)
        self.assertEqual(self.api(t2).get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(c.delete(f"/api/v1/auth/sessions/{other['id']}").status_code, 404)

    def test_cannot_revoke_someone_elses_session(self):
        mine = self.login()
        User.objects.create_user("eve", password=PW)
        t_eve = APIClient().post("/api/v1/auth/login", {"username": "eve", "password": PW}, format="json").json()["token"]
        sid = LoginSession.objects.get(user__username="eve").id
        self.assertEqual(self.api(mine).delete(f"/api/v1/auth/sessions/{sid}").status_code, 404)
        self.assertEqual(self.api(t_eve).get("/api/v1/auth/me").status_code, 200)

    def test_revoke_others(self):
        t1, t2, t3 = self.login(), self.login(), self.login()
        legacy = Token.objects.create(user=self.u)
        r = self.api(t1).post("/api/v1/auth/sessions/revoke-others")
        self.assertEqual(r.json()["ended"], 3)  # two sessions + the legacy token
        self.assertEqual(self.api(t1).get("/api/v1/auth/me").status_code, 200)
        self.assertEqual(self.api(t2).get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(APIClient(HTTP_AUTHORIZATION=f"Token {legacy.key}").get("/api/v1/auth/me").status_code, 401)

    def test_legacy_token_still_works_and_is_listed(self):
        legacy = Token.objects.create(user=self.u)
        c = APIClient(HTTP_AUTHORIZATION=f"Token {legacy.key}")
        rows = c.get("/api/v1/auth/sessions").json()["results"]
        self.assertEqual([(r["legacy"], r["current"]) for r in rows], [(True, True)])
        self.assertEqual(c.delete("/api/v1/auth/sessions/0").status_code, 400)  # it is the one in use
        t = self.login()
        self.assertEqual(self.api(t).delete("/api/v1/auth/sessions/0").status_code, 204)
        self.assertEqual(c.get("/api/v1/auth/me").status_code, 401)

    def test_idle_sessions_expire(self):
        t = self.login()
        LoginSession.objects.update(last_seen=timezone.now() - timezone.timedelta(days=IDLE_DAYS + 1))
        self.assertEqual(self.api(t).get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(LoginSession.objects.count(), 0)

    def test_password_change_and_suspend_end_sessions(self):
        t1, t2 = self.login(), self.login()
        r = self.api(t1).post("/api/v1/auth/password/change", {"current": PW, "password": "Another-pass-4321!"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.api(t2).get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(self.api(r.json()["token"]).get("/api/v1/auth/me").status_code, 200)
        self.assertEqual(LoginSession.objects.filter(user=self.u).count(), 1)

    def test_new_device_alert(self):
        self.login()  # first ever: no alert
        self.login()  # same browser+OS: no alert
        self.assertEqual(Notification.objects.filter(user=self.u, kind="new_login").count(), 0)
        self.login(SAFARI_IOS)
        n = Notification.objects.get(user=self.u, kind="new_login")
        self.assertEqual(n.data["device"], "Safari on iOS")
        self.login(SAFARI_IOS)  # now known
        self.assertEqual(Notification.objects.filter(user=self.u, kind="new_login").count(), 1)
        self.assertEqual(KnownDevice.objects.filter(user=self.u).count(), 2)

    def test_ip_uses_forwarded_hop_only_when_trusted(self):
        from django.test import override_settings
        with override_settings(TRUST_FORWARDED_FOR=True):
            APIClient().post("/api/v1/auth/login", {"username": "sess", "password": PW}, format="json", HTTP_X_FORWARDED_FOR="9.9.9.9, 203.0.113.7")
        self.assertEqual(LoginSession.objects.latest("id").ip, "203.0.113.7")
        APIClient().post("/api/v1/auth/login", {"username": "sess", "password": PW}, format="json", HTTP_X_FORWARDED_FOR="9.9.9.9")
        self.assertEqual(LoginSession.objects.latest("id").ip, "127.0.0.1")
