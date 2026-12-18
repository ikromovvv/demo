import hashlib
import hmac
import json
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from .models import User, Webhook, WebhookDelivery
from .webhooks import check_url, deliver, emit, sign

PUBLIC = [(2, 1, 6, "", ("93.184.216.34", 443))]


def resolves_to(ip):
    return mock.patch("accounts.webhooks.socket.getaddrinfo", return_value=[(2, 1, 6, "", (ip, 443))])


class UrlSafetyTests(TestCase):
    def test_only_public_https_hosts(self):
        with resolves_to("93.184.216.34"):
            check_url("https://example.com/hook")
        for bad in ("http://example.com/x", "ftp://example.com", "https://user:pw@example.com/x", "https:///x", "example.com"):
            with resolves_to("93.184.216.34"), self.assertRaises(ValueError, msg=bad):
                check_url(bad)
        for ip in ("127.0.0.1", "10.0.0.5", "192.168.1.9", "169.254.169.254", "172.16.0.1", "::1", "100.64.0.1", "0.0.0.0"):
            with resolves_to(ip), self.assertRaises(ValueError, msg=ip):
                check_url("https://internal.example.com/x")

    def test_a_host_with_any_private_address_is_refused(self):
        with mock.patch("accounts.webhooks.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("10.0.0.1", 443))]):
            with self.assertRaises(ValueError):
                check_url("https://mixed.example.com/x")


class WebhookApiTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("w", email="w@example.com", password="x" * 12)
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        p = resolves_to("93.184.216.34")
        p.start()
        self.addCleanup(p.stop)

    def make(self, events=("match.analyzed",), url="https://example.com/hook"):
        r = self.c.post("/api/v1/auth/webhooks", {"url": url, "events": list(events)}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_create_shows_secret_once_and_validates(self):
        h = self.make()
        self.assertTrue(h["secret"].startswith("whsec_"))
        self.assertNotIn("secret", self.c.get("/api/v1/auth/webhooks").json()["results"][0])
        post = lambda **kw: self.c.post("/api/v1/auth/webhooks", {"url": "https://example.com/x", "events": ["clip.ready"], **kw}, format="json").status_code  # noqa: E731
        self.assertEqual(post(events=[]), 400)
        self.assertEqual(post(events=["ping"]), 400)  # ping is send-only
        self.assertEqual(post(events=["nope"]), 400)
        self.assertEqual(post(url="http://example.com/x"), 400)
        with resolves_to("127.0.0.1"):
            self.assertEqual(post(), 400)
        self.make()
        self.assertEqual(post(), 400)  # Free allows 2
        User.objects.filter(pk=self.u.pk).update(role="pro")
        self.u.refresh_from_db()
        for _ in range(3):
            self.make()
        self.assertEqual(post(), 400)  # Pro allows 5

    def test_delivery_is_signed_and_verifiable(self):
        h = self.make()
        sent = {}

        def fake_post(url, headers, body):
            sent.update(url=url, headers=headers, body=body)
            return 200
        with mock.patch("accounts.webhooks._post", fake_post):
            emit(self.u, "match.analyzed", "match.analyzed:7", {"match_id": 7})
        self.assertEqual(sent["url"], "https://example.com/hook")
        t, v1 = [p.split("=", 1)[1] for p in sent["headers"]["X-DemoLens-Signature"].split(",")]
        expect = hmac.new(h["secret"].encode(), f"{t}.".encode() + sent["body"], hashlib.sha256).hexdigest()
        self.assertTrue(hmac.compare_digest(v1, expect))
        body = json.loads(sent["body"])
        self.assertEqual((body["event"], body["id"], body["data"]), ("match.analyzed", "match.analyzed:7", {"match_id": 7}))
        self.assertEqual(sent["headers"]["X-DemoLens-Event"], "match.analyzed")
        self.assertTrue(WebhookDelivery.objects.get().ok)
        self.assertNotEqual(sign(h["secret"], 1, b"x"), sign("other", 1, b"x"))

    def test_only_subscribed_events_and_never_twice(self):
        self.make(events=["match.analyzed"])
        with mock.patch("accounts.webhooks._post", return_value=200) as p:
            emit(self.u, "clip.ready", "clip.ready:1", {})
            self.assertEqual(p.call_count, 0)
            emit(self.u, "match.analyzed", "match.analyzed:1", {})
            emit(self.u, "match.analyzed", "match.analyzed:1", {})  # a re-parse repeats the event
            self.assertEqual(p.call_count, 1)

    def test_other_users_events_are_not_delivered(self):
        self.make()
        o = User.objects.create_user("o", email="o@example.com", password="x" * 12)
        with mock.patch("accounts.webhooks._post", return_value=200) as p:
            emit(o, "match.analyzed", "match.analyzed:1", {})
        self.assertEqual(p.call_count, 0)

    def test_failures_retry_then_switch_the_hook_off(self):
        h = self.make()
        with mock.patch("accounts.webhooks._post", return_value=500) as p:
            for i in range(10):
                emit(self.u, "match.analyzed", f"match.analyzed:{i}", {})
        self.assertEqual(p.call_count, 40)  # 4 tries per event
        hook = Webhook.objects.get(pk=h["id"])
        self.assertEqual((hook.active, hook.consecutive_failures), (False, 10))
        with mock.patch("accounts.webhooks._post", return_value=200) as p:
            emit(self.u, "match.analyzed", "match.analyzed:99", {})
        self.assertEqual(p.call_count, 0)  # off means off
        self.assertTrue(self.c.post(f"/api/v1/auth/webhooks/{h['id']}").json()["active"])  # owner re-enables
        with mock.patch("accounts.webhooks._post", return_value=200) as p:
            emit(self.u, "match.analyzed", "match.analyzed:100", {})
        self.assertEqual(p.call_count, 1)

    def test_success_resets_the_failure_count(self):
        h = self.make()
        Webhook.objects.filter(pk=h["id"]).update(consecutive_failures=5)
        with mock.patch("accounts.webhooks._post", return_value=204):
            emit(self.u, "match.analyzed", "match.analyzed:1", {})
        self.assertEqual(Webhook.objects.get(pk=h["id"]).consecutive_failures, 0)

    def test_dns_rebinding_is_caught_at_send_time(self):
        self.make()
        with resolves_to("169.254.169.254"), mock.patch("accounts.webhooks._post") as p:
            emit(self.u, "match.analyzed", "match.analyzed:1", {})
        self.assertEqual(p.call_count, 0)
        self.assertIn("public", WebhookDelivery.objects.get().error)

    def test_test_ping_reports_the_result_and_logs_it(self):
        h = self.make()
        with mock.patch("accounts.webhooks._post", return_value=200):
            r = self.c.post(f"/api/v1/auth/webhooks/{h['id']}/test").json()
        self.assertEqual((r["ok"], r["status_code"]), (True, 200))
        d = self.c.get(f"/api/v1/auth/webhooks/{h['id']}/deliveries").json()["results"]
        self.assertEqual((d[0]["event"], d[0]["ok"]), ("ping", True))

    def test_only_the_owner_can_touch_a_hook(self):
        h = self.make()
        o = APIClient()
        o.force_authenticate(User.objects.create_user("o", email="o@example.com", password="x" * 12))
        self.assertEqual(o.delete(f"/api/v1/auth/webhooks/{h['id']}").status_code, 404)
        self.assertEqual(o.post(f"/api/v1/auth/webhooks/{h['id']}/test").status_code, 404)
        self.assertEqual(o.get(f"/api/v1/auth/webhooks/{h['id']}/deliveries").status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/auth/webhooks/{h['id']}").status_code, 204)

    def test_downgrade_checks_event_slots_and_queued_deliveries(self):
        User.objects.filter(pk=self.u.pk).update(role=User.Role.PRO)
        self.u.refresh_from_db()
        disabled, other_event, overflow = self.make(), self.make(events=["clip.ready"]), self.make()
        Webhook.objects.filter(pk=disabled["id"]).update(active=False, consecutive_failures=10)
        with mock.patch("accounts.webhooks.deliver.delay"):
            emit(self.u, "match.analyzed", "queued", {"match_id": 7})
        delivery = WebhookDelivery.objects.get(webhook_id=overflow["id"], event_id="queued")

        User.objects.filter(pk=self.u.pk).update(role=User.Role.USER)
        with mock.patch("accounts.webhooks.deliver.delay") as enqueue, mock.patch("accounts.webhooks._post") as post:
            emit(self.u, "match.analyzed", "new", {})
            enqueue.assert_not_called()
            deliver.run(delivery.pk)
            self.assertEqual(self.c.post(f"/api/v1/auth/webhooks/{overflow['id']}/test").status_code, 403)
            post.assert_not_called()

        listed = {hook["id"]: hook for hook in self.c.get("/api/v1/auth/webhooks").json()["results"]}
        self.assertFalse(listed[disabled["id"]]["suspended"])
        self.assertFalse(listed[other_event["id"]]["suspended"])
        self.assertTrue(listed[overflow["id"]]["suspended"])
        self.assertTrue(listed[overflow["id"]]["active"])
        deliveries = self.c.get(f"/api/v1/auth/webhooks/{overflow['id']}/deliveries").json()["results"]
        self.assertEqual([(d["event"], d["attempts"]) for d in deliveries], [("match.analyzed", 0)])
        delivery.refresh_from_db()
        self.assertEqual(delivery.payload, {"match_id": 7})

        self.assertEqual(self.c.delete(f"/api/v1/auth/webhooks/{disabled['id']}").status_code, 204)
        with mock.patch("accounts.webhooks._post", return_value=200) as post:
            emit(self.u, "match.analyzed", "now eligible", {})
            post.assert_called_once()

    def test_downgraded_hook_cannot_be_enabled_until_it_is_eligible(self):
        User.objects.filter(pk=self.u.pk).update(role=User.Role.PRO)
        self.make()
        self.make()
        hook = self.make()
        Webhook.objects.filter(pk=hook["id"]).update(active=False, consecutive_failures=10)
        path = f"/api/v1/auth/webhooks/{hook['id']}"
        User.objects.filter(pk=self.u.pk).update(role=User.Role.USER)
        self.assertEqual(self.c.post(path).status_code, 403)
        row = Webhook.objects.get(pk=hook["id"])
        self.assertEqual((row.active, row.consecutive_failures), (False, 10))

        User.objects.filter(pk=self.u.pk).update(role=User.Role.PRO)
        response = self.c.post(path)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["active"])
        self.assertFalse(response.json()["suspended"])
        User.objects.filter(pk=self.u.pk).update(role=User.Role.USER)
        self.assertEqual(self.c.delete(path).status_code, 204)
