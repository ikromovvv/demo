from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from .models import Demo, DemoUpload, Match


class ProgressTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.path = "/api/v1/demos/progress"

    def test_one_query_for_accessible_demos_only_and_no_parser_details(self):
        demos = [Demo.objects.create(sha256=f"{i:064x}", original_name=f"{i}.dem", size_bytes=100,
                                     status=Demo.Status.FAILED, error="internal/file/secret") for i in range(12)]
        DemoUpload.objects.bulk_create([DemoUpload(user=self.owner, demo=d) for d in demos[:-1]])
        match = Match.objects.create(demo=demos[0], map_name="de_test", rounds_played=1, rating_formula="test")
        ids = ",".join(str(d.id) for d in demos + demos)
        with self.assertNumQueries(1):
            response = self.client.get(self.path, {"ids": ids})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        rows = {r["id"]: r for r in response.json()["results"]}
        self.assertEqual(set(rows), {d.pk for d in demos[:-1]})
        self.assertEqual(rows[demos[0].pk]["match_id"], match.pk)
        self.assertEqual(rows[demos[1].pk]["status"], "failed")
        self.assertNotIn(b"internal/file", response.content)
        self.assertNotIn(b"internal/file", self.client.get(f"/api/v1/demos/{demos[0].pk}").content)

    def test_batch_is_bounded(self):
        for ids in ["", "x", "0", "1,2,", "1.5", "1,-2", "1," * 50 + "1", str(2**63)]:
            self.assertEqual(self.client.get(self.path, {"ids": ids}).status_code, 400)
