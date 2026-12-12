from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Device, DeviceCode, User


def post(c, path, body=None, **kw):
    return c.post(f"/api/v1/auth/{path}", body or {}, format="json", **kw)


class DeviceFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("d", email="d@example.com", password="x" * 12)
        self.web = APIClient()
        self.web.force_authenticate(self.user)
        self.agent = APIClient()

    def start(self):
        r = post(self.agent, "device/code", {"name": "PC", "os": "windows", "version": "1.0"}).json()
        self.assertRegex(r["user_code"], r"^[A-Z0-9]{4}-[A-Z0-9]{4}$")
        return r

    def authorize(self):
        r = self.start()
        self.assertEqual(post(self.web, "device/approve", {"code": r["user_code"].lower().replace("-", " ")}).status_code, 200)
        DeviceCode.objects.update(last_polled_at=None)
        return post(self.agent, "device/token", {"device_code": r["device_code"]}).json()

    def test_pending_then_tokens_then_single_use(self):
        r = self.start()
        self.assertEqual(post(self.agent, "device/token", {"device_code": r["device_code"]}).json()["error"], "authorization_pending")
        DeviceCode.objects.update(last_polled_at=None)
        post(self.web, "device/approve", {"code": r["user_code"]})
        DeviceCode.objects.update(last_polled_at=None)
        t = post(self.agent, "device/token", {"device_code": r["device_code"]}).json()
        self.assertTrue(t["access_token"] and t["refresh_token"])
        self.assertEqual(post(self.agent, "device/token", {"device_code": r["device_code"]}).json()["error"], "expired_token")  # one use
        self.assertEqual(Device.objects.get().user, self.user)

    def test_polling_too_fast_is_told_to_slow_down(self):
        r = self.start()
        post(self.agent, "device/token", {"device_code": r["device_code"]})
        self.assertEqual(post(self.agent, "device/token", {"device_code": r["device_code"]}).json()["error"], "slow_down")

    def test_codes_expire_and_bad_codes_are_rejected(self):
        r = self.start()
        DeviceCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(post(self.web, "device/approve", {"code": r["user_code"]}).status_code, 400)
        self.assertEqual(post(self.web, "device/approve", {"code": "NOPE"}).status_code, 400)
        self.assertEqual(post(self.agent, "device/token", {"device_code": "x"}).json()["error"], "expired_token")
        self.assertEqual(post(self.agent, "device/approve", {"code": r["user_code"]}).status_code, 401)  # must be signed in

    def test_refresh_rotates_and_reuse_revokes_the_device(self):
        t = self.authorize()
        new = post(self.agent, "device/refresh", {"refresh_token": t["refresh_token"]}).json()
        self.assertNotEqual(new["refresh_token"], t["refresh_token"])
        self.assertEqual(post(self.agent, "device/refresh", {"refresh_token": t["refresh_token"]}).status_code, 400)  # replay
        self.assertIsNotNone(Device.objects.get().revoked_at)  # ... which cut the device off
        self.assertEqual(post(self.agent, "device/refresh", {"refresh_token": new["refresh_token"]}).status_code, 400)

    def test_access_token_works_expires_and_can_be_revoked(self):
        t = self.authorize()
        auth = {"HTTP_AUTHORIZATION": f"Device {t['access_token']}"}
        self.assertEqual(post(self.agent, "device/code").status_code, 200)  # sanity
        hb = lambda: self.agent.post("/api/v1/render/heartbeat", {"version": "2.0", "state": "idle", "cpu": 12}, format="json", **auth)
        self.assertEqual(hb().status_code, 200)
        d = Device.objects.get()
        self.assertEqual((d.version, d.health["state"]), ("2.0", "idle"))
        self.assertIsNotNone(d.last_seen)
        Device.objects.update(access_expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(hb().status_code, 403)  # expired access token
        Device.objects.update(access_expires=timezone.now() + timedelta(hours=1))
        self.assertEqual(self.web.delete(f"/api/v1/auth/devices/{d.id}").status_code, 204)
        self.assertEqual(hb().status_code, 403)  # revoked
        self.assertEqual(self.web.get("/api/v1/auth/devices").json()["results"], [])

    def test_device_only_sees_its_owners_jobs_and_others_cannot_revoke(self):
        other = User.objects.create_user("o", email="o@example.com", password="x" * 12)
        t = self.authorize()
        auth = {"HTTP_AUTHORIZATION": f"Device {t['access_token']}"}
        self.assertEqual(self.agent.post("/api/v1/render/claim", {}, format="json", **auth).json(), {"job": None})
        d = Device.objects.get()
        stranger = APIClient()
        stranger.force_authenticate(other)
        self.assertEqual(stranger.delete(f"/api/v1/auth/devices/{d.id}").status_code, 404)
        self.assertEqual(self.agent.post("/api/v1/render/heartbeat", {}, format="json").status_code, 403)  # no credentials
