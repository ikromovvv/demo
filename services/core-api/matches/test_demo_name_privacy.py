from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.privacy import delete_account

from .models import Demo, DemoUpload, Match
from .test_leaderboard import player, saved_match, upload


class DemoNamePrivacyTests(TestCase):
    demos_url = "/api/v1/demos"
    export_url = "/api/v1/auth/me/export"

    def setUp(self):
        self.first = player("first-importer")
        self.second = player("second-importer")
        self.client = APIClient()

    def post_demo(self, owner, name, expected_status):
        self.client.force_authenticate(owner)
        response = self.client.post(
            f"{self.demos_url}/upload",
            {"file": SimpleUploadedFile(name, b"PBDEMS2\x00identical demo")},
            format="multipart",
        )
        self.assertEqual(response.status_code, expected_status)
        row = response.json()
        self.assertEqual(row["original_name"], f'demo-{row["id"]}.dem')
        return row["id"]

    def test_original_filename_is_private_even_after_first_importer_leaves(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(
            MEDIA_ROOT=media,
            STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}},
        ))
        private_name = "first-importer-private-filename.dem"
        demo_id = self.post_demo(self.first, private_name, 201)
        self.assertEqual(self.post_demo(self.second, "other-upload-name.dem", 200), demo_id)
        demo = Demo.objects.get(pk=demo_id)
        self.assertEqual(demo.original_name, private_name)
        match = Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=1)
        alias = f"demo-{demo_id}.dem"

        for owner in (self.first, self.second):
            with self.subTest(owner=owner.username):
                self.client.force_authenticate(owner)
                self.assertEqual(self.client.get(self.demos_url).json()["results"][0]["original_name"], alias)
                self.assertEqual(self.client.get(f"/api/v1/matches/{match.pk}").json()["demo"]["original_name"], alias)
                self.assertEqual(self.client.get("/api/v1/matches").json()["results"][0]["demo"]["original_name"], alias)
                export = self.client.get(self.export_url).json()
                self.assertEqual(export["demos"][0]["name"], alias)
                self.assertEqual(export["demos"][0]["uploaded_at"], demo.uploads.get(user=owner).created_at.isoformat())

        self.assertEqual(delete_account(self.first)["demos_kept_for_others"], 1)
        self.client.force_authenticate(self.second)
        with CaptureQueriesContext(connection) as queries:
            detail = self.client.get(f"{self.demos_url}/{demo_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["original_name"], alias)
        self.assertEqual(len(queries), 1)
        self.assertNotIn('"original_name"', queries[0]["sql"])
        self.assertEqual(self.client.get(self.export_url).json()["demos"][0]["name"], alias)

        Demo.objects.filter(pk=demo_id).update(status=Demo.Status.FAILED)
        with patch("matches.views.dispatch_demo") as dispatch:
            retry = self.client.post(f"{self.demos_url}/{demo_id}/reprocess")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()["original_name"], alias)
        dispatch.assert_called_once_with(demo_id)

    def test_history_uses_only_the_viewers_upload_time_with_pk_tiebreak(self):
        self.client.force_authenticate(self.second)
        old_demo = saved_match("old-demo").demo
        upload(old_demo.match, self.first)
        early_link = saved_match("early-link").demo
        upload(early_link.match, self.first, self.second)
        tied_link = saved_match("tied-link").demo
        upload(tied_link.match, self.second)
        with CaptureQueriesContext(connection) as few_queries:
            before_late_link = self.client.get(self.demos_url)
        self.assertEqual(before_late_link.status_code, 200)
        self.assertEqual(len(few_queries), 2)

        upload(old_demo.match, self.second)
        now = timezone.now()
        Demo.objects.filter(pk=old_demo.pk).update(created_at=now - timedelta(days=40))
        DemoUpload.objects.filter(demo=old_demo, user=self.second).update(created_at=now)
        DemoUpload.objects.filter(demo__in=[early_link, tied_link], user=self.second).update(
            created_at=now - timedelta(days=1),
        )
        # The other account's upload must not influence either ordering or pagination.
        DemoUpload.objects.filter(demo=early_link, user=self.first).update(created_at=now + timedelta(days=1))

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.demos_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(queries), len(few_queries))
        self.assertTrue(all('"original_name"' not in row["sql"] for row in queries))
        self.assertEqual(response.json()["count"], 3)
        rows = response.json()["results"]
        self.assertEqual([row["id"] for row in rows], [old_demo.pk, tied_link.pk, early_link.pk])
        self.assertEqual(rows[0]["created_at"], (now - timedelta(days=40)).isoformat().replace("+00:00", "Z"))

        with CaptureQueriesContext(connection) as export_queries:
            exported = self.client.get(self.export_url)
        self.assertEqual(exported.status_code, 200)
        demos = exported.json()["demos"]
        self.assertEqual([row["name"] for row in demos], [f"demo-{row['id']}.dem" for row in rows])
        self.assertEqual(demos[0]["uploaded_at"], now.isoformat())
        demo_query, = [query["sql"] for query in export_queries if 'FROM "matches_demo"' in query["sql"]]
        self.assertNotIn('"original_name"', demo_query)
