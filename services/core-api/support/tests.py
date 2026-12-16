from base64 import b64decode
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Notification, User
from matches.models import AuditLog, Demo, DemoUpload, Match

from .attachments import MAX_FILE_SIZE
from .models import Ticket, TicketAttachment, TicketMessage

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

    def test_private_downloads_and_internal_note_isolation(self):
        screenshot = b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aSs0AAAAASUVORK5CYII="
        )
        upload = SimpleUploadedFile("screenshot.png", screenshot, content_type="image/png")
        result = self.as_(self.u).post(U, {"subject": "Screenshot", "body": "Stuck", "attachments": [upload]}, format="multipart")
        self.assertEqual(result.status_code, 201, result.data)
        detail = result.json()
        tid = detail["id"]
        visible = detail["messages"][0]["attachments"][0]
        self.assertEqual(visible, {"id": str(TicketAttachment.objects.get().pk), "filename": "screenshot.png", "size": len(screenshot)})
        public_path = f"{U}/{tid}/attachments/{visible['id']}"
        owner_download = self.c.get(public_path)
        self.assertEqual(owner_download.status_code, 200)
        self.assertEqual(owner_download.content, screenshot)
        self.assertEqual(owner_download["Content-Type"], "application/octet-stream")
        self.assertEqual(owner_download["Content-Disposition"], 'attachment; filename="screenshot.png"')
        self.assertEqual(owner_download["Cache-Control"], "private, no-store")
        self.assertEqual(owner_download["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.as_(self.other).get(public_path).status_code, 404)
        self.assertEqual(APIClient().get(public_path).status_code, 401)
        self.assertEqual(self.as_(self.u).get(f"{U}/{tid + 1}/attachments/{visible['id']}").status_code, 404)

        secret = b"internal diagnostic"
        note = {"body": "A staff diagnostic", "internal": "true", "attachments": [SimpleUploadedFile("trace.log", secret)]}
        result = self.as_(self.agent).post(f"{S}/{tid}", note, format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        private = result.json()["messages"][-1]["attachments"][0]
        staff_path = f"{S}/{tid}/attachments/{private['id']}"
        self.assertEqual(self.c.get(staff_path).content, secret)
        self.assertEqual(self.c.get(f"{S}/{tid}/attachments/{visible['id']}").content, screenshot)
        self.assertEqual(self.as_(self.blind).get(staff_path).status_code, 403)
        self.assertEqual(self.as_(self.u).get(staff_path).status_code, 403)
        self.assertEqual(self.c.get(f"{U}/{tid}/attachments/{private['id']}").status_code, 404)
        owner_messages = self.c.get(f"{U}/{tid}").json()["messages"]
        self.assertEqual(len(owner_messages), 1)
        self.assertEqual(owner_messages[0]["attachments"], [visible])

        self.u.delete()
        self.assertFalse(TicketAttachment.objects.exists())
        self.assertFalse(Ticket.objects.filter(pk=tid).exists())

    def test_attachment_validation_rejects_entire_write(self):
        def create(files):
            return self.as_(self.u).post(
                U, {"subject": "Bug report", "body": "Steps to reproduce", "attachments": files}, format="multipart",
            )

        examples = (
            [SimpleUploadedFile("page.html", b"<script>")],
            [SimpleUploadedFile("bad.png", b"<svg/>", content_type="image/png")],
            [SimpleUploadedFile("bad.log", b"bad\x00text")],
            [SimpleUploadedFile("big.log", b"x" * (MAX_FILE_SIZE + 1))],
            [SimpleUploadedFile(f"{i}.log", b"message") for i in range(4)],
            [SimpleUploadedFile("valid.log", b"message"), SimpleUploadedFile("empty.log", b"")],
        )
        for files in examples:
            result = create(files)
            self.assertEqual(result.status_code, 400, result.data)
            self.assertFalse(Ticket.objects.exists())
            self.assertFalse(TicketMessage.objects.exists())
            self.assertFalse(TicketAttachment.objects.exists())

    def test_thread_and_account_quotas_and_atomic_rollback(self):
        first, second = self.new().json()["id"], self.new().json()["id"]

        def attach(tid, actor, staff=False):
            path = S if staff else U
            payload = {"body": "A log", "attachments": [SimpleUploadedFile("trace.log", b"data")]}
            return self.as_(actor).post(f"{path}/{tid}", payload, format="multipart")

        with patch("support.attachments.MAX_THREAD_FILES", 1), patch("support.attachments.MAX_UPLOADER_BYTES", 7):
            self.assertEqual(attach(first, self.u).status_code, 200)
            self.assertEqual(attach(first, self.agent, staff=True).status_code, 400)
            self.assertEqual(attach(second, self.u).status_code, 400)
            self.assertEqual(attach(second, self.agent, staff=True).status_code, 200)
        self.assertEqual(TicketAttachment.objects.count(), 2)
        self.assertEqual(TicketMessage.objects.count(), 4)
