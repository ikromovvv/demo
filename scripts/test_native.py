import os
from pathlib import Path, PureWindowsPath
import socket
import stat
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, call, patch
from urllib.error import URLError

from scripts import native


class NativeTests(unittest.TestCase):
    provider_env = {
        "EMAIL_HOST": "smtp.test", "EMAIL_HOST_USER": "local", "EMAIL_HOST_PASSWORD": "example-only",
        "EMAIL_PORT": "2525", "DEFAULT_FROM_EMAIL": "test@example.test", "EMAIL_BACKEND": "untrusted.Backend",
        "TELEGRAM_BOT_TOKEN": "example-token", "TELEGRAM_BOT_USERNAME": "DemoLensTestBot",
        "TELEGRAM_WEBHOOK_SECRET": "example-webhook", "STEAM_WEB_API_KEY": "example-key",
        "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED": "1", "STEAM_SESSION_COOKIE": "forbidden",
    }

    def test_provider_access_is_explicit_api_only_and_not_in_smoke(self):
        with patch.dict(os.environ, self.provider_env, clear=True):
            isolated, web = native.runtime_env(native.DATA, "example")
            self.assertFalse(any(isolated.get(key) for key in self.provider_env if key != "EMAIL_BACKEND"))
            os.environ["DEMOLENS_NATIVE_TELEGRAM"] = "1"
            bot, _ = native.runtime_env(native.DATA, "example")
            self.assertEqual(bot["TELEGRAM_BOT_TOKEN"], "example-token")
            self.assertFalse(bot["EMAIL_HOST_PASSWORD"] or bot["STEAM_WEB_API_KEY"])
            os.environ.update(DEMOLENS_NATIVE_EMAIL="1", DEMOLENS_NATIVE_STEAM="1")
            active, active_web = native.runtime_env(native.DATA, "example")
            smoke, _ = native.runtime_env(native.DATA, "example", providers=())
        self.assertEqual(smoke, isolated)
        self.assertEqual(active_web, web)
        self.assertFalse(set(web) & self.provider_env.keys())
        self.assertEqual(active["EMAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(active["DJANGO_DEBUG"], "0")
        self.assertNotIn("STEAM_SESSION_COOKIE", active)
        for fields in native.PROVIDER_FIELDS.values():
            for field in fields:
                self.assertEqual(active.get(field), self.provider_env.get(field))

    def test_saved_telegram_only_reaches_the_opted_in_api(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True), \
                patch.object(native, "WINDOWS", True), \
                patch("scripts.native_credentials.load", side_effect=lambda _, provider: {
                    "TELEGRAM_BOT_TOKEN": "fixture-bot", "TELEGRAM_BOT_USERNAME": "fixturebot",
                    "UNEXPECTED_SECRET": "forbidden",
                } if provider == "telegram" else {}):
            api, web = native.runtime_env(Path(directory), "example", use_saved=True)
            self.assertEqual(api["TELEGRAM_BOT_TOKEN"], "fixture-bot")
            self.assertNotIn("UNEXPECTED_SECRET", api)
            self.assertNotIn("TELEGRAM_BOT_TOKEN", web)
            os.environ["DEMOLENS_NATIVE_TELEGRAM"] = "0"
            disabled, _ = native.runtime_env(Path(directory), "example", use_saved=True)
            self.assertEqual(disabled["TELEGRAM_BOT_TOKEN"], "")

    def test_reject_incomplete_or_unsafe_native_providers(self):
        with patch.dict(os.environ, {"DEMOLENS_NATIVE_TELEGRAM": "1", "TELEGRAM_BOT_TOKEN": "example"}, clear=True):
            with self.assertRaisesRegex(ValueError, "TELEGRAM_BOT_USERNAME"):
                native.runtime_env(native.DATA, "example")
        with patch.dict(os.environ, {**self.provider_env, "DEMOLENS_NATIVE_EMAIL": "1", "EMAIL_USE_TLS": "0"}, clear=True):
            with self.assertRaisesRegex(ValueError, "EMAIL_USE_TLS"):
                native.runtime_env(native.DATA, "example")

    def test_polling_is_separate_and_receives_only_telegram(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(native, "DATA", Path(directory)),
            patch.object(native, "PYTHON", Mock(is_file=Mock(return_value=True))),
            patch.dict(os.environ, self.provider_env, clear=True),
            patch.object(subprocess, "run") as run,
        ):
            (native.DATA / "db.sqlite3").touch()
            with self.assertRaisesRegex(ValueError, "Telegram credential"):
                native.telegram_poll()
            run.assert_not_called()
            os.environ.update(DEMOLENS_NATIVE_TELEGRAM="1", DEMOLENS_NATIVE_EMAIL="1", DEMOLENS_NATIVE_STEAM="1")
            native.telegram_poll()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][-1], "telegram_poll")
        api = run.call_args.kwargs["env"]
        self.assertEqual(api["TELEGRAM_BOT_TOKEN"], "example-token")
        self.assertFalse(api["EMAIL_HOST_PASSWORD"] or api["STEAM_WEB_API_KEY"])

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


class NativeSmokeTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(native, "DATA", data))
        self.enterContext(patch.object(native, "PYTHON", Mock(is_file=Mock(return_value=True))))
        self.enterContext(patch.object(native, "NEXT", Mock(is_file=Mock(return_value=True))))
        self.enterContext(patch.object(native, "API_PORT", 0))
        self.enterContext(patch.object(native, "WEB_PORT", 0))
        self.enterContext(patch.object(native, "runtime_env", return_value=({}, {})))
        self.enterContext(patch.object(native.shutil, "which", return_value="node"))
        self.run_command = self.enterContext(patch.object(subprocess, "run"))
        self.api = Mock(poll=Mock(return_value=None))
        self.web = Mock(poll=Mock(return_value=None))
        self.spawn = self.enterContext(patch.object(native, "spawn", side_effect=[self.api, self.web]))
        self.stop = self.enterContext(patch.object(native, "stop"))

    def test_smoke_dispatch_probes_parser_migrates_and_checks_http(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.return_value = b'{"status": "ok", "database_vendor": "sqlite"}'
        response.geturl.return_value = native.WEB_URL + "/matches/sample"
        with (
            patch.object(native.sys, "argv", ["native.py", "smoke"]),
            patch.object(native.HTTP, "open", return_value=response) as open_http,
            patch("builtins.print"),
        ):
            self.assertEqual(native.main(), 0)
        self.assertEqual(self.run_command.call_args_list, [
            call([str(native.PYTHON), "-I", "-B", "-m", "demolens_parser", "parse-local-check"],
                 cwd=native.API, env={}, check=True, timeout=30),
            call([str(native.PYTHON), "manage.py", "migrate", "--noinput"],
                 cwd=native.API, env={}, check=True),
        ])
        self.assertEqual(open_http.call_args_list, [
            call(native.API_URL + native.READY_PATH, timeout=5),
            call(native.WEB_URL + native.READY_PATH, timeout=5),
            call(native.WEB_URL + "/", timeout=10),
            call(native.WEB_URL + "/matches/sample", timeout=30),
        ])
        self.assertEqual(self.stop.call_args_list, [call(self.web), call(self.api)])

    def test_busy_port_does_not_spawn_or_stop_any_process(self):
        with socket.socket() as listener:
            listener.bind((native.HOST, 0))
            listener.listen()
            busy_port = listener.getsockname()[1]
            with patch.object(native, "WEB_PORT", busy_port):
                with self.assertRaisesRegex(RuntimeError, "unavailable"):
                    native.up(smoke=True)
        self.run_command.assert_not_called()
        self.spawn.assert_not_called()
        self.stop.assert_not_called()

    def test_failed_parser_probe_does_not_start_services(self):
        self.run_command.side_effect = subprocess.CalledProcessError(1, ["parse-local-check"])
        with self.assertRaises(subprocess.CalledProcessError):
            native.up(smoke=True)
        self.run_command.assert_called_once()
        self.spawn.assert_not_called()
        self.stop.assert_not_called()

    def test_cleans_both_services_on_readiness_timeout(self):
        with (
            patch.object(native, "check", side_effect=URLError("offline")),
            patch.object(native.time, "monotonic", side_effect=[0, 120]),
        ):
            with self.assertRaisesRegex(RuntimeError, "Startup timed out"):
                native.up(smoke=True)
        self.assertEqual(self.stop.call_args_list, [call(self.web), call(self.api)])

    def test_cleans_both_services_if_sample_redirects_to_login(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.geturl.return_value = native.WEB_URL + "/login"
        with patch.object(native, "check"), patch.object(native.HTTP, "open", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "sample match"):
                native.up(smoke=True)
        self.assertEqual(self.stop.call_args_list, [call(self.web), call(self.api)])


if __name__ == "__main__":
    unittest.main()
