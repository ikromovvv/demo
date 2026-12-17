from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import close_old_connections, connection, connections
from django.db.models import QuerySet
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Device, DeviceCode, User


DEVICE_SELF = "/api/v1/auth/device/self"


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

    def test_device_self_returns_identity_and_revokes_only_requesting_device(self):
        first, second = self.authorize(), self.authorize()
        other = User.objects.create_user("another", email="another@example.com")
        other_web = APIClient()
        other_web.force_authenticate(other)
        challenge = self.start()
        self.assertEqual(post(other_web, "device/approve", {"code": challenge["user_code"]}).status_code, 200)
        third = post(self.agent, "device/token", {"device_code": challenge["device_code"]}).json()

        auth = {"HTTP_AUTHORIZATION": f"Device {first['access_token']}"}
        response = self.agent.get(DEVICE_SELF, **auth)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.json(), {
            "device_id": first["device_id"], "account_id": self.user.pk, "username": self.user.username,
        })
        self.assertEqual(self.agent.delete(DEVICE_SELF, {"device_id": third["device_id"]}, format="json", **auth).status_code, 204)
        self.assertEqual(self.agent.get(DEVICE_SELF, **auth).status_code, 401)
        self.assertEqual(self.agent.delete(DEVICE_SELF, **auth).status_code, 401)
        self.assertEqual(post(self.agent, "device/refresh", {"refresh_token": first["refresh_token"]}).status_code, 400)
        for pair, owner in ((second, self.user), (third, other)):
            response = self.agent.get(DEVICE_SELF, HTTP_AUTHORIZATION=f"Device {pair['access_token']}")
            self.assertEqual(response.json()["account_id"], owner.pk)

    def test_device_self_rejects_other_credentials_and_inactive_accounts(self):
        tokens = self.authorize()
        access = tokens["access_token"]
        for header in ("", "Device wrong", "Device ", f"Agent {access}", f"Bearer {access}"):
            self.assertEqual(self.web.get(DEVICE_SELF, HTTP_AUTHORIZATION=header).status_code, 401)

        auth = {"HTTP_AUTHORIZATION": f"Device {access}"}
        Device.objects.update(access_expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.agent.get(DEVICE_SELF, **auth).status_code, 401)
        self.assertEqual(self.agent.delete(DEVICE_SELF, **auth).status_code, 401)
        Device.objects.update(access_expires=timezone.now() + timedelta(hours=1))
        challenge = self.start()
        self.assertEqual(post(self.web, "device/approve", {"code": challenge["user_code"]}).status_code, 200)
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.agent.get(DEVICE_SELF, **auth).status_code, 401)
        self.assertEqual(self.agent.delete(DEVICE_SELF, **auth).status_code, 401)
        self.assertEqual(post(self.agent, "device/refresh", {"refresh_token": tokens["refresh_token"]}).status_code, 400)
        self.assertEqual(post(self.agent, "device/token", {"device_code": challenge["device_code"]}).json(), {"error": "access_denied"})

    def test_quota_is_checked_when_approved_code_is_redeemed(self):
        earlier, later = self.start(), self.start()
        for challenge in (earlier, later):
            self.assertEqual(post(self.web, "device/approve", {"code": challenge["user_code"]}).status_code, 200)

        with patch("accounts.devices.MAX_DEVICES", 1):
            self.assertEqual(post(self.agent, "device/token", {"device_code": earlier["device_code"]}).status_code, 200)
            self.assertEqual(post(self.agent, "device/token", {"device_code": later["device_code"]}).json(), {"error": "access_denied"})
        self.assertEqual(Device.objects.filter(revoked_at__isnull=True).count(), 1)
        self.assertEqual(post(self.agent, "device/token", {"device_code": later["device_code"]}).json(), {"error": "expired_token"})


class DeviceConcurrencyTests(TransactionTestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requires PostgreSQL row-level locking")
        cache.clear()

    def test_concurrent_approval_one_account_wins(self):
        first = User.objects.create_user("first", email="first@example.com")
        second = User.objects.create_user("second", email="second@example.com")
        challenge = post(APIClient(), "device/code").json()
        both_read = Barrier(2, timeout=10)
        original_first = QuerySet.first

        def wait_on_pending_code(queryset):
            record = original_first(queryset)
            if queryset.model is DeviceCode and record is not None:
                both_read.wait()
            return record

        def approve(user):
            close_old_connections()
            try:
                web = APIClient()
                web.force_authenticate(user)
                return user.pk, post(web, "device/approve", {"code": challenge["user_code"]}).status_code
            finally:
                connections.close_all()

        with patch.object(QuerySet, "first", wait_on_pending_code), ThreadPoolExecutor(2) as workers:
            approvals = dict(workers.map(approve, [first, second]))
        self.assertCountEqual(approvals.values(), [200, 400])
        self.assertEqual(post(APIClient(), "device/token", {"device_code": challenge["device_code"]}).status_code, 200)
        self.assertEqual(approvals[Device.objects.get().user_id], 200)

    def test_concurrent_redeems_keep_device_quota(self):
        owner = User.objects.create_user("owner", email="owner@example.com")
        web = APIClient()
        web.force_authenticate(owner)
        codes = []
        for _ in range(2):
            challenge = post(APIClient(), "device/code").json()
            self.assertEqual(post(web, "device/approve", {"code": challenge["user_code"]}).status_code, 200)
            codes.append(challenge["device_code"])
        start_together = Barrier(2, timeout=10)

        def redeem(code):
            close_old_connections()
            try:
                start_together.wait()
                return post(APIClient(), "device/token", {"device_code": code}).status_code
            finally:
                connections.close_all()

        with patch("accounts.devices.MAX_DEVICES", 1), ThreadPoolExecutor(2) as workers:
            self.assertCountEqual(list(workers.map(redeem, codes)), [200, 400])
        self.assertEqual(owner.devices.filter(revoked_at__isnull=True).count(), 1)
