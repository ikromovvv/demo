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

    @mock.patch("matches.faceit_history._download")
    @mock.patch("matches.faceit_history.threading.Thread")
    @mock.patch("matches.faceit_history._demo_url", return_value="https://x")
    def test_background_import_preserves_authorized_link_before_thread_starts(self, url, thread, download):
        from .faceit_history import _state_key

        self.assertEqual(self.post().status_code, 202)
        args = thread.call_args.kwargs
        url.assert_called_once_with("fid-1", MID)
        self.assertEqual(args["args"], (self.u.pk, "fid-1", MID, "https://x"))
        User.objects.filter(pk=self.u.pk).update(faceit_id="replacement")
        with mock.patch("matches.faceit_history.close_old_connections"):
            args["target"](*args["args"])
        download.assert_not_called()
        self.assertEqual(cache.get(_state_key(self.u.pk, MID)), "faceit_link_changed")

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


@override_settings(RENDER_AGENT_TOKEN="test-operator")
class FaceitAgentStorageTests(TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from accounts.entitlements import PLANS

        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.full = User.objects.create_user("full", email="full@example.com", faceit_id="full-player")
        self.room = User.objects.create_user("room", email="room@example.com", faceit_id="room-player")
        fill = Demo.objects.create(sha256="f" * 64, original_name="fill.dem", file="demos/fill.dem",
                                   size_bytes=PLANS["free"]["storage_bytes"])
        DemoUpload.objects.create(user=self.full, demo=fill)
        self.enterContext(mock.patch("matches.faceit_history._api_json", return_value={
            "teams": {"faction1": {"roster": [{"player_id": user.faceit_id} for user in (self.full, self.room)]}}
        }))
        self.dispatch = self.enterContext(mock.patch("matches.ingest.dispatch_demo"))

    def post(self, auth):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .faceit_history import CS2_MAGIC

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=auth)
        return client.post("/api/v1/render/demos", {"faceit_match_id": MID,
                           "file": SimpleUploadedFile("test.dem", CS2_MAGIC + b"demo")}, format="multipart")

    def test_unavailable_provider_emits_retry_code_and_does_not_ingest(self):
        with mock.patch("matches.faceit_history._api_json", side_effect=OSError("private upstream error")):
            response = self.post("Agent test-operator")
        self.assertEqual((response.status_code, response.json()["code"]), (400, "faceit_unavailable"))
        self.assertNotIn(b"private upstream error", response.content)
        self.assertEqual(Demo.objects.count(), 1)
        self.dispatch.assert_not_called()

    def test_invalid_compression_is_a_permanent_client_error(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Agent test-operator")
        response = client.post("/api/v1/render/demos", {
            "faceit_match_id": MID, "file": SimpleUploadedFile("received.dem.zst", b"not a compressed file"),
        }, format="multipart")
        self.assertEqual((response.status_code, response.json()["code"]), (400, "invalid_demo"))
        self.assertEqual(Demo.objects.count(), 1)
        self.dispatch.assert_not_called()

    def test_operator_links_only_admitted_users_and_dispatches_once_on_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.post("Agent test-operator")
            self.dispatch.assert_not_called()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["users"], 1)
        demo_id = response.json()["demo_id"]
        self.assertEqual(list(DemoUpload.objects.filter(demo_id=demo_id).values_list("user_id", flat=True)),
                         [self.room.pk])
        self.dispatch.assert_called_once_with(demo_id)

    def test_full_linked_owner_cannot_import_for_other_users(self):
        from accounts.devices import _issue
        from accounts.models import Device

        device = Device(user=self.full, name="PC")
        token = _issue(device)["access_token"]
        device.save()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.post("Device " + token)
        self.assertEqual((response.status_code, response.json()["code"]), (403, "storage_quota"))
        self.assertEqual(Demo.objects.count(), 1)
        self.assertFalse(DemoUpload.objects.filter(user=self.room).exists())
        self.assertFalse(list(self.media.rglob("*")))
        self.dispatch.assert_not_called()


    def test_operator_skips_teammate_whose_link_changed_after_roster_selection(self):
        from .ingest import _lock_digest

        original_demo = Demo.objects.get()
        Demo.objects.filter(pk=original_demo.pk).update(file=None)

        def unlink_teammate(digest):
            _lock_digest(digest)
            User.objects.filter(pk=self.full.pk).update(faceit_id=None)

        with mock.patch("matches.ingest._lock_digest", side_effect=unlink_teammate):
            response = self.post("Agent test-operator")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["users"], 1)
        self.assertEqual(list(DemoUpload.objects.filter(demo_id=response.json()["demo_id"])
                              .values_list("user_id", flat=True)), [self.room.pk])

    def test_required_owner_link_change_after_roster_selection_aborts_admission(self):
        from accounts.devices import _issue
        from accounts.models import Device
        from .ingest import _lock_digest

        device = Device(user=self.room, name="PC")
        token = _issue(device)["access_token"]
        device.save()

        for replacement in (None, "new-player"):
            def change_owner(digest):
                _lock_digest(digest)
                User.objects.filter(pk=self.room.pk).update(faceit_id=replacement)

            with mock.patch("matches.ingest._lock_digest", side_effect=change_owner):
                response = self.post("Device " + token)
            self.assertEqual((response.status_code, response.json()["code"]), (403, "faceit_link_changed"))
            self.assertEqual(Demo.objects.count(), 1)
            self.assertFalse(list(self.media.rglob("*")))
        self.dispatch.assert_not_called()
