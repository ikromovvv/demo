import tempfile
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Notification, User
from matches import retention
from matches.models import Clip, Demo, DemoUpload
from matches.test_analytics import STEAM, make_match
from matches.views import CS2_DEMO_MAGIC

STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), STORAGES=STORAGES, DEMO_RETENTION_DAYS=30)
class RetentionTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("r", email="r@example.com", password="x" * 12, steam_id=STEAM)
        self.t0 = timezone.now()
        self.m = make_match(self.u, "1-ret.dem", (15, 10, 2))
        self.demo = self.m.demo
        self.demo.file.save("ret.dem", ContentFile(CS2_DEMO_MAGIC + b"x" * 32), save=False)
        self.demo.status, self.demo.processed_at = Demo.Status.ANALYZED, self.t0
        self.demo.save()
        self.path = self.demo.file.name

    def at(self, days):
        return self.t0 + timedelta(days=days)

    def test_off_by_default_does_nothing(self):
        with override_settings(DEMO_RETENTION_DAYS=0):
            self.assertFalse(retention.run(apply=True, now=self.at(999))["enabled"])
        self.demo.refresh_from_db()
        self.assertIsNone(self.demo.raw_retention_until)
        self.assertTrue(default_storage.exists(self.path))

    def test_dry_run_changes_nothing(self):
        r = retention.run(apply=False, now=self.at(0))
        self.assertEqual(r["scheduled"], 1)
        self.demo.refresh_from_db()
        self.assertIsNone(self.demo.raw_retention_until)

    def test_schedule_then_warn_then_remove_only_after_the_notice_period(self):
        retention.run(apply=True, now=self.at(0))
        self.demo.refresh_from_db()
        self.assertEqual(self.demo.raw_retention_until, self.t0 + timedelta(days=30))
        # too early: neither warned nor removed
        r = retention.run(apply=True, now=self.at(10))
        self.assertEqual((r["warned_demos"], r["expired"]), (0, 0))
        # inside the warning window: user is told, file stays
        r = retention.run(apply=True, now=self.at(24))
        self.assertEqual((r["warned_demos"], r["warned_users"], r["expired"]), (1, 1, 0))
        n = Notification.objects.get(user=self.u, kind="demo_expiring")
        self.assertEqual(n.data["n"], 1)
        self.assertTrue(default_storage.exists(self.path))
        # the date has not been reached yet: still there
        self.assertEqual(retention.run(apply=True, now=self.at(29))["expired"], 0)
        # date reached AND 7 days since the warning: removed
        with self.captureOnCommitCallbacks(execute=True):
            r = retention.run(apply=True, now=self.at(31))
        self.assertEqual(r["expired"], 1)
        self.demo.refresh_from_db()
        self.assertFalse(self.demo.file)
        self.assertFalse(default_storage.exists(self.path))
        self.assertTrue(Demo.objects.filter(pk=self.demo.pk).exists())  # row, match and stats stay
        self.assertEqual(retention.run(apply=True, now=self.at(40))["expired"], 0)  # idempotent

    def test_never_removed_without_a_prior_warning(self):
        Demo.objects.filter(pk=self.demo.pk).update(raw_retention_until=self.at(-5))  # overdue but never warned
        r = retention.run(apply=True, now=self.at(0))
        self.assertEqual(r["expired"], 0)
        self.assertTrue(default_storage.exists(self.path))

    def test_warning_given_late_still_waits_the_full_notice(self):
        Demo.objects.filter(pk=self.demo.pk).update(raw_retention_until=self.at(-5))
        retention.run(apply=True, now=self.at(0))  # warned now, despite being overdue
        self.assertEqual(retention.run(apply=True, now=self.at(3))["expired"], 0)
        self.assertEqual(retention.run(apply=True, now=self.at(8))["expired"], 1)

    def test_pro_gets_longer_and_a_shared_demo_keeps_the_longest(self):
        pro = User.objects.create_user("p", email="p@example.com", password="x" * 12, role="pro")
        DemoUpload.objects.create(user=pro, demo=self.demo)
        retention.run(apply=True, now=self.at(0))
        self.demo.refresh_from_db()
        self.assertEqual(self.demo.raw_retention_until, self.t0 + timedelta(days=90))

    def test_demo_with_a_render_in_progress_is_kept(self):
        Demo.objects.filter(pk=self.demo.pk).update(raw_retention_until=self.at(-30), retention_warned_at=self.at(-20))
        Clip.objects.create(match=self.m, requested_by=self.u, kind="moment", round_number=1, steamid=STEAM, player_name="r",
                            start_tick=0, end_tick=5, status="rendering")
        self.assertEqual(retention.run(apply=True, now=self.at(0))["expired"], 0)
        self.assertTrue(default_storage.exists(self.path))

    def test_failed_and_unanalysed_demos_are_left_alone(self):
        Demo.objects.filter(pk=self.demo.pk).update(status=Demo.Status.FAILED)
        self.assertEqual(retention.run(apply=True, now=self.at(0))["scheduled"], 0)

    def test_after_removal_clips_are_refused_clearly_and_storage_is_freed(self):
        from accounts.entitlements import storage_used

        before = storage_used(self.u)
        self.assertGreater(before, 0)
        Demo.objects.filter(pk=self.demo.pk).update(raw_retention_until=self.at(-30), retention_warned_at=self.at(-20))
        retention.run(apply=True, now=self.at(0))
        self.assertEqual(storage_used(self.u), 0)
        c = APIClient()
        c.force_authenticate(self.u)
        r = c.post(f"/api/v1/matches/{self.m.id}/clips", {"kind": "moment", "steamid": STEAM, "round": 1}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("demo_expired", r.content.decode())

    def test_uploading_the_same_demo_again_restores_it(self):
        import hashlib

        data = CS2_DEMO_MAGIC + b"y" * 40
        Demo.objects.filter(pk=self.demo.pk).update(sha256=hashlib.sha256(data).hexdigest(), raw_retention_until=self.at(-30),
                                                    retention_warned_at=self.at(-20))
        retention.run(apply=True, now=self.at(0))
        self.demo.refresh_from_db()
        self.assertFalse(self.demo.file)
        c = APIClient()
        c.force_authenticate(self.u)
        r = c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("again.dem", data)}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.demo.refresh_from_db()
        self.assertTrue(self.demo.file)
        self.assertTrue(default_storage.exists(self.demo.file.name))
        self.assertIsNone(self.demo.raw_retention_until)
        self.assertIsNone(self.demo.retention_warned_at)


class SchedulerWiring(TestCase):
    def test_task_is_registered_scheduled_and_off_by_default(self):
        from config.celery import app
        from matches.tasks import enforce_retention

        self.assertIn("matches.tasks.enforce_retention", app.tasks)
        self.assertEqual(app.conf.beat_schedule["enforce-retention-daily"]["task"], "matches.tasks.enforce_retention")
        with self.settings(DEMO_RETENTION_DAYS=0):
            self.assertFalse(enforce_retention()["enabled"])
