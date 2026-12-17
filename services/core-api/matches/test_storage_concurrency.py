from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from accounts.entitlements import PLANS, storage_used
from accounts.models import User

from .models import Demo, DemoUpload
from .views import CS2_DEMO_MAGIC


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    RENDER_AGENT_TOKEN="concurrency-test",
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class ConcurrentDemoStorageTests(TransactionTestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("Checks PostgreSQL lock ordering across concurrent requests")
        self.owner = User.objects.create_user(
            "storage-owner", email="storage-owner@example.com", faceit_id="storage-faceit"
        )
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.dispatch = self.enterContext(patch("matches.ingest.dispatch_demo"))
        self.enterContext(patch("matches.faceit_history._api_json", return_value={
            "teams": {"faction1": {"roster": [{"player_id": self.owner.faceit_id}]}}
        }))

    def _upload(self, payload, pid_queue, *, agent=False):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '15s'")
                cursor.execute("SELECT pg_backend_pid()")
                pid_queue.put(cursor.fetchone()[0])
            client = APIClient()
            data = {"file": SimpleUploadedFile("match.dem", payload)}
            if agent:
                client.credentials(HTTP_AUTHORIZATION="Agent concurrency-test")
                data["faceit_match_id"] = "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb"
                response = client.post("/api/v1/render/demos", data, format="multipart")
            else:
                client.force_authenticate(self.owner)
                response = client.post("/api/v1/demos/upload", data, format="multipart")
            return response.status_code, response.json()
        finally:
            connections.close_all()

    def _wait_for_blocker(self, pid, blocker):
        deadline = monotonic() + 7
        while monotonic() < deadline:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                blockers = cursor.fetchone()[0]
            if blocker in blockers:
                return
            sleep(0.025)
        self.fail(f"Transaction {pid} did not wait for transaction {blocker}")

    def _concurrent_uploads(self, manual, agent):
        # Hold the owner's row before either request reaches admission. The second
        # request queues behind the first on either that row or the digest lock.
        with ThreadPoolExecutor(max_workers=2) as pool:
            with transaction.atomic():
                User.objects.select_for_update().get(pk=self.owner.pk)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    owner_lock_pid = cursor.fetchone()[0]
                pids = Queue()
                first = pool.submit(self._upload, manual, pids)
                first_pid = pids.get(timeout=7)
                self._wait_for_blocker(first_pid, owner_lock_pid)
                second = pool.submit(self._upload, agent, pids, agent=True)
                self._wait_for_blocker(pids.get(timeout=7), first_pid)
            return first.result(timeout=15), second.result(timeout=15)

    def _assert_single_media_write(self, demo, payload, *, existing=()):
        self.assertEqual(
            {path for path in self.media.rglob("*") if path.is_file()},
            {self.media / demo.file.name, *existing},
        )
        self.assertEqual((self.media / demo.file.name).read_bytes(), payload)
        self.dispatch.assert_called_once_with(demo.pk)

    def test_manual_and_faceit_cannot_both_take_the_last_storage_slot(self):
        manual, agent = CS2_DEMO_MAGIC + b"a" * 64, CS2_DEMO_MAGIC + b"b" * 64
        quota = PLANS["free"]["storage_bytes"]
        original = Demo.objects.create(
            sha256="0" * 64, original_name="original.dem", size_bytes=quota - len(manual),
            file="demos/original.dem",
        )
        original_path = self.media / original.file.name
        original_path.parent.mkdir()
        original_path.write_bytes(b"existing demo")
        DemoUpload.objects.create(user=self.owner, demo=original)
        manual_result, agent_result = self._concurrent_uploads(manual, agent)
        self.assertEqual(manual_result[0], 201, manual_result)
        self.assertEqual((agent_result[0], agent_result[1].get("code")), (403, "storage_quota"), agent_result)
        demo = Demo.objects.exclude(pk=original.pk).get()
        self.assertEqual(DemoUpload.objects.filter(user=self.owner).count(), 2)
        self.assertEqual(storage_used(self.owner), quota)
        self._assert_single_media_write(demo, manual, existing=(original_path,))
        self.assertEqual(original_path.read_bytes(), b"existing demo")

    def test_manual_and_faceit_same_digest_store_and_dispatch_once(self):
        payload = CS2_DEMO_MAGIC + b"shared" * 16
        manual_result, agent_result = self._concurrent_uploads(payload, payload)
        self.assertEqual(manual_result[0], 201, manual_result)
        self.assertIn(agent_result[0], (200, 201), agent_result)
        demo = Demo.objects.get()
        self.assertEqual(agent_result[1]["demo_id"], demo.pk)
        self.assertEqual(DemoUpload.objects.get().user_id, self.owner.pk)
        self.assertEqual(storage_used(self.owner), len(payload))
        self._assert_single_media_write(demo, payload)
