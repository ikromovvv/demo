from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Notification, User
from matches.models import AuditLog, Demo, DemoUpload, Match

PW = "Chk-pass-12345!"
U = "/api/v1/support/tickets"
S = "/api/v1/admin/support"


def mk(name, **kw):
    return User.objects.create_user(name, email=f"{name}@example.com", password=PW, **kw)


class SupportTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = mk("sam")
        self.other = mk("olga")
        self.agent = mk("agent", is_staff=True, admin_scopes=["support"])
        self.blind = mk("blind", is_staff=True, admin_scopes=["overview"])
        self.c = APIClient()

    def as_(self, u):
        self.c.force_authenticate(u)
        return self.c

    def new(self, user=None, **kw):
        body = {"subject": "Demo stuck", "category": "demo", "body": "It never finishes."}
        body.update(kw)
        return self.as_(user or self.u).post(U, body, format="json")

    def test_create_list_and_isolation(self):
        r = self.new()
        self.assertEqual(r.status_code, 201)
        tid = r.json()["id"]
        self.assertEqual(r.json()["status"], "open")
        self.assertEqual(len(r.json()["messages"]), 1)
        self.assertEqual(len(self.as_(self.u).get(U).json()["results"]), 1)
        self.assertEqual(self.as_(self.other).get(U).json()["results"], [])
        self.assertEqual(self.c.get(f"{U}/{tid}").status_code, 404)
        self.assertEqual(self.c.post(f"{U}/{tid}", {"body": "hi"}, format="json").status_code, 404)

    def test_validation_and_open_cap(self):
        self.assertEqual(self.new(subject="x").status_code, 400)
        self.assertEqual(self.new(category="nope").status_code, 400)
        self.assertEqual(self.new(body="  ").status_code, 400)
        self.assertEqual(self.new(match=999).status_code, 400)
        for _ in range(4):
            self.assertEqual(self.new().status_code, 201)
        self.assertEqual(self.new().status_code, 201)  # 5th is still allowed
        r = self.new()
        self.assertEqual((r.status_code, r.json()["code"]), (400, "too_many_open"))

    def test_match_link_must_be_mine(self):
        d = Demo.objects.create(sha256="e" * 64, original_name="m.dem", size_bytes=1)
        m = Match.objects.create(demo=d, map_name="de_mirage", rounds_played=10)
        self.assertEqual(self.new(match=m.id).status_code, 400)
        DemoUpload.objects.create(user=self.u, demo=d)
        self.assertEqual(self.new(match=m.id).json()["match"], m.id)

    def test_staff_flow_notifies_and_hides_internal_notes(self):
        tid = self.new().json()["id"]
        with self.captureOnCommitCallbacks(execute=True):
            r = self.as_(self.agent).post(f"{S}/{tid}", {"body": "Internal: check parser log", "internal": True}, format="json")
        self.assertEqual(r.json()["status"], "open")  # a note does not answer the user
        self.assertEqual(Notification.objects.filter(user=self.u, kind="ticket_reply").count(), 0)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.c.post(f"{S}/{tid}", {"body": "Fixed, please re-upload."}, format="json")
        j = r.json()
        self.assertEqual((j["status"], j["assignee"]), ("answered", "agent"))
        self.assertEqual(Notification.objects.filter(user=self.u, kind="ticket_reply").count(), 1)
        mine = self.as_(self.u).get(f"{U}/{tid}").json()
        self.assertEqual([m["body"] for m in mine["messages"]], ["It never finishes.", "Fixed, please re-upload."])
        self.assertNotIn("internal", mine["messages"][0])
        staff = self.as_(self.agent).get(f"{S}/{tid}").json()
        self.assertEqual(len(staff["messages"]), 3)

    def test_user_reply_reopens_and_close(self):
        tid = self.new().json()["id"]
        self.as_(self.agent).post(f"{S}/{tid}", {"body": "Try again."}, format="json")
        r = self.as_(self.u).post(f"{U}/{tid}", {"body": "Still broken"}, format="json")
        self.assertEqual(r.json()["status"], "open")
        r = self.c.post(f"{U}/{tid}", {"close": True}, format="json")
        self.assertEqual(r.json()["status"], "closed")
        r = self.c.post(f"{U}/{tid}", {"body": "One more thing"}, format="json")
        self.assertEqual(r.json()["status"], "open")  # replying reopens

    def test_staff_scope_queue_filters_and_audit(self):
        a = self.new().json()["id"]
        b = self.new(self.other, subject="Pro question", category="billing").json()["id"]
        self.assertEqual(self.as_(self.blind).get(S).status_code, 403)
        self.assertEqual(self.as_(self.u).get(S).status_code, 403)
        j = self.as_(self.agent).get(S).json()
        self.assertEqual({t["id"] for t in j["results"]}, {a, b})
        self.assertEqual(j["counts"]["open"], 2)
        self.assertEqual([t["id"] for t in self.c.get(S, {"q": "olga"}).json()["results"]], [b])
        self.c.post(f"{S}/{a}", {"assign": "me"}, format="json")
        self.assertEqual([t["id"] for t in self.c.get(S, {"mine": "1"}).json()["results"]], [a])
        self.c.post(f"{S}/{a}", {"status": "closed"}, format="json")
        self.assertEqual([t["id"] for t in self.c.get(S).json()["results"]], [b])
        self.assertEqual([t["id"] for t in self.c.get(S, {"status": "closed"}).json()["results"]], [a])
        self.assertEqual(sorted(AuditLog.objects.filter(actor=self.agent).values_list("action", flat=True)), ["ticket:assign", "ticket:closed"])

    def test_reply_email_when_user_opted_in(self):
        User.objects.filter(pk=self.u.pk).update(email_notifications=True, email_verified=True)
        tid = self.new().json()["id"]
        with self.captureOnCommitCallbacks(execute=True):
            self.as_(self.agent).post(f"{S}/{tid}", {"body": "On it."}, format="json")
        self.assertTrue(any("Demo stuck" in m.body for m in mail.outbox))
