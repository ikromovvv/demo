import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from scripts import native_faceit as faceit


class LocalProfileTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(faceit, "DATA", folder))

    def test_separate_downloads_opt_in(self):
        values = json.dumps(dict.fromkeys(faceit.FIELDS, "test")).encode()
        with patch.object(faceit, "decrypt", side_effect=[values, values, b"dedicated"]):
            api = faceit.api_config()
            self.assertEqual(api["FACEIT_LEGACY_DOWNLOADS"], "0")
            self.assertNotIn("FACEIT_AUTO_IMPORT_ENABLED", api)
            (faceit.DATA / "downloads.dpapi").touch()
            enabled = faceit.api_config()
            self.assertEqual(enabled["FACEIT_AUTO_IMPORT_ENABLED"], "1")
            self.assertEqual(enabled["FACEIT_DOWNLOADS_TOKEN"], "dedicated")
            self.assertEqual(enabled["FACEIT_API_KEY"], "test")

    def test_direct_launch_rebuilds_isolated_environment(self):
        with (patch.dict(os.environ, DATABASE_URL="postgres://external", DJANGO_SETTINGS_MODULE="external"),
              patch("scripts.native.load_secret", return_value="example"),
              patch.object(faceit, "decrypt", return_value=json.dumps(dict.fromkeys(faceit.FIELDS, "test")))):
            api = faceit.isolated_env()
        self.assertTrue(api["DATABASE_URL"].startswith("sqlite:///"))
        self.assertEqual(api["DJANGO_SETTINGS_MODULE"], "config.settings")
        self.assertEqual(api["DJANGO_LOAD_DOTENV"], "0")
        self.assertEqual(api["REDIS_URL"], "")

    def test_provider_opt_ins_survive_the_isolated_faceit_child(self):
        from scripts import native

        with patch.dict(os.environ, {
            "DEMOLENS_NATIVE_EMAIL": "1", "EMAIL_HOST": "smtp.test", "EMAIL_HOST_PASSWORD": "example",
            "DEMOLENS_NATIVE_TELEGRAM": "1", "TELEGRAM_BOT_TOKEN": "example", "TELEGRAM_BOT_USERNAME": "example_bot",
            "DEMOLENS_NATIVE_STEAM": "1", "STEAM_WEB_API_KEY": "example", "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED": "1",
        }, clear=True):
            child, _ = native.runtime_env(faceit.DATA, "example")
        with (patch.dict(os.environ, child, clear=True), patch("scripts.native.load_secret", return_value="example"),
              patch.object(faceit, "decrypt", return_value=json.dumps(dict.fromkeys(faceit.FIELDS, "test")))):
            api = faceit.isolated_env()
        for field in ("EMAIL_HOST_PASSWORD", "TELEGRAM_BOT_TOKEN", "STEAM_WEB_API_KEY", "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED"):
            self.assertEqual(api[field], child[field])
        self.assertEqual(api["EMAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend")

    def test_only_permitted_values_and_fixed_local_url(self):
        data = dict.fromkeys(faceit.FIELDS, "dummy")
        with patch.object(faceit, "decrypt", return_value=json.dumps(data)):
            profile = faceit.api_config()
        self.assertEqual(profile["FACEIT_REDIRECT_URI"], "https://localhost:3000/api/v1/auth/faceit/callback")
        self.assertEqual(profile["DJANGO_DEBUG"], "0")
        for invalid in ({}, dict(data, DATABASE_URL="other"), dict(data, FACEIT_CLIENT_SECRET="")):
            with patch.object(faceit, "decrypt", return_value=json.dumps(invalid)), self.assertRaises(ValueError):
                faceit.api_config()

    def test_faceit_enrollment_stays_in_credentialed_native_api(self):
        from scripts import native

        enrollment = native.FACEIT_ENROLLMENT
        marker = "FACEIT_NATIVE_BACKGROUND_SCHEDULER"
        ambient = {enrollment: "17,23", "FACEIT_AUTO_IMPORT_ENABLED": "1", "FACEIT_DOWNLOADS_TOKEN": "discard", marker: "1"}
        values = json.dumps(dict.fromkeys(faceit.FIELDS, "fixture"))
        with patch.dict(os.environ, ambient, clear=True):
            ordinary, web = native.runtime_env(faceit.DATA, "fixture")
            child, faceit_web = native.runtime_env(faceit.DATA, "fixture", faceit=True)
        self.assertNotIn(enrollment, ordinary)
        self.assertNotIn(enrollment, web)
        self.assertEqual(web, faceit_web)
        self.assertEqual(child[enrollment], "17,23")
        self.assertNotIn("FACEIT_DOWNLOADS_TOKEN", child)
        self.assertNotIn("FACEIT_AUTO_IMPORT_ENABLED", child)
        self.assertNotIn(marker, child)

        with (patch.dict(os.environ, child, clear=True), patch("scripts.native.load_secret", return_value="fixture"),
              patch.object(faceit, "decrypt", side_effect=[values, values, b"dedicated"])):
            disabled = faceit.isolated_env()
            self.assertNotIn(enrollment, disabled)
            self.assertNotIn(marker, disabled)
            (faceit.DATA / "downloads.dpapi").touch()
            api = faceit.isolated_env()
        self.assertEqual(api[enrollment], "17,23")
        self.assertEqual(api["FACEIT_AUTO_IMPORT_ENABLED"], "1")
        self.assertEqual(api["CELERY_TASK_ALWAYS_EAGER"], "1")
        self.assertEqual(api[marker], "1")

        with (patch.dict(os.environ, {**child, enrollment: "0,invalid"}, clear=True),
              patch("scripts.native.load_secret", return_value="fixture"),
              patch.object(faceit, "decrypt", side_effect=[values, b"dedicated"])):
            self.assertNotIn(marker, faceit.isolated_env())

    def test_provider_loop_checks_and_releases_db_connections_after_failure(self):
        stop, discover, close_connections = Mock(), Mock(), Mock()
        stop.is_set.return_value = False
        stop.wait.side_effect = [False, True]
        discover.side_effect = [RuntimeError("provider transport data"), None]
        with self.assertLogs(faceit.__name__, level="WARNING") as logs:
            faceit.provider_loop(stop, discover, close_connections, 120, "Steam")
        self.assertEqual(logs.output, [f"WARNING:{faceit.__name__}:Local Steam sync could not complete"])
        self.assertEqual(discover.call_args_list, [call(), call()])
        self.assertEqual(stop.wait.call_args_list, [call(120), call(120)])
        self.assertEqual(close_connections.call_count, 4)

    def test_faceit_polls_shared_scheduler_only_with_credential_and_enrollment(self):
        stop, schedule, close_connections = Mock(), Mock(), Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = True
        active = dict(STEAM_HISTORY_AUTO_DISCOVERY_ENABLED=False, FACEIT_AUTO_IMPORT_ENABLED=True, FACEIT_API_KEY="fixture",
                      FACEIT_DOWNLOADS_TOKEN="fixture-downloads", FACEIT_BACKGROUND_USER_IDS=(17,))
        with (patch.dict(sys.modules, {"matches.provider_sync": SimpleNamespace(schedule_faceit=schedule)}),
              patch.object(faceit, "Thread") as thread):
            for missing, value in (("FACEIT_API_KEY", ""), ("FACEIT_DOWNLOADS_TOKEN", ""),
                                   ("FACEIT_AUTO_IMPORT_ENABLED", False), ("FACEIT_BACKGROUND_USER_IDS", ())):
                faceit.start_provider_workers(stop, SimpleNamespace(**{**active, missing: value}), close_connections)
            thread.assert_not_called()
            faceit.start_provider_workers(stop, SimpleNamespace(**active), close_connections)
            thread.return_value.start.assert_called_once_with()
            self.assertEqual(thread.call_args.kwargs["name"], "faceit-background")
            self.assertTrue(thread.call_args.kwargs["daemon"])
            schedule.assert_not_called()
            thread.call_args.kwargs["target"](*thread.call_args.kwargs["args"])
        schedule.assert_called_once_with()
        stop.wait.assert_called_once_with(300)

    def test_https_only_exposes_callback(self):
        app, response = Mock(), Mock()
        handle = faceit.callback_only(app)
        valid = dict(HTTP_HOST="localhost:3000", REQUEST_METHOD="GET", PATH_INFO=faceit.CALLBACK)
        for invalid in (dict(valid, HTTP_HOST="example.org"), dict(valid, REQUEST_METHOD="POST"),
                        dict(valid, PATH_INFO="/admin/")):
            self.assertEqual(handle(invalid, response), [b""])
            self.assertEqual(response.call_args.args[0], "404 Not Found")
        app.assert_not_called()
        handle(valid, response)
        app.assert_called_once()
        self.assertEqual(app.call_args.args[0]["wsgi.url_scheme"], "https")
