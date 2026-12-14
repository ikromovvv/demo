import base64
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .management.commands.generate_vapid import make_pair
from .models import Notification, PushSubscription, User
from .notifications import notify
from . import push

EP = "https://updates.push.example.com/send/abc"
KEYS = {"p256dh": "BPk" + "A" * 80, "auth": "authsecret123"}


class _Gone(Exception):
    def __init__(self, code):
        self.response = mock.Mock(status_code=code)


def sub_body(ep=EP):
    return {"endpoint": ep, "keys": KEYS}


@override_settings(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv")
class PushTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("pu", email="pu@example.com", password="x" * 12, language="uz")
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        # example.com style hosts do not resolve offline: accept them as public for these tests
        p = mock.patch("accounts.push.check_url", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def test_config_subscribe_unsubscribe(self):
        self.assertEqual(self.c.get("/api/v1/auth/push/config").json(), {"enabled": True, "public_key": "pub", "devices": 0})
        self.assertEqual(self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json").status_code, 201)
        self.assertEqual(self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json").json()["devices"], 1)  # same browser again
        self.assertEqual(self.c.post("/api/v1/auth/push/unsubscribe", {"endpoint": EP}, format="json").json()["devices"], 0)

    def test_validation_device_limit_and_switched_off(self):
        self.assertEqual(self.c.post("/api/v1/auth/push/subscribe", {"endpoint": EP}, format="json").status_code, 400)
        for i in range(push.MAX_DEVICES):
            self.assertEqual(self.c.post("/api/v1/auth/push/subscribe", sub_body(f"{EP}{i}"), format="json").status_code, 201)
        r = self.c.post("/api/v1/auth/push/subscribe", sub_body(f"{EP}x"), format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "limit"))
        with override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY=""):
            self.assertFalse(self.c.get("/api/v1/auth/push/config").json()["enabled"])
            self.assertEqual(self.c.post("/api/v1/auth/push/subscribe", sub_body("https://x.example/1"), format="json").json()["code"], "push_off")

    def test_bad_endpoints_are_refused_by_the_ssrf_guard(self):
        with mock.patch("accounts.push.check_url", side_effect=ValueError("The address must be a public internet host.")):
            r = self.c.post("/api/v1/auth/push/subscribe", sub_body("https://127.0.0.1/x"), format="json")
        self.assertEqual(r.status_code, 400)

    def test_endpoint_moves_to_the_latest_account(self):
        other = User.objects.create_user("pu2", email="pu2@example.com", password="x" * 12)
        c2 = APIClient()
        c2.force_authenticate(other)
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        c2.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        self.assertEqual((self.u.push_subscriptions.count(), other.push_subscriptions.count()), (0, 1))

    def test_notification_is_pushed_in_the_users_language_with_an_in_app_path(self):
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        with mock.patch("accounts.push._send") as send:
            notify(self.u, "analysis_done", url="/matches/7", map="de_mirage")
        payload = send.call_args.args[1]
        self.assertEqual(payload["url"], "/matches/7")
        self.assertIn("mirage", payload["body"])
        self.assertIn("tahlil", payload["body"])  # uz text

    def test_off_kinds_external_urls_and_no_subscriptions(self):
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        User.objects.filter(pk=self.u.pk).update(notify_off=["highlight"])
        self.u.refresh_from_db()
        with mock.patch("accounts.push._send") as send:
            notify(self.u, "highlight", label="ACE", round=3, map="de_mirage")  # switched off: no notification at all
            self.assertFalse(send.called)
            n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_x"}, url="https://evil.example/")
            push.send_for(self.u, n)
            self.assertEqual(send.call_args.args[1]["url"], "/")  # external links never go into a push
        PushSubscription.objects.all().delete()
        with mock.patch("accounts.push._send") as send:
            notify(self.u, "analysis_done", map="de_x")
            self.assertFalse(send.called)

    def test_dead_subscription_is_removed_and_failures_are_counted(self):
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_x"})
        with mock.patch("accounts.push._send", side_effect=_Gone(500)):
            for _ in range(push.MAX_FAILURES - 1):
                self.assertEqual(push.send_for(self.u, n), 0)
                cache.clear()
            self.assertEqual(PushSubscription.objects.get().failures, push.MAX_FAILURES - 1)
            push.send_for(self.u, n)
        self.assertEqual(PushSubscription.objects.count(), 0)  # too many failures
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        cache.clear()
        with mock.patch("accounts.push._send", side_effect=_Gone(410)):
            push.send_for(self.u, n)
        self.assertEqual(PushSubscription.objects.count(), 0)  # 410 Gone: removed at once

    def test_hourly_cap(self):
        self.c.post("/api/v1/auth/push/subscribe", sub_body(), format="json")
        n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_x"})
        with mock.patch("accounts.push._send") as send:
            for _ in range(push.MAX_PER_HOUR + 5):
                push.send_for(self.u, n)
        self.assertEqual(send.call_count, push.MAX_PER_HOUR)

    def test_requires_sign_in(self):
        self.assertEqual(APIClient().get("/api/v1/auth/push/config").status_code, 401)


class VapidKeys(TestCase):
    def test_generated_pair_is_usable_by_pywebpush_and_matches(self):
        from py_vapid import Vapid

        public, private = make_pair()
        v = Vapid.from_string(private)
        raw = v.public_key.public_bytes(__import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).Encoding.X962,
                                        __import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).PublicFormat.UncompressedPoint)
        self.assertEqual(base64.urlsafe_b64encode(raw).rstrip(b"=").decode(), public)
        self.assertEqual(len(base64.urlsafe_b64decode(public + "==")), 65)

    def test_command_writes_to_file_without_printing_the_private_key(self):
        import io, tempfile, os
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            call_command("generate_vapid", env_file=path, stdout=out)
            text = open(path).read()
            private = [l for l in text.splitlines() if l.startswith("VAPID_PRIVATE_KEY=")][0].split("=", 1)[1]
            self.assertNotIn(private, out.getvalue())
            with self.assertRaises(Exception):
                call_command("generate_vapid", env_file=path, stdout=out)  # never overwrite existing keys
