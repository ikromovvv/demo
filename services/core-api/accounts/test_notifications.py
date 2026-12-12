from django.test import TestCase
from rest_framework.test import APIClient

from .models import Notification, User
from .notifications import notify


class NotificationTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("n", email="n@example.com", password="x" * 12)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def test_dedupe_and_user_choice(self):
        self.assertIsNotNone(notify(self.u, "video_ready", dedupe_key="k1", map="de_mirage"))
        self.assertIsNone(notify(self.u, "video_ready", dedupe_key="k1"))  # same event twice -> one notification
        self.assertEqual(Notification.objects.count(), 1)
        self.c.put("/api/v1/auth/notifications/prefs", {"kinds": {"video_ready": False}}, format="json")
        self.assertIsNone(notify(self.u, "video_ready", dedupe_key="k2"))  # switched off
        self.assertIsNotNone(notify(self.u, "analysis_done", dedupe_key="k3"))

    def test_list_and_mark_read(self):
        notify(self.u, "analysis_done", dedupe_key="a", map="de_dust2")
        notify(self.u, "highlight", dedupe_key="b", type="ace")
        r = self.c.get("/api/v1/auth/notifications").json()
        self.assertEqual(r["unread"], 2)
        self.assertEqual(r["results"][0]["kind"], "highlight")  # newest first
        r = self.c.post("/api/v1/auth/notifications", {"read": [r["results"][0]["id"]]}, format="json").json()
        self.assertEqual(r["unread"], 1)
        self.assertEqual(self.c.post("/api/v1/auth/notifications", {"all": True}, format="json").json()["unread"], 0)
        self.assertEqual(self.c.post("/api/v1/auth/notifications", {"read": "x"}, format="json").status_code, 400)

    def test_users_only_see_their_own(self):
        other = User.objects.create_user("o", email="o@example.com", password="x" * 12)
        notify(other, "analysis_done", dedupe_key="z")
        self.assertEqual(self.c.get("/api/v1/auth/notifications").json()["results"], [])

    def test_rejects_unknown_kinds_in_prefs(self):
        self.assertEqual(self.c.put("/api/v1/auth/notifications/prefs", {"kinds": {"spam": True}}, format="json").status_code, 400)
