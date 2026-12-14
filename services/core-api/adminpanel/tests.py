from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from unittest import mock

from accounts.models import User
from matches.models import AuditLog, Demo

from . import flags
from .perms import scopes_of

PW = "Chk-pass-12345!"
B = "/api/v1/admin"


def mk(name, **kw):
    return User.objects.create_user(name, email=f"{name}@example.com", password=PW, **kw)


class AdminPanelTests(TestCase):
    def setUp(self):
        cache.clear()
        self.root = mk("root", is_staff=True, is_superuser=True)
        self.ops = mk("ops", is_staff=True, admin_scopes=["overview", "processing"])
        self.mod = mk("mod", is_staff=True, admin_scopes=["users"])
        self.user = mk("player")
        self.c = APIClient()

    def as_(self, u):
        self.c.force_authenticate(u)
        return self.c

    def test_scopes(self):
        self.assertEqual(len(scopes_of(self.root)), 5)
        self.assertEqual(scopes_of(self.ops), ["overview", "processing"])
        self.assertEqual(scopes_of(self.user), [])
        self.assertEqual(scopes_of(mk("plainstaff", is_staff=True)), [])
        self.assertEqual(self.as_(self.ops).get("/api/v1/auth/me").json()["admin_scopes"], ["overview", "processing"])
        self.assertEqual(self.as_(self.user).get("/api/v1/auth/me").json()["admin_scopes"], [])

    def test_each_area_needs_its_own_scope(self):
        self.assertEqual(self.as_(self.ops).get(f"{B}/overview").status_code, 200)
        self.assertEqual(self.as_(self.ops).get(f"{B}/users").status_code, 403)
        self.assertEqual(self.as_(self.ops).get(f"{B}/audit").status_code, 403)
        self.assertEqual(self.as_(self.ops).put(f"{B}/flags", {"key": "uploads", "enabled": False, "reason": "testing it"}, format="json").status_code, 403)
        self.assertEqual(self.as_(self.mod).get(f"{B}/users").status_code, 200)
        self.assertEqual(self.as_(self.mod).get(f"{B}/overview").status_code, 403)
        self.assertEqual(self.as_(self.user).get(f"{B}/overview").status_code, 403)
        self.c.force_authenticate(None)
        self.assertIn(self.c.get(f"{B}/overview").status_code, (401, 403))

    def test_inactive_staff_lose_access(self):
        User.objects.filter(pk=self.ops.pk).update(is_active=False)
        self.ops.refresh_from_db()
        self.assertEqual(scopes_of(self.ops), [])

    def test_overview_numbers(self):
        d = Demo.objects.create(sha256="a" * 64, original_name="x.dem", size_bytes=1000, status=Demo.Status.FAILED)
        d.file.save("x.dem", ContentFile(b"abc"))
        j = self.as_(self.root).get(f"{B}/overview").json()
        self.assertEqual(j["users"]["total"], 4)
        self.assertEqual(j["demos"]["by_status"]["failed"], 1)
        self.assertEqual(j["storage"]["demo_files"], 1)
        d.file.delete(save=False)

    def test_user_search_and_suspend_restore_with_audit(self):
        r = self.as_(self.mod).get(f"{B}/users", {"q": "play"}).json()["results"]
        self.assertEqual([u["username"] for u in r], ["player"])
        Token.objects.create(user=self.user)
        no_reason = self.c.post(f"{B}/users/{self.user.id}/action", {"action": "suspend"}, format="json")
        self.assertEqual(no_reason.status_code, 400)
        ok = self.c.post(f"{B}/users/{self.user.id}/action", {"action": "suspend", "reason": "ban evasion"}, format="json")
        self.assertEqual((ok.status_code, ok.json()["is_active"]), (200, False))
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        self.assertEqual(APIClient().post("/api/v1/auth/login", {"username": "player", "password": PW}, format="json").status_code, 400)
        self.c.post(f"{B}/users/{self.user.id}/action", {"action": "restore", "reason": "appeal accepted"}, format="json")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        log = list(AuditLog.objects.filter(target_user=self.user).values_list("action", "actor__username"))
        self.assertEqual(sorted(log), [("user:restore", "mod"), ("user:suspend", "mod")])
        det = self.c.get(f"{B}/users/{self.user.id}").json()
        self.assertEqual(len(det["audit"]), 2)

    def test_guards_on_staff_and_self(self):
        self.as_(self.mod)
        self.assertEqual(self.c.post(f"{B}/users/{self.mod.id}/action", {"action": "suspend", "reason": "oops myself"}, format="json").status_code, 400)
        self.assertEqual(self.c.post(f"{B}/users/{self.ops.id}/action", {"action": "suspend", "reason": "not allowed"}, format="json").status_code, 403)
        self.assertEqual(self.as_(self.root).post(f"{B}/users/{self.ops.id}/action", {"action": "suspend", "reason": "left the team"}, format="json").status_code, 200)

    def test_grant_pro_and_credits(self):
        self.as_(self.mod)
        r = self.c.post(f"{B}/users/{self.user.id}/action", {"action": "grant_pro", "days": 30, "reason": "contest prize"}, format="json")
        self.assertEqual((r.status_code, r.json()["role"]), (200, "pro"))
        self.assertEqual(self.c.post(f"{B}/users/{self.user.id}/action", {"action": "grant_pro", "days": 99999, "reason": "too many days"}, format="json").status_code, 400)
        r = self.c.post(f"{B}/users/{self.user.id}/action", {"action": "set_credits", "credits": 120, "reason": "refund by hand"}, format="json")
        self.assertEqual(r.json()["credits"], 120)
        self.assertEqual(self.c.post(f"{B}/users/{self.user.id}/action", {"action": "set_credits", "credits": -1, "reason": "negative one"}, format="json").status_code, 400)

    def test_only_superuser_sets_scopes_and_only_on_staff(self):
        body = {"action": "set_scopes", "scopes": ["audit"], "reason": "new moderator"}
        self.assertEqual(self.as_(self.mod).post(f"{B}/users/{self.ops.id}/action", body, format="json").status_code, 403)
        self.assertEqual(self.as_(self.root).post(f"{B}/users/{self.user.id}/action", body, format="json").status_code, 400)  # not staff
        self.assertEqual(self.c.post(f"{B}/users/{self.ops.id}/action", {**body, "scopes": ["nonsense"]}, format="json").status_code, 400)
        self.assertEqual(self.c.post(f"{B}/users/{self.ops.id}/action", body, format="json").status_code, 200)
        self.ops.refresh_from_db()
        self.assertEqual(self.ops.admin_scopes, ["audit"])

    def test_processing_and_reprocess(self):
        d = Demo.objects.create(sha256="b" * 64, original_name="y.dem", size_bytes=10, status=Demo.Status.FAILED, error="boom")
        d.file.save("y.dem", ContentFile(b"abc"))
        gone = Demo.objects.create(sha256="c" * 64, original_name="z.dem", size_bytes=10, status=Demo.Status.FAILED)
        j = self.as_(self.ops).get(f"{B}/processing").json()
        self.assertEqual({x["id"] for x in j["demos"]}, {d.id, gone.id})
        self.assertEqual(self.c.post(f"{B}/demos/{gone.id}/reprocess", {"reason": "retry please"}, format="json").status_code, 400)
        with mock.patch("adminpanel.views.process_demo") as pd:
            r = self.c.post(f"{B}/demos/{d.id}/reprocess", {"reason": "parser fixed"}, format="json")
        self.assertEqual(r.status_code, 200)
        pd.delay.assert_called_once_with(d.id)
        d.refresh_from_db()
        self.assertEqual(d.status, Demo.Status.DOWNLOADED)
        self.assertTrue(AuditLog.objects.filter(action="demo:reprocess").exists())
        d.file.delete(save=False)

    def test_audit_filters(self):
        self.as_(self.mod).post(f"{B}/users/{self.user.id}/action", {"action": "set_credits", "credits": 5, "reason": "tidy up"}, format="json")
        AuditLog.objects.create(actor=self.root, action="review:cleared")
        r = self.as_(self.root).get(f"{B}/audit", {"action": "user:"}).json()["results"]
        self.assertEqual([x["action"] for x in r], ["user:set_credits"])
        self.assertEqual(len(self.c.get(f"{B}/audit", {"actor": "root"}).json()["results"]), 1)

    def test_flags_gate_signup_and_uploads(self):
        self.as_(self.root)
        self.assertEqual({f["key"]: f["enabled"] for f in self.c.get(f"{B}/flags").json()["flags"]}, {"registration": True, "uploads": True})
        self.assertEqual(self.c.put(f"{B}/flags", {"key": "uploads", "enabled": False}, format="json").status_code, 400)  # no reason
        self.assertEqual(self.c.put(f"{B}/flags", {"key": "nope", "enabled": False, "reason": "unknown flag"}, format="json").status_code, 400)
        self.c.put(f"{B}/flags", {"key": "registration", "enabled": False, "reason": "spam wave"}, format="json")
        self.c.put(f"{B}/flags", {"key": "uploads", "enabled": False, "reason": "storage full"}, format="json")
        anon = APIClient()
        r = anon.post("/api/v1/auth/register", {"username": "newbie", "email": "n@example.com", "password": "Strong-pass-9876!"}, format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (403, "registration_paused"))
        up = self.as_(self.user).post("/api/v1/demos/upload", {}, format="multipart")
        self.assertEqual((up.status_code, up.json()["code"]), (503, "uploads_paused"))
        self.as_(self.root).put(f"{B}/flags", {"key": "registration", "enabled": True, "reason": "wave over"}, format="json")
        ok = anon.post("/api/v1/auth/register", {"username": "newbie", "email": "n@example.com", "password": "Strong-pass-9876!"}, format="json")
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(AuditLog.objects.filter(action="flag:set").count(), 3)
