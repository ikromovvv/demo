from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Demo, DemoUpload

from . import entitlements as ent
from .models import User


class EntitlementTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("e", email="e@example.com", password="x" * 12)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def demo(self, name, size, user=None):
        d = Demo.objects.create(sha256=name.ljust(64, "0"), original_name=name, size_bytes=size, file=f"demos/{name}")  # a stored file: removed ones do not count
        DemoUpload.objects.create(user=user or self.u, demo=d)
        return d

    def test_plan_follows_role_and_pro_is_bigger_everywhere(self):
        self.assertEqual(ent.plan_of(self.u), "free")
        for k in ("api_keys", "webhooks", "ai_budget_x", "storage_bytes"):
            self.assertGreater(ent.PLANS["pro"][k], ent.PLANS["free"][k], k)
        self.u.role = "pro"
        self.assertEqual(ent.plan_of(self.u), "pro")

    def test_storage_counts_my_uploads_and_warns_at_80_percent(self):
        quota = ent.PLANS["free"]["storage_bytes"]
        self.demo("1-a.dem", int(quota * 0.5))
        self.demo("1-b.dem", 10 ** 6, user=User.objects.create_user("o", email="o@example.com", password="x" * 12))  # not mine
        r = self.c.get("/api/v1/auth/entitlements").json()
        self.assertEqual((r["plan"], r["storage"]["used"], r["storage"]["warn"], r["storage"]["full"]), ("free", int(quota * 0.5), False, False))
        self.demo("1-c.dem", int(quota * 0.35))
        r = self.c.get("/api/v1/auth/entitlements").json()
        self.assertTrue(r["storage"]["warn"])
        self.assertEqual(r["billing"], "not_available")

    def test_a_full_store_refuses_new_demos_and_deletes_nothing(self):
        self.demo("1-big.dem", ent.PLANS["free"]["storage_bytes"])
        self.assertIn("full", ent.storage_check(self.u, 1))
        self.assertIsNone(ent.storage_check(self.u, 0))
        self.assertEqual(Demo.objects.count(), 1)
        self.u.role = "pro"
        self.assertIsNone(ent.storage_check(self.u, 10 ** 9))  # Pro has room

    def test_upload_over_quota_is_403_but_resending_a_held_demo_is_fine(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from matches.views import CS2_DEMO_MAGIC
        data = CS2_DEMO_MAGIC + b"x" * 64
        with override_settings(DEMO_MAX_UPLOAD_BYTES=10 ** 6):
            self.demo("1-full.dem", ent.PLANS["free"]["storage_bytes"])
            r = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("2-new.dem", data)}, format="multipart")
            self.assertEqual((r.status_code, r.json()["code"]), (403, "storage_quota"))
            import hashlib
            Demo.objects.filter(sha256="1-full.dem".ljust(64, "0")).update(sha256=hashlib.sha256(data).hexdigest())
            r = self.c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile("2-new.dem", data)}, format="multipart")
            self.assertNotEqual(r.status_code, 403)  # already held: not new storage

    @override_settings(AI_MONTHLY_BUDGET_USD=1.0)
    def test_ai_allowance_scales_with_plan(self):
        self.assertEqual(ent.ai_budget_usd(self.u), 1.0)
        self.u.role = "pro"
        self.assertEqual(ent.ai_budget_usd(self.u), 5.0)
