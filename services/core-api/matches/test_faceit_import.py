from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User

from .models import Demo, DemoUpload

MID = "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb"


@override_settings(FACEIT_API_KEY="k")
class FaceitImportGuards(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("fi", email="fi@example.com", password="x" * 12, faceit_id="fid-1")
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        p = mock.patch("matches.faceit_history.history", return_value=[{"faceit_match_id": MID}])
        p.start()
        self.addCleanup(p.stop)

    def post(self):
        return self.c.post(f"/api/v1/faceit/matches/{MID}/import")

    @override_settings(FACEIT_API_KEY="")
    def test_linked_but_unconfigured_is_unavailable(self):
        r = self.c.get("/api/v1/faceit/matches")
        self.assertTrue(r.json()["linked"])
        self.assertEqual(r.json()["error"], "unavailable")

    @mock.patch("matches.faceit_history.crosscheck")
    @mock.patch("matches.faceit_history.pair_rows")
    def test_cached_exception_is_never_exposed(self, pair, check):
        from .faceit_history import _state_key
        pair.side_effect = lambda user, rows: rows[0].update(match_id=None)
        cache.set(_state_key(self.u.id, MID), "failed: /private/download?secret=abc", 60)
        r = self.c.get("/api/v1/faceit/matches")
        self.assertEqual(r.json()["results"][0]["import_state"], "failed")
        self.assertNotIn(b"/private/", r.content)
        self.assertNotIn(b"secret", r.content)

    def test_already_imported_match_is_not_downloaded_again(self):
        d = Demo.objects.create(sha256="a" * 64, original_name=f"{MID}.dem", size_bytes=1)
        DemoUpload.objects.create(user=self.u, demo=d)
        with mock.patch("matches.faceit_history._demo_url") as url:
            r = self.post()
        self.assertEqual((r.status_code, r.json()["state"]), (200, "done"))
        url.assert_not_called()

    @override_settings(FACEIT_IMPORTS_PER_HOUR_USER=1)
    def test_cap_returns_429_with_code(self):
        from .faceit_history import _take_import_slot
        self.assertTrue(_take_import_slot(self.u.id))
        self.assertFalse(_take_import_slot(self.u.id))
        with mock.patch("matches.faceit_history._demo_url", return_value="https://x"):
            r = self.post()
        self.assertEqual((r.status_code, r.json()["code"]), (429, "import_rate_limit"))

    @override_settings(FACEIT_IMPORTS_PER_HOUR_TOTAL=1)
    def test_server_wide_cap(self):
        from .faceit_history import _take_import_slot
        other = User.objects.create_user("fo", email="fo@example.com", password="x" * 12)
        self.assertTrue(_take_import_slot(other.id))
        self.assertFalse(_take_import_slot(self.u.id))
