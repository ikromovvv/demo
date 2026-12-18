"""Run the DemoLens API and web app on loopback without containers."""

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener
import venv

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "services" / "core-api"
WEB = ROOT / "apps" / "web"
DATA = ROOT / "out" / "native"
VENV = DATA / ".venv"
WINDOWS = os.name == "nt"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
NEXT = WEB / "node_modules" / "next" / "dist" / "bin" / "next"
HOST = "127.0.0.1"
API_PORT, WEB_PORT = 18000, 13000
API_URL = f"http://{HOST}:{API_PORT}"
WEB_URL = f"http://{HOST}:{WEB_PORT}"
READY_PATH = "/api/v1/ready"
HTTP = build_opener(ProxyHandler({}))
PROVIDER_FIELDS = {
    "EMAIL": ("EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "EMAIL_USE_TLS", "DEFAULT_FROM_EMAIL"),
    "TELEGRAM": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_USERNAME", "TELEGRAM_WEBHOOK_SECRET"),
    "STEAM": ("STEAM_WEB_API_KEY", "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED"),
}
FACEIT_ENROLLMENT = "FACEIT_BACKGROUND_USER_IDS"


def load_secret(data):
    path = data / "django-secret"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        secret = path.read_text(encoding="ascii").strip()
    else:
        secret = secrets.token_hex(48)
        with os.fdopen(descriptor, "w", encoding="ascii") as key:
            key.write(secret + "\n")
    if len(secret) != 96:
        raise RuntimeError(f"The native Django key at {path} is incomplete.")
    return secret


def runtime_env(data, secret, *, providers=PROVIDER_FIELDS, use_saved=False, faceit=False):
    # Keep OS and terminal essentials without inheriting app settings or credentials.
    essentials = {"PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT",
                  "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                  "LANG", "LC_ALL", "TERM"}
    base = {key: value for key, value in os.environ.items() if key.upper() in essentials}
    api = dict(base, DJANGO_LOAD_DOTENV="0", DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DEBUG="1",
               DJANGO_SECRET_KEY=secret, DJANGO_ALLOWED_HOSTS=HOST,
               DATABASE_URL="sqlite:///" + quote((data / "db.sqlite3").as_posix(), safe="/:"),
               MEDIA_ROOT=str(data / "media"), REDIS_URL="", CELERY_TASK_ALWAYS_EAGER="1",
               CORS_ALLOWED_ORIGINS=WEB_URL, PUBLIC_API_URL=WEB_URL, FRONTEND_URL=WEB_URL,
               AI_ENABLED="0", EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
               TRUST_FORWARDED_FOR="0", DEMO_RETENTION_DAYS="0", CITO_PUBLIC_DEMO="1")
    # Keep providers off unless explicitly enabled, including on the FACEIT child re-launch.
    keys = ("EMAIL_HOST", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "S3_BUCKET", "SENTRY_DSN",
            "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "TELEGRAM_BOT_TOKEN", "STEAM_WEB_API_KEY",
            "FACEIT_CLIENT_ID", "FACEIT_CLIENT_SECRET", "FACEIT_API_KEY", "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET", "DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET",
            "RENDER_AGENT_TOKEN", "METRICS_TOKEN")
    api.update(dict.fromkeys(keys, ""))
    for provider in providers:
        flag = f"DEMOLENS_NATIVE_{provider}"
        fields = PROVIDER_FIELDS[provider]
        if os.environ.get(flag) == "1":
            configured = {key: os.environ[key] for key in fields if key in os.environ}
        elif use_saved and WINDOWS and os.environ.get(flag) != "0":
            if __package__:
                from .native_credentials import load
            else:
                from native_credentials import load
            source = "smtp" if provider == "EMAIL" else provider.lower()
            configured = {key: value for key, value in load(data, source).items() if key in fields}
            if not configured:
                continue
        else:
            if os.environ.get(flag) == "0":
                api[flag] = "0"
            continue
        if not configured.get(fields[0], "").strip():
            raise ValueError(f"Set {fields[0]} before enabling {flag}.")
        if provider == "EMAIL":
            if configured.get("EMAIL_HOST_PASSWORD") and configured.get("EMAIL_USE_TLS", "1") != "1":
                raise ValueError("Native SMTP authentication requires EMAIL_USE_TLS=1.")
            api["EMAIL_BACKEND"] = "django.core.mail.backends.smtp.EmailBackend"
        if provider == "TELEGRAM" and not configured.get("TELEGRAM_BOT_USERNAME", "").lstrip("@").strip():
            raise ValueError("Set TELEGRAM_BOT_USERNAME before enabling Telegram.")
        api[flag] = "1"
        api.update(configured)
        api.update(DJANGO_DEBUG="0", SECURE_SSL_REDIRECT="0", SECURE_HSTS_SECONDS="0")
    if faceit and (enrolled := os.environ.get(FACEIT_ENROLLMENT)):
        api[FACEIT_ENROLLMENT] = enrolled
    # Uploads go directly to Django. Next's rewrites still serve relative media links.
    web = dict(base, NODE_ENV="development", NEXT_TELEMETRY_DISABLED="1",
               NEXT_PUBLIC_API_URL=API_URL + "/api/v1", API_PROXY_TARGET=API_URL)
    return api, web


def setup():
    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    if not npm or not shutil.which("node"):
        raise RuntimeError("Install Node.js 22 LTS with npm and reopen the terminal.")
    if not PYTHON.is_file():
        venv.create(VENV, with_pip=True)
    excluded = {key for fields in PROVIDER_FIELDS.values() for key in fields} | {FACEIT_ENROLLMENT}
    install_env = {key: value for key, value in os.environ.items() if key.upper() not in excluded}
    subprocess.run([str(PYTHON), "-m", "pip", "install", "-r", "requirements.txt"],
                   cwd=API, env=install_env, check=True)
    subprocess.run([npm, "ci"], cwd=WEB, env=install_env, check=True)


def telegram_poll():
    if not PYTHON.is_file() or not (DATA / "db.sqlite3").is_file():
        raise RuntimeError("Start the native API before running Telegram polling.")
    api, _ = runtime_env(DATA, load_secret(DATA), providers=("TELEGRAM",), use_saved=True)
    if not api.get("TELEGRAM_BOT_TOKEN"):
        raise ValueError("Configure the native Telegram credential first.")
    subprocess.run([str(PYTHON), "manage.py", "telegram_poll"], cwd=API, env=api, check=True)


def check():
    for origin in (API_URL, WEB_URL):
        with HTTP.open(origin + READY_PATH, timeout=5) as response:
            report = json.load(response)
        if report.get("status") != "ok" or report.get("database_vendor") != "sqlite":
            raise RuntimeError(f"{origin + READY_PATH} did not report a ready SQLite API.")
    with HTTP.open(WEB_URL + "/", timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"The web homepage returned HTTP {response.status}.")
    print(f"Ready: {WEB_URL}", flush=True)


def spawn(command, *, cwd, env):
    process_group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS
                     else {"start_new_session": True})
    return subprocess.Popen(command, cwd=cwd, env=env, **process_group)


def stop(process):
    if WINDOWS:
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def ensure_running(processes):
    for name, process in processes.items():
        status = process.poll()
        if status is not None:
            raise RuntimeError(f"{name} exited with status {status}. See the logs above.")


def up(*, smoke=False, faceit=False):
    if faceit and (smoke or not WINDOWS):
        raise RuntimeError("The local FACEIT profile requires Windows and cannot run during smoke tests.")
    for port in (API_PORT, WEB_PORT):
        with socket.socket() as listener:
            if WINDOWS:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind((HOST, port))
            except OSError as exc:
                raise RuntimeError(f"{HOST}:{port} is unavailable. Close the process using it and retry.") from exc
    if not PYTHON.is_file() or not NEXT.is_file():
        setup()
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Install Node.js 22 LTS and reopen the terminal.")
    (DATA / "media").mkdir(parents=True, exist_ok=True)
    secret = load_secret(DATA)
    isolated, web_env = runtime_env(DATA, secret, providers=())
    api_env = isolated if smoke else runtime_env(DATA, secret, use_saved=True, faceit=faceit)[0]
    manage = [str(PYTHON), "manage.py"]
    if smoke:
        subprocess.run([str(PYTHON), "-I", "-B", "-m", "demolens_parser", "parse-local-check"],
                       cwd=API, env=api_env, check=True, timeout=30)
    subprocess.run([*manage, "migrate", "--noinput"], cwd=API, env=isolated, check=True)
    processes = {}
    try:
        command = [*manage, "runserver", f"{HOST}:{API_PORT}", "--noreload"]
        if faceit:
            command = [str(PYTHON), str(ROOT / "scripts/native_faceit.py")]
        processes["API"] = spawn(command, cwd=API, env=api_env)
        processes["Web"] = spawn([node, str(NEXT), "dev", "--hostname", HOST, "--port", str(WEB_PORT)],
                                 cwd=WEB, env=web_env)
        deadline = time.monotonic() + 120
        while True:
            ensure_running(processes)
            try:
                check()
                break
            except (URLError, TimeoutError) as exc:
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Startup timed out. Last check: {exc}") from exc
                time.sleep(1)
        if smoke:
            sample_url = WEB_URL + "/matches/sample"
            with HTTP.open(sample_url, timeout=30) as response:
                if response.status != 200 or response.geturl() != sample_url:
                    raise RuntimeError("The sample match did not return HTTP 200 at its expected URL.")
            ensure_running(processes)
            print("DemoLens native smoke passed.", flush=True)
            return
        while True:
            ensure_running(processes)
            time.sleep(1)
    finally:
        for process in reversed(processes.values()):
            stop(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "up-faceit", "setup", "check", "smoke", "telegram-poll"), nargs="?", default="up")
    action = parser.parse_args().action
    try:
        if action == "up-faceit":
            up(faceit=True)
        elif action == "smoke":
            up(smoke=True)
        else:
            {"up": up, "setup": setup, "check": check, "telegram-poll": telegram_poll}[action]()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"DemoLens native: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
