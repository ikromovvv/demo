import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.core.cache import cache
from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .devices import digest
from .local_summaries import DeviceSummaryView
from .models import Device, LocalSummary, User

URL = "/api/v1/auth/device/summaries"
SUMMARY = {
    "schema_version": "1",
    "sha256": "123abc" * 10 + "abcd",
    "file_size": 5000,
    "parser_version": "1.2.3",
    "rounds": 24,
    "highlights": 5,
}


def make_device(owner, key):
    return Device.objects.create(
        user=owner,
        name=key,
        access_hash=digest(key),
        refresh_hash=digest(f"{key}-refresh"),
        access_expires=timezone.now() + timedelta(minutes=5),
    )


def send(key, data=None):
    return APIClient().post(
        URL, SUMMARY if data is None else data, format="json", HTTP_AUTHORIZATION=f"Device {key}",
    )


@override_settings(LOCAL_SUMMARY_SYNC_ENABLED=True)
class LocalSummaryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user("owner", email="owner@example.com")
        self.device = make_device(self.owner, "first-device")
        self.other = User.objects.create_user("other", email="other@example.com")
        make_device(self.other, "other-device")

    @override_settings(LOCAL_SUMMARY_SYNC_ENABLED=False)
    def test_feature_disabled(self):
        self.assertEqual(send("first-device").status_code, 404)
        self.assertFalse(LocalSummary.objects.exists())

    def test_same_payload_is_idempotent_and_conflicting_payload_is_rejected(self):
        created = send("first-device")
        self.assertEqual(created.status_code, 201)
        self.assertIn("no-store", created["Cache-Control"])
        duplicate = send("first-device")
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(created.json(), duplicate.json())
        self.assertEqual(send("first-device", dict(SUMMARY, rounds=99)).status_code, 409)
        row = LocalSummary.objects.get(pk=created.json()["id"])
        self.assertEqual(row.owner_id, self.owner.pk)
        self.assertEqual(row.rounds, SUMMARY["rounds"])

    def test_deduplication_is_account_scoped(self):
        first = send("first-device")
        other = send("other-device", dict(SUMMARY, rounds=0))
        self.assertEqual(other.status_code, 201)
        self.assertNotEqual(first.json()["id"], other.json()["id"])
        self.assertEqual(LocalSummary.objects.get(pk=other.json()["id"]).owner_id, self.other.pk)

    def test_device_scheme_expiration_revocation_and_account_activity(self):
        for authorization in ("", "Agent first-device", "Bearer first-device", "Device invalid"):
            with self.subTest(authorization=authorization):
                response = APIClient().post(URL, SUMMARY, format="json", HTTP_AUTHORIZATION=authorization)
                self.assertEqual(response.status_code, 401)
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        self.assertEqual(send("first-device").status_code, 401)
        self.owner.is_active = True
        self.owner.save(update_fields=["is_active"])
        Device.objects.filter(pk=self.device.pk).update(revoked_at=timezone.now())
        self.assertEqual(send("first-device").status_code, 401)
        Device.objects.filter(pk=self.device.pk).update(revoked_at=None, access_expires=timezone.now())
        self.assertEqual(send("first-device").status_code, 401)
        self.assertFalse(LocalSummary.objects.exists())

    def test_rechecks_revocation_after_parsing(self):
        save = DeviceSummaryView._save

        def revoke(view, request, identity, data):
            Device.objects.filter(pk=self.device.pk).update(revoked_at=timezone.now())
            return save(view, request, identity, data)

        with patch.object(DeviceSummaryView, "_save", revoke):
            self.assertEqual(send("first-device").status_code, 401)
        self.assertFalse(LocalSummary.objects.exists())

    def test_strict_summary_fields(self):
        missing = SUMMARY.copy()
        missing.pop("rounds")
        for data in (
            dict(SUMMARY, schema_version=1), dict(SUMMARY, sha256="A" * 64),
            dict(SUMMARY, parser_version="1.2."), dict(SUMMARY, parser_version="١.٢"),
            dict(SUMMARY, file_size=2**63), dict(SUMMARY, highlights=-1),
            dict(SUMMARY, rounds=True), dict(SUMMARY, rounds=1.0),
            dict(SUMMARY, owner=self.other.pk), dict(SUMMARY, path="x.dem"),
            [], [SUMMARY], missing,
        ):
            with self.subTest(data=data):
                self.assertEqual(send("first-device", data).status_code, 400)
        self.assertFalse(LocalSummary.objects.exists())

    def test_strict_json_and_body_limit(self):
        valid = json.dumps(SUMMARY).encode()
        for body, result in (
            (valid[:-1] + b', "rounds": 30}', 400),
            (b'\xff', 400),
            (b"[" * 4096, 400),
            (valid.ljust(4097), 413),
            (valid.ljust(4096), 201),
        ):
            with self.subTest(length=len(body), result=result):
                response = APIClient().post(
                    URL, body, content_type="application/json", HTTP_AUTHORIZATION="Device first-device",
                )
                self.assertEqual(response.status_code, result)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
@override_settings(LOCAL_SUMMARY_SYNC_ENABLED=True)
class LocalSummaryConcurrencyTests(TransactionTestCase):
    def test_simultaneous_writes_from_two_devices_share_one_record(self):
        cache.clear()
        owner = User.objects.create_user("owner", email="owner@example.com")
        for key in ("first-device", "second-device"):
            make_device(owner, key)
        ready = Barrier(2)

        def write(key):
            close_old_connections()
            try:
                ready.wait(timeout=10)
                response = send(key)
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, ("first-device", "second-device")))
        self.assertEqual(sorted(code for code, _ in results), [200, 201])
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(LocalSummary.objects.filter(owner=owner).count(), 1)
