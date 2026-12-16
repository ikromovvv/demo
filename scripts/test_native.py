import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, call, patch

from scripts import native


class NativeTests(unittest.TestCase):
    def test_windows_checkout_path_and_provider_isolation(self):
        production = {
            "PATH": "keep",
            "DATABASE_URL": "postgres://production",
            "REDIS_URL": "redis://production",
            "DJANGO_SETTINGS_MODULE": "production",
            "DJANGO_LOAD_DOTENV": "1",
            "DJANGO_SECRET_KEY": "production-secret",
            "AI_ENABLED": "1",
            "ANTHROPIC_API_KEY": "provider-secret",
            "S3_BUCKET": "production-bucket",
            "FACEIT_CLIENT_SECRET": "provider-secret",
            "EMAIL_HOST": "smtp.production",
            "MEDIA_ROOT": "production-media",
            "API_PROXY_TARGET": "https://production.example",
            "NEXT_PUBLIC_API_URL": "https://production.example/api/v1",
            "NODE_OPTIONS": "--require /unwanted.js",
        }
        data = PureWindowsPath("C:/Users/Test User/Projects/Demo #1/out/native")
        with patch.dict(os.environ, production, clear=True):
            api, web = native.runtime_env(data, "local-secret")
        self.assertEqual(api["PATH"], "keep")
        self.assertEqual(api["DATABASE_URL"],
                         "sqlite:///C:/Users/Test%20User/Projects/Demo%20%231/out/native/db.sqlite3")
        self.assertEqual(api["MEDIA_ROOT"], str(data / "media"))
        self.assertEqual(api["DJANGO_LOAD_DOTENV"], "0")
        self.assertEqual(api["DJANGO_SETTINGS_MODULE"], "config.settings")
        self.assertEqual(api["DJANGO_SECRET_KEY"], "local-secret")
        self.assertEqual(api["DJANGO_ALLOWED_HOSTS"], "127.0.0.1")
        self.assertEqual(api["CELERY_TASK_ALWAYS_EAGER"], "1")
        self.assertEqual(api["AI_ENABLED"], "0")
        self.assertEqual(api["EMAIL_BACKEND"], "django.core.mail.backends.console.EmailBackend")
        for key in ("REDIS_URL", "S3_BUCKET", "FACEIT_CLIENT_SECRET", "EMAIL_HOST"):
            self.assertEqual(api[key], "")
        self.assertNotIn("ANTHROPIC_API_KEY", api)
        self.assertNotIn("NODE_OPTIONS", web)
        self.assertEqual(web["API_PROXY_TARGET"], native.API_URL)
        self.assertEqual(web["NEXT_PUBLIC_API_URL"], native.API_URL + "/api/v1")
        self.assertEqual(api["CORS_ALLOWED_ORIGINS"], native.WEB_URL)

    def test_django_key_is_private_and_survives_restarts(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            first = native.load_secret(data)
            self.assertEqual(native.load_secret(data), first)
            self.assertEqual((data / "django-secret").read_text().strip(), first)
            if not native.WINDOWS:
                self.assertEqual(stat.S_IMODE((data / "django-secret").stat().st_mode), 0o600)
            other = data / "another-checkout"
            other.mkdir()
            self.assertNotEqual(native.load_secret(other), first)

    def test_check_rejects_non_native_api(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"status": "ok", "database_vendor": "postgresql"}'
        with patch.object(native.HTTP, "open", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "ready SQLite API"):
                native.check()

    def test_check_uses_direct_api_and_web_proxy(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.return_value = b'{"status": "ok", "database_vendor": "sqlite"}'
        with patch.object(native.HTTP, "open", return_value=response) as open_http, patch("builtins.print"):
            native.check()
        self.assertEqual(open_http.call_args_list, [
            call(native.API_URL + native.READY_PATH, timeout=5),
            call(native.WEB_URL + native.READY_PATH, timeout=5),
            call(native.WEB_URL + "/", timeout=10),
        ])

    def test_stops_api_when_web_fails_to_start(self):
        api = Mock()
        with (
            TemporaryDirectory() as directory,
            patch.object(native, "socket"),
            patch.object(native, "PYTHON", Mock(is_file=Mock(return_value=True))),
            patch.object(native, "NEXT", Mock(is_file=Mock(return_value=True))),
            patch.object(native, "DATA", Path(directory)),
            patch.object(native, "runtime_env", return_value=({}, {})),
            patch.object(native.shutil, "which", return_value="node"),
            patch.object(subprocess, "run"),
            patch.object(native, "spawn", side_effect=[api, OSError("web startup error")]),
            patch.object(native, "stop") as stop,
        ):
            with self.assertRaisesRegex(OSError, "web startup error"):
                native.up()
        stop.assert_called_once_with(api)


if __name__ == "__main__":
    unittest.main()
