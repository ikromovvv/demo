from concurrent.futures import ThreadPoolExecutor
from email.message import Message
import gzip
import hashlib
from io import BytesIO
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Event
from unittest import mock
import urllib.error
import urllib.request
from urllib.response import addinfourl

import zstandard
from django.core.cache import cache
from django.db import connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import User

from . import faceit_history
from .faceit_history import history
from .models import Demo, DemoUpload

MID = "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb"
MALFORMED_IDS = ("invalid", "1-" + "-" * 36, "1-" + "f" * 36)
RESOURCE_URL = "https://faceit-cdn.net/demo.dem.zst"
SIGNED_URL = "https://region.demo.faceit-cdn.net:443/demo.dem.zst?signature=fixture%2Fvalue"


class _MockHTTPS(urllib.request.HTTPSHandler):
    def __init__(self, status, payload=b"", location=None):
        super().__init__()
        self.requests = []
        headers = Message()
        if location:
            headers["Location"] = location
        self.response = addinfourl(BytesIO(payload), headers, "https://response.example.test", status)
        self.response.msg = "Mock response"

    def https_open(self, request):
        self.requests.append(request)
        if len(self.requests) != 1:
            raise AssertionError("Unexpected second request")
        return self.response


@override_settings(FACEIT_API_KEY="test-key", FACEIT_DOWNLOADS_TOKEN="")
class FaceitDownloadTransportTests(SimpleTestCase):
    def mock_transport(self, code, payload=b"", location=None):
        transport = _MockHTTPS(code, payload, location)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), faceit_history._NoRedirect, transport)
        return transport, mock.patch.object(faceit_history, "_faceit_http", opener)

    def test_both_urls_must_use_the_expected_https_authority(self):
        rejected = (
            "http://faceit-cdn.net/demo", "https://other-faceit-cdn.net/demo", "https://faceit-cdn.net.example.test/demo",
            "https://faceit-cdn.net:444/demo", "https://faceit-cdn.net:/demo", "https://user@faceit-cdn.net/demo",
            "https://faceit-cdn.net./demo", "https://demo..faceit-cdn.net/demo", "https://faceit-cdn%2enet/demo",
            "https://faceit-cdn.net\\demo", " https://faceit-cdn.net/demo", "https://faceit-cdn.net/demo\n",
            "https://[invalid/demo", {"url": RESOURCE_URL},
        )
        for url in rejected:
            with self.subTest(url=url), mock.patch.object(faceit_history, "_open_faceit") as transport:
                with self.assertRaises(ValidationError):
                    faceit_history._signed(url)
                with self.assertRaises(ValidationError):
                    faceit_history._download(url)
                transport.assert_not_called()
            with self.subTest(signed=url):
                payload = json.dumps({"payload": {"download_url": url}}).encode()
                transport, use_transport = self.mock_transport(200, payload)
                with use_transport, self.assertRaises(ValidationError):
                    faceit_history._signed(RESOURCE_URL)
                self.assertEqual(len(transport.requests), 1)

    def test_finished_participant_can_sign_and_stream(self):
        details = {"status": "FINISHED", "teams": {"team": {"roster": [{"player_id": "player"}]}},
                   "demo_url": [RESOURCE_URL]}
        payload = json.dumps({"payload": {"download_url": SIGNED_URL}}).encode()
        signing, use_signing = self.mock_transport(200, payload)
        with mock.patch.object(faceit_history, "_api_json", return_value=details), use_signing:
            url = faceit_history._demo_url("player", MID)
        self.assertEqual(url, SIGNED_URL)
        self.assertEqual(signing.requests[0].get_header("Authorization"), "Bearer test-key")
        self.assertEqual(json.loads(signing.requests[0].data), {"resource_url": RESOURCE_URL})

        demo = faceit_history.CS2_MAGIC + b"fixture"
        downloading, use_download = self.mock_transport(200, zstandard.ZstdCompressor().compress(demo))
        with use_download:
            tmp, digest, size = faceit_history._download(url)
        self.addCleanup(Path(tmp.name).unlink)
        with tmp:
            self.assertEqual(tmp.read(), demo)
        self.assertEqual(digest, hashlib.sha256(demo).hexdigest())
        self.assertEqual(size, len(demo))
        self.assertEqual(downloading.requests[0].full_url, SIGNED_URL)
        self.assertIsNone(downloading.requests[0].get_header("Authorization"))

    @override_settings(FACEIT_DOWNLOADS_TOKEN="downloads-token")
    def test_downloads_credential_is_only_used_for_signing(self):
        data_transport, use_data = self.mock_transport(200, b"{}")
        with use_data:
            faceit_history._api_json(f"{faceit_history.MATCH_API}{MID}")
        self.assertEqual(data_transport.requests[0].get_header("Authorization"), "Bearer test-key")

        payload = json.dumps({"payload": {"download_url": SIGNED_URL}}).encode()
        signing, use_signing = self.mock_transport(200, payload)
        with use_signing:
            self.assertEqual(faceit_history._signed(RESOURCE_URL), SIGNED_URL)
        self.assertEqual(signing.requests[0].get_header("Authorization"), "Bearer downloads-token")

    def test_documented_resource_host_can_be_signed_but_cannot_serve_downloads(self):
        resource = "https://demos.faceit.com/csgo/example.dem.gz"
        payload = json.dumps({"payload": {"download_url": SIGNED_URL}}).encode()
        signing, use_signing = self.mock_transport(200, payload)
        with use_signing:
            self.assertEqual(faceit_history._signed(resource), SIGNED_URL)
            with self.assertRaises(ValidationError):
                faceit_history._download(resource)
        self.assertEqual(json.loads(signing.requests[0].data), {"resource_url": resource})
        self.assertEqual(len(signing.requests), 1)

    def test_gzip_archive_is_detected_from_bytes(self):
        demo = faceit_history.CS2_MAGIC + b"fixture"
        _, use_download = self.mock_transport(200, gzip.compress(demo))
        with use_download:
            tmp, digest, size = faceit_history._download(SIGNED_URL)
        self.addCleanup(Path(tmp.name).unlink)
        with tmp:
            self.assertEqual(tmp.read(), demo)
        self.assertEqual((digest, size), (hashlib.sha256(demo).hexdigest(), len(demo)))

    @override_settings(DEMO_MAX_UPLOAD_BYTES=32)
    def test_gzip_failures_delete_partial_demo(self):
        for data, exc in (
            (gzip.compress(faceit_history.CS2_MAGIC + b"x" * 64), ValueError),
            (gzip.compress(faceit_history.CS2_MAGIC)[:-2], EOFError),
            (gzip.compress(b"not a demo"), ValueError),
            (b"not an archive", ValueError),
        ):
            with self.subTest(exc=exc), TemporaryDirectory() as folder:
                transport, use_download = self.mock_transport(200, data)
                with use_download, mock.patch.object(faceit_history.tempfile, "NamedTemporaryFile",
                                                     side_effect=lambda **kw: NamedTemporaryFile(dir=folder, **kw)):
                    with self.assertRaises(exc):
                        faceit_history._download(SIGNED_URL)
                self.assertEqual(list(Path(folder).iterdir()), [])
                self.assertTrue(transport.response.closed)

    def test_membership_finished_status_and_download_scope_are_required(self):
        match = {"status": "ONGOING", "teams": {"team": {"roster": [{"player_id": "player"}]}},
                 "demo_url": [RESOURCE_URL]}
        with mock.patch.object(faceit_history, "_api_json", return_value=match), \
                mock.patch.object(faceit_history, "_open_faceit") as transport:
            with self.assertRaisesMessage(ValidationError, "You did not play"):
                faceit_history._demo_url("other", MID)
            with self.assertRaisesMessage(ValidationError, "FACEIT has no demo"):
                faceit_history._demo_url("player", MID)
            transport.assert_not_called()
        for code in (401, 403):
            transport, use_transport = self.mock_transport(code)
            with self.subTest(code=code), use_transport, self.assertRaises(ValidationError) as caught:
                faceit_history._signed(RESOURCE_URL)
            self.assertEqual(caught.exception.detail["code"], "downloads_scope")
            self.assertTrue(transport.response.closed)

    def test_redirects_never_open_a_second_connection_and_clean_up_download(self):
        destinations = ("https://other.faceit-cdn.net/next?signature=private", "https://outside.example.test/next")
        for code in (301, 302, 303, 307, 308):
            for location in destinations:
                with self.subTest(code=code, location=location), TemporaryDirectory() as folder:
                    transport, use_transport = self.mock_transport(code, location=location)
                    with use_transport, mock.patch.object(faceit_history.tempfile, "NamedTemporaryFile",
                                                          side_effect=lambda **kw: NamedTemporaryFile(dir=folder, **kw)):
                        with self.assertRaises(urllib.error.HTTPError):
                            faceit_history._download(SIGNED_URL)
                    self.assertEqual(list(Path(folder).iterdir()), [])
                    self.assertEqual(len(transport.requests), 1)
                    self.assertTrue(transport.response.closed)
        transport, use_transport = self.mock_transport(302, location=destinations[0])
        with use_transport, self.assertRaises(ValidationError) as caught:
            faceit_history._signed(RESOURCE_URL)
        self.assertNotIn("signature", str(caught.exception))
        self.assertEqual(len(transport.requests), 1)


@override_settings(FACEIT_API_KEY="k", FACEIT_DOWNLOADS_TOKEN="")
class FaceitImportGuards(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("fi", email="fi@example.com", password="x" * 12, faceit_id="fid-1")
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        p = mock.patch("matches.faceit_history.history", return_value=[{"faceit_match_id": MID, "finished_at": 123}])
        self.history = p.start()
        self.addCleanup(p.stop)

    def post(self):
        return self.c.post(f"/api/v1/faceit/matches/{MID}/import")

    def automatic_post(self):
        return self.c.post(f"/api/v1/faceit/matches/{MID}/import", {"automatic": True}, format="json")

    def automatic_enabled(self):
        return self.c.get("/api/v1/faceit/matches?sparse=1").json()["auto_import_enabled"]

    def test_native_data_only_profile_omits_download_action(self):
        endpoint = "/api/v1/faceit/matches?sparse=1"
        with override_settings(FACEIT_LEGACY_DOWNLOADS=True):
            self.assertTrue(self.c.get(endpoint).json()["downloads_available"])
        with override_settings(FACEIT_LEGACY_DOWNLOADS=False):
            self.assertFalse(self.c.get(endpoint).json()["downloads_available"])
            with override_settings(FACEIT_DOWNLOADS_TOKEN="dedicated"):
                self.assertTrue(self.c.get(endpoint).json()["downloads_available"])

    @override_settings(FACEIT_DOWNLOADS_TOKEN="dedicated", FACEIT_AUTO_IMPORT_ENABLED=True)
    def test_automatic_never_backfills_or_downloads_already_matched_games(self):
        self.history.return_value = [{"faceit_match_id": MID, "finished_at": 123},
                                     {"faceit_match_id": "1-11111111-1111-1111-1111-111111111111", "finished_at": 124}]
        with mock.patch("matches.faceit_history._demo_url") as sign:
            self.assertEqual(self.automatic_post().status_code, 409)
            self.history.return_value.pop()
            with mock.patch("matches.faceit_history.pair_rows", side_effect=lambda u, rows: rows[0].update(match_id=1)):
                self.assertEqual(self.automatic_post().json(), {"state": "done"})
            sign.assert_not_called()

    def test_automatic_requires_both_explicit_server_enablement_and_dedicated_token(self):
        with override_settings(FACEIT_AUTO_IMPORT_ENABLED=False, FACEIT_DOWNLOADS_TOKEN="dedicated"):
            self.assertFalse(self.automatic_enabled())
            self.assertEqual(self.automatic_post().status_code, 403)
        with override_settings(FACEIT_AUTO_IMPORT_ENABLED=True):
            self.assertFalse(self.automatic_enabled())
            self.assertEqual(self.automatic_post().status_code, 403)
        with mock.patch("matches.faceit_history._demo_url", return_value=SIGNED_URL) as sign, \
                mock.patch("matches.faceit_history.threading.Thread"):
            self.assertEqual(self.post().status_code, 202)
        sign.assert_called_once_with(self.u.faceit_id, MID)

    @override_settings(FACEIT_DOWNLOADS_TOKEN="dedicated", FACEIT_AUTO_IMPORT_ENABLED=True)
    def test_downloads_denial_pauses_automatic_posts_without_blocking_manual_import(self):
        for status in (401, 403):
            with self.subTest(status=status):
                cache.clear()
                self.assertTrue(self.automatic_enabled())
                details = {"status": "FINISHED", "teams": {"team": {"roster": [{"player_id": self.u.faceit_id}]}},
                           "demo_url": [RESOURCE_URL]}
                transport = _MockHTTPS(status)
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), faceit_history._NoRedirect, transport)
                with mock.patch.object(faceit_history, "_api_json", return_value=details), \
                        mock.patch.object(faceit_history, "_faceit_http", opener):
                    response = self.automatic_post()
                self.assertEqual((response.status_code, response.json()["code"]), (400, "downloads_scope"))
                self.assertFalse(self.automatic_enabled())
                self.history.reset_mock()
                with mock.patch("matches.faceit_history._demo_url", return_value=SIGNED_URL) as sign, \
                        mock.patch("matches.faceit_history.threading.Thread"):
                    response = self.automatic_post()
                    self.assertEqual((response.status_code, response.json()["code"]), (403, "auto_import_unavailable"))
                    self.history.assert_not_called()
                    sign.assert_not_called()
                    self.assertEqual(self.post().status_code, 202)
                    sign.assert_called_once_with(self.u.faceit_id, MID)
                self.assertFalse(self.automatic_enabled())
                with override_settings(FACEIT_DOWNLOADS_TOKEN="new-dedicated"):
                    self.assertTrue(self.automatic_enabled())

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
        r = self.c.get("/api/v1/faceit/matches?sparse=1")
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

    def test_previous_version_import_blocks_duplicate_request(self):
        from .faceit_history import _state_key

        cache.set(_state_key(self.u.pk, MID), "importing", 60)
        with mock.patch("matches.faceit_history._demo_url") as sign:
            response = self.post()
        self.assertEqual((response.status_code, response.json()), (202, {"state": "importing"}))
        sign.assert_not_called()

    def test_malformed_match_id_is_rejected_before_reserving(self):
        with mock.patch("matches.faceit_history._state_key") as key, \
                mock.patch("matches.faceit_history.history") as history:
            for mid in MALFORMED_IDS:
                with self.subTest(mid=mid):
                    response = self.c.post(f"/api/v1/faceit/matches/{mid}/import")
                    self.assertEqual(response.status_code, 404)
        key.assert_not_called()
        history.assert_not_called()

    def test_uppercase_match_id_uses_canonical_reservation(self):
        from .faceit_history import _state_key

        cache.set(_state_key(self.u.pk, MID), "importing", 60)
        response = self.c.post(f"/api/v1/faceit/matches/{MID.upper()}/import")
        self.assertEqual((response.status_code, response.json()), (202, {"state": "importing"}))

    def test_uppercase_provider_and_cached_history_share_import_state(self):
        from .faceit_history import _history_key, _state_key

        self.history.side_effect = history
        history_key = _history_key(self.u.faceit_id)
        with mock.patch("matches.faceit_history._stats", return_value=[{
            "stats": {"Match Id": MID.upper(), "Score": "13/8"}
        }]) as stats, mock.patch("matches.faceit_history._demo_url", return_value="https://x") as sign, \
                mock.patch("matches.faceit_history.threading.Thread"):
            self.assertEqual(self.post().status_code, 202)
            rows = cache.get(history_key)
            self.assertEqual(rows[0]["faceit_match_id"], MID)
            rows[0]["faceit_match_id"] = MID.upper()
            cache.set(history_key, rows, 60)
            response = self.c.get("/api/v1/faceit/matches?sparse=1")
        row = response.json()["results"][0]
        self.assertEqual((row["faceit_match_id"], row["import_state"]), (MID, "importing"))
        self.assertEqual(_state_key(self.u.id, MID.upper()), _state_key(self.u.id, MID))
        stats.assert_called_once_with(self.u.faceit_id)
        sign.assert_called_once_with(self.u.faceit_id, MID)

    def test_incomplete_history_refreshes_old_cache_and_still_allows_demo_import(self):
        self.history.side_effect = history
        cache.set(f"faceit-history:{self.u.faceit_id}", [{
            "faceit_match_id": MID, "map": "", "score": [0, 0], "won": False,
            "kills": 0, "deaths": 0, "assists": 0, "adr": None, "finished_at": 0,
        }], 60)
        with mock.patch.object(faceit_history, "_stats", return_value=[{"stats": {"Match Id": MID}}]) as stats, \
                mock.patch.object(faceit_history, "_demo_url", return_value="https://x") as authorize, \
                mock.patch.object(faceit_history.threading, "Thread"):
            legacy = self.c.get("/api/v1/faceit/matches")
            self.assertEqual((legacy.status_code, legacy.json()["results"]), (200, []))
            response = self.c.get("/api/v1/faceit/matches?sparse=1")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["results"], [{
                "faceit_match_id": MID, "map": "", "score": None, "won": None,
                "kills": None, "deaths": None, "assists": None, "adr": None, "finished_at": None,
                "match_id": None, "import_state": None, "import_error": "",
            }])
            self.assertEqual(self.post().status_code, 202)
        stats.assert_called_once_with(self.u.faceit_id)
        authorize.assert_called_once_with(self.u.faceit_id, MID)

    def test_history_handles_malformed_values_and_keeps_reported_zeros(self):
        self.history.side_effect = history
        broken_id, zero_id, unknown_id, won_id = (
            f"1-00000000-0000-0000-0000-{n:012x}" for n in range(1, 5)
        )
        malformed, zeros, no_result, win = (
            {"Match Id": broken_id, "Map": None, "Score": "13/NA", "Result": "0", "Kills": "-1",
             "Deaths": True, "Assists": "1.5", "ADR": "Infinity", "Match Finished At": "253402300800000"},
            {"Match Id": zero_id, "Map": "de_mirage", "Score": "0/0", "Result": 0, "Kills": "0.0",
             "Deaths": 0, "Assists": 0.0, "Match Finished At": "1760000000123"},
            {"Match Id": unknown_id, "Score": "13/2", "Result": "?", "Kills": "NaN", "Match Finished At": 0},
            {"Match Id": won_id, "Score": "2/13", "Result": "1", "ADR": "0.0"},
        )
        provider_items = [None, {"stats": None}, {"stats": {"Kills": 4}}]
        provider_items += [{"stats": {"Match Id": mid}} for mid in MALFORMED_IDS]
        provider_items += [{"stats": s} for s in (malformed, zeros, no_result, win)]
        with mock.patch.object(faceit_history, "_stats", return_value=provider_items):
            broken, empty, unknown, won = history(self.u.faceit_id)
            legacy = self.c.get("/api/v1/faceit/matches")
        self.assertEqual(broken, {
            "faceit_match_id": broken_id, "map": "", "score": None, "won": False, "kills": None,
            "deaths": None, "assists": None, "adr": None, "finished_at": None,
        })
        self.assertEqual(empty, {
            "faceit_match_id": zero_id, "map": "de_mirage", "score": [0, 0], "won": False, "kills": 0,
            "deaths": 0, "assists": 0, "adr": None, "finished_at": 1760000000,
        })
        self.assertEqual(legacy.json()["results"], [
            {**empty, "match_id": None, "import_state": None, "import_error": ""},
        ])
        for field in ("score", "won", "kills", "finished_at"):
            self.assertIsNone(unknown[field])
        self.assertEqual(won["score"], [13, 2])
        self.assertIs(won["won"], True)
        self.assertEqual(won["adr"], 0.0)

    @mock.patch("matches.faceit_history._download")
    @mock.patch("matches.faceit_history.threading.Thread")
    @mock.patch("matches.faceit_history._demo_url", return_value="https://x")
    def test_background_import_preserves_authorized_link_before_thread_starts(self, url, thread, download):
        from .faceit_history import _state_key

        self.assertEqual(self.post().status_code, 202)
        args = thread.call_args.kwargs
        url.assert_called_once_with("fid-1", MID)
        self.assertEqual(args["args"][:4], (self.u.pk, "fid-1", MID, "https://x"))
        self.assertEqual(cache.get(_state_key(self.u.pk, MID)), args["args"][4])
        User.objects.filter(pk=self.u.pk).update(faceit_id="replacement")
        with mock.patch("matches.faceit_history.connections.close_all") as close:
            args["target"](*args["args"])
        close.assert_called_once_with()
        download.assert_not_called()
        self.assertEqual(cache.get(_state_key(self.u.pk, MID)), "faceit_link_changed")

    def test_signing_failure_releases_reservation_and_allows_retry(self):
        from rest_framework.exceptions import ValidationError
        from .faceit_history import _state_key

        key = _state_key(self.u.pk, MID)
        cache.set(key, "failed", 60)
        with mock.patch("matches.faceit_history._demo_url", side_effect=ValidationError({
            "code": "downloads_scope", "detail": "Use manual upload.",
        })):
            response = self.post()
        self.assertEqual((response.status_code, response.json()["code"]), (400, "downloads_scope"))
        self.assertEqual(cache.get(key), "failed")
        with mock.patch("matches.faceit_history._demo_url", return_value="https://x"), \
                mock.patch("matches.faceit_history.threading.Thread") as thread:
            self.assertEqual(self.post().status_code, 202)
        thread.return_value.start.assert_called_once()

    def test_background_download_rejects_redirect_without_ingesting_or_leaking_link(self):
        key = faceit_history._state_key(self.u.pk, MID)
        reservation = ("importing", "fixture")
        cache.set(key, reservation, 60)
        transport = _MockHTTPS(302, location="https://outside.example.test/next?signature=private")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), faceit_history._NoRedirect, transport)
        with (
            mock.patch.object(faceit_history, "_faceit_http", opener),
            mock.patch.object(faceit_history, "_ingest") as ingest,
            mock.patch.object(faceit_history.connections, "close_all"),
            self.assertLogs(faceit_history.__name__, level="WARNING") as logs,
        ):
            faceit_history._import(self.u.pk, self.u.faceit_id, MID, SIGNED_URL, reservation)
        ingest.assert_not_called()
        self.assertEqual(cache.get(key), "failed")
        self.assertEqual(len(transport.requests), 1)
        self.assertNotIn("signature", "\n".join(logs.output))

    def test_launch_failure_releases_reservation_without_leaking_exception(self):
        from .faceit_history import _state_key

        with mock.patch("matches.faceit_history._demo_url", return_value="https://x"), \
                mock.patch("matches.faceit_history.threading.Thread") as thread:
            thread.return_value.start.side_effect = [RuntimeError("internal details"), None]
            response = self.post()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn(b"internal details", response.content)
            self.assertIsNone(cache.get(_state_key(self.u.pk, MID)))
            self.assertEqual(self.post().status_code, 202)

    def test_expired_worker_cannot_ingest_or_overwrite_new_reservation(self):
        from .faceit_history import _finish_import, _import, _state_key

        key = _state_key(self.u.pk, MID)
        old = ("importing", "old-owner")
        new = ("importing", "new-owner")
        cache.set(key, old, 60)
        tmp = NamedTemporaryFile(delete=False)
        path = Path(tmp.name)
        self.addCleanup(path.unlink, missing_ok=True)

        def replace_reservation(_url):
            cache.set(key, new, 60)
            return tmp, "a" * 64, 1

        with mock.patch("matches.faceit_history.connections.close_all"), \
                mock.patch("matches.faceit_history._download", side_effect=replace_reservation) as download, \
                mock.patch("matches.faceit_history._ingest") as ingest:
            _import(self.u.pk, "fid-1", MID, "https://x", old)
            _import(self.u.pk, "fid-1", MID, "https://x", old)
        download.assert_called_once_with("https://x")
        ingest.assert_not_called()
        self.assertFalse(path.exists())
        _finish_import(self.u.pk, key, old, "failed")
        self.assertEqual(cache.get(key), new)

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


@override_settings(FACEIT_API_KEY="fixture")
class FaceitImportConcurrencyTests(TransactionTestCase):
    def test_overlapping_requests_use_one_slot_and_one_worker(self):
        from . import faceit_history

        user = User.objects.create_user("parallel", email="parallel@example.test", faceit_id="parallel-faceit")
        key = faceit_history._state_key(user.pk, MID)
        keys = [key, f"faceit-imports:u{user.pk}", "faceit-imports:all"]
        cache.delete_many(keys)
        self.addCleanup(cache.delete_many, keys)
        signing = Event()
        unblock = Event()

        def sign(*_args):
            signing.set()
            if not unblock.wait(10):
                raise TimeoutError("test did not release the signing request")
            return "https://example.test/signed"

        def post():
            try:
                client = APIClient()
                client.force_authenticate(user)
                response = client.post(f"/api/v1/faceit/matches/{MID}/import")
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool, \
                mock.patch.object(faceit_history, "history", return_value=[{"faceit_match_id": MID}]) as history, \
                mock.patch.object(faceit_history, "_demo_url", side_effect=sign) as signed, \
                mock.patch.object(faceit_history, "threading") as thread:
            first = pool.submit(post)
            try:
                self.assertTrue(signing.wait(5))
                second = pool.submit(post)
                self.assertEqual(second.result(timeout=5), (202, {"state": "importing"}))
            finally:
                unblock.set()
            self.assertEqual(first.result(timeout=5), (202, {"state": "importing"}))
        history.assert_called_once()
        signed.assert_called_once_with("parallel-faceit", MID)
        thread.Thread.return_value.start.assert_called_once()
        self.assertEqual(cache.get(f"faceit-imports:u{user.pk}"), 1)
        self.assertEqual(cache.get("faceit-imports:all"), 1)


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

    def post(self, auth, mid=MID):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .faceit_history import CS2_MAGIC

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=auth)
        return client.post("/api/v1/render/demos", {"faceit_match_id": mid,
                           "file": SimpleUploadedFile("test.dem", CS2_MAGIC + b"demo")}, format="multipart")

    def test_malformed_match_id_is_rejected_before_provider_lookup(self):
        with mock.patch("matches.faceit_history._api_json") as provider:
            for mid in MALFORMED_IDS:
                with self.subTest(mid=mid):
                    self.assertEqual(self.post("Agent test-operator", mid).status_code, 400)
        provider.assert_not_called()
        self.dispatch.assert_not_called()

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
