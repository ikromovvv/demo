import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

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

    def test_local_steam_loop_checks_the_provider_and_releases_db_connections(self):
        stop, discover, close_connections = Mock(), Mock(), Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = True
        faceit.steam_history_loop(stop, discover, close_connections, interval=120)
        discover.assert_called_once_with()
        stop.wait.assert_called_once_with(120)
        self.assertEqual(close_connections.call_count, 2)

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
