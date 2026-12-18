"""DemoLens render agent: polls the API for clip jobs and renders them with CS2 + HLAE.

Config comes from the environment or services/render-agent/.env:
  API_URL             e.g. http://localhost:8000/api/v1
  RENDER_AGENT_TOKEN  OPTIONAL operator shared secret (render farm). Without it the agent links itself to a DemoLens
                      account with the device flow: it prints a code, you enter it in Settings -> Desktop agents.
  AGENT_NAME          shown in the admin / device list
  DEMOLENS_LANG       optional console language override
  DEMO_IMPORT_ENABLED set to 1 to opt in to automatic FACEIT demo import
  DEMO_WATCH_DIR      absolute folder for imports when enabled

Run:  python agent.py          (loops; Ctrl+C to stop)
      python agent.py --once   (one job at most, then exit)
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import math
import os
import re
import socket
import stat
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Iterable
from contextlib import ExitStack, contextmanager
from functools import cache
from importlib.util import find_spec
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import agent_locale
import autostart
import secure_store
import studio
import worker

FROZEN = bool(getattr(sys, "frozen", False))  # built with PyInstaller (packaging/build.ps1)
WINDOWLESS = sys.stdout is None or sys.stderr is None
HERE = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent


def load_env() -> None:
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


# The renderer reads its paths at import time. Tests that import the agent
# should not also load the real machine's .env into their process.
if __name__ == "__main__":
    load_env()

from record_clip import (  # noqa: E402
    CS2_EXE, HLAE_DIR, WORK_ROOT, RenderError, cs2_running, find_tool, join_clips, output_size, render_clip,
    validate_rendered_video,
)

DEMO_CACHE = WORK_ROOT / "demos"
OUT_DIR = WORK_ROOT / "out"
POLL_SECONDS = 5
ALIVE_SECONDS = 60  # how often a job in progress tells the server it is still being worked on
STATS_FILE = WORK_ROOT / "worker-stats.jsonl"
DEMO_CACHE_MAX_BYTES = int(float(os.environ.get("DEMO_CACHE_MAX_GB", "30")) * 1024 ** 3)
DEFAULT_CLIP_MAX_BYTES = 300 * 1024 * 1024
FACEIT_MATCH_ID = re.compile(r"1-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I | re.ASCII)
MAX_DEMO_RESPONSE_BYTES = 16 * 1024


def _demo_file_signature(info: os.stat_result) -> tuple[int, int, int, int, int]:
    if (not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("Expected a regular demo file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@cache
def _windows_demo_api():
    import ctypes
    from ctypes import wintypes

    class BasicInfo(ctypes.Structure):
        _fields_ = [
            ("created", ctypes.c_int64), ("accessed", ctypes.c_int64),
            ("written", ctypes.c_int64), ("changed", ctypes.c_int64),
            ("attributes", wintypes.DWORD),
        ]

    class FileInfo(ctypes.Structure):
        _fields_ = [
            ("attributes", wintypes.DWORD), ("created", wintypes.FILETIME),
            ("accessed", wintypes.FILETIME), ("written", wintypes.FILETIME),
            ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD),
            ("size_low", wintypes.DWORD), ("links", wintypes.DWORD),
            ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD),
        ]

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    create = api.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    close = api.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    get_basic = api.GetFileInformationByHandleEx
    get_basic.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    get_file = api.GetFileInformationByHandle
    get_file.argtypes = (wintypes.HANDLE, ctypes.POINTER(FileInfo))
    return create, close, get_basic, get_file, BasicInfo, FileInfo


def _open_windows_demo(path: str, flags: int) -> int:
    import ctypes
    import msvcrt

    create, close, *_ = _windows_demo_api()
    # GENERIC_READ, share read/write/delete, OPEN_EXISTING, open the reparse point itself.
    handle = create(path, 0x80000000, 7, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, flags | os.O_BINARY)
    except OSError:
        close(handle)
        raise


def _open_demo_file(path: str, flags: int) -> int:
    if os.name == "nt":
        return _open_windows_demo(path, flags)
    # A swap to a FIFO between lstat and open must not block the scanner.
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))


def _demo_handle_signature(fd: int) -> tuple[int, int, int, int, int]:
    info = os.fstat(fd)
    if os.name != "nt":
        return _demo_file_signature(info)
    _demo_file_signature(info)  # Reject nonregular files before requesting Win32 file metadata.
    import ctypes
    import msvcrt

    _, _, get_basic, get_file, BasicInfo, FileInfo = _windows_demo_api()
    handle = msvcrt.get_osfhandle(fd)
    basic = BasicInfo()
    file = FileInfo()
    if not get_basic(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic)) or not get_file(handle, ctypes.byref(file)):
        raise ctypes.WinError(ctypes.get_last_error())
    if basic.attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError("Expected a regular demo file")
    if basic.changed <= 0:
        raise OSError("Demo filesystem cannot report the file change time")
    # Win32 times are 100-ns intervals since 1601. ChangeTime is distinct from creation time.
    mtime_ns = (basic.written - 116444736000000000) * 100
    file_index = (file.index_high << 32) | file.index_low
    size = (file.size_high << 32) | file.size_low
    return file.volume, file_index, size, mtime_ns, basic.changed


def _demo_path_signature(path: Path) -> tuple[int, int, int, int, int]:
    info = path.lstat()
    signature = _demo_file_signature(info)
    if os.name != "nt":
        return signature
    fd = _open_windows_demo(os.fspath(path), os.O_RDONLY)
    try:
        return _demo_handle_signature(fd)
    finally:
        os.close(fd)


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


VERSION = "0.8.11"
DEVICE_FILE = WORK_ROOT / "device.json"  # refresh token, encrypted at rest (secure_store.py)


def resolve_tool(name: str) -> str | None:
    try:
        return find_tool(name)
    except (RenderError, OSError, KeyError):
        return None


def _post(url: str, body: dict, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _error(e: urllib.error.HTTPError) -> str:
    try:
        return json.load(e).get("error", "")
    except Exception:  # noqa: BLE001
        return ""


class DeviceRelinkRequired(OSError):
    """The next agent startup must link a new device."""


class Api:
    def __init__(self, base: str, token: str, agent: str, *, uhd_v1: bool = False, lang: str = "en"):
        self.base, self.agent = base.rstrip("/"), agent
        self.token = token  # operator shared token; empty = device mode
        self.uhd_v1 = uhd_v1
        self.lang = lang
        self.device: dict = {}
        self._refresh_lock = threading.Lock()
        self._relink_required = False
        self._import_identity: tuple[str, str, str] | None = None
        if not token:
            self.device = self._load_device() or self._link_device()

    # --- device authorization (RFC 8628): the user approves a code on the website; no password ever reaches the agent ---
    def _load_device(self) -> dict:
        dev, protected = secure_store.load_with_protection(DEVICE_FILE)
        if dev and not protected:
            if secure_store.available() or stat.S_IMODE(DEVICE_FILE.stat().st_mode) != 0o600:
                secure_store.save(DEVICE_FILE, dev)
        return dev

    @staticmethod
    def _device_credentials(tok: dict) -> dict:
        access, refresh, ttl = tok["access_token"], tok["refresh_token"], tok["expires_in"]
        if (not all(isinstance(value, str) and value and all("!" <= ch <= "~" for ch in value)
                    for value in (access, refresh))
                or type(ttl) not in (int, float) or not math.isfinite(ttl) or ttl <= 0):
            raise ValueError("Invalid device credentials")
        return {"access": access, "refresh": refresh, "expires_at": time.time() + ttl - min(60, ttl / 2)}

    def _save_device(self, tok: dict) -> None:
        dev = self._device_credentials(tok)
        secure_store.save(DEVICE_FILE, dev)
        self.device = dev

    def _discard_device_file(self) -> None:
        try:
            DEVICE_FILE.unlink(missing_ok=True)
        except OSError:
            log(f"Could not clear saved device credentials. Remove {DEVICE_FILE} before restarting the agent.")

    def _require_relink(self) -> DeviceRelinkRequired:
        return DeviceRelinkRequired(agent_locale.message(self.lang, "relink"))

    def _link_device(self) -> dict:
        import platform

        if WINDOWLESS:
            detail = agent_locale.message(self.lang, "link_console")
            log(detail)
            raise SystemExit(detail)

        c = _post(self.base + "/auth/device/code", {"name": self.agent, "os": platform.system().lower(), "version": VERSION})
        log(agent_locale.message(self.lang, "link", url=c["verification_uri"], code=c["user_code"]))
        deadline, interval = time.time() + c["expires_in"], c["interval"]
        while time.time() < deadline:
            time.sleep(interval)
            try:
                self._save_device(_post(self.base + "/auth/device/token", {"device_code": c["device_code"]}))
                log(agent_locale.message(self.lang, "link_done"))
                return self.device
            except urllib.error.HTTPError as e:
                err = _error(e)
                if err == "slow_down":
                    interval += 5
                elif err != "authorization_pending":
                    break
        raise SystemExit(agent_locale.message(self.lang, "link_expired"))

    def _refresh(self, rejected: str | None = None) -> None:
        with self._refresh_lock:
            if self._relink_required:
                raise self._require_relink()
            dev = self.device
            if rejected is not None:
                if rejected != f"Device {dev['access']}":
                    return  # another caller has already replaced the rejected access token
            elif time.time() < dev["expires_at"]:
                return

            # If the server may have rotated this token, sending it again can revoke the device.
            try:
                tok = _post(self.base + "/auth/device/refresh", {"refresh_token": dev["refresh"]})
                replacement = self._device_credentials(tok)
                self.device = replacement
                try:
                    secure_store.save(DEVICE_FILE, replacement)
                except (OSError, ValueError):
                    self._discard_device_file()
                    log("Refreshed device credentials could not be saved. The agent will need linking after restart.")
            except urllib.error.HTTPError as error:
                if error.code == 429:
                    raise  # the throttle runs before token rotation
                error.close()
                self._relink_required = True
                self._discard_device_file()
                raise self._require_relink() from None
            except KeyboardInterrupt:
                # A completed rotation can still authenticate cleanup calls in this process.
                self._relink_required = self.device is dev
                self._discard_device_file()
                raise
            except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, OverflowError,
                    RecursionError) as error:
                reason = error.reason if isinstance(error, urllib.error.URLError) else error
                if isinstance(reason, (socket.gaierror, ConnectionRefusedError)):
                    raise  # no connection was established
                self._relink_required = True
                self._discard_device_file()
                raise self._require_relink() from None

    @property
    def headers(self) -> dict:
        if self.token:
            return {"Authorization": f"Agent {self.token}"}
        if self._relink_required:
            raise self._require_relink()
        if time.time() >= self.device["expires_at"]:
            self._refresh()
        return {"Authorization": f"Device {self.device['access']}"}

    def _open(self, path: str, data: bytes | Iterable[bytes] | None = None,
              headers: dict | None = None, timeout: int = 60):
        request_headers = headers or {}
        if "Authorization" not in request_headers:
            request_headers = {**self.headers, **request_headers}
        req = urllib.request.Request(self.base + path, data=data, headers=request_headers,
                                     method="POST" if data is not None else "GET")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403) or self.token or not isinstance(data, (bytes, type(None))):
                raise
            e.close()
            self._refresh(req.headers["Authorization"])
            req.headers["Authorization"] = self.headers["Authorization"]
            return urllib.request.urlopen(req, timeout=timeout)

    def heartbeat(self, state: str) -> None:
        if self.token:
            return
        body = {"version": VERSION, "state": state, **self.render_capabilities()}
        try:
            import psutil  # optional

            body.update(cpu=psutil.cpu_percent(), ram=psutil.virtual_memory().percent)
        except ImportError:
            pass
        self.post_json("/render/heartbeat", body)

    def post_json(self, path: str, body: dict) -> dict:
        with self._open(path, json.dumps(body).encode(), {"Content-Type": "application/json"}) as r:
            return json.load(r)

    def render_capabilities(self) -> dict[str, bool]:
        pillow = find_spec("PIL") is not None
        return {
            "studio_v1": pillow,
            "multi_match_v1": True,
            "format_4_3": True,
            "stretched_v1": True,
            "victim_pov_v1": True,
            "square_v1": True,
            "uhd_v1": self.can_render_uhd(),
            "hud_i18n_v1": pillow and studio.supports_localized_hud(),
            "hud_palette_v1": pillow,
            "branding_v1": pillow,
            "logo_mark_v1": pillow,
        }

    def claim(self) -> dict | None:
        return self.post_json("/render/claim", {"agent": self.agent, **self.render_capabilities()})["job"]

    def can_render_uhd(self) -> bool:
        return self.uhd_v1 and worker.uhd_disk_available(WORK_ROOT)

    def download_demo(self, job: dict, *, source_index: int | None = None) -> Path:
        sha, size = job.get("demo_sha256"), job.get("demo_size")
        if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
            raise RenderError("invalid demo SHA-256")
        if type(size) is not int or size <= 0:
            raise RenderError("invalid demo size")
        DEMO_CACHE.mkdir(parents=True, exist_ok=True)
        dest = DEMO_CACHE / f"{sha}.dem"
        if dest.is_file() and dest.stat().st_size == size:
            with dest.open("rb") as cached:
                if hashlib.file_digest(cached, "sha256").hexdigest() == sha:
                    return dest
        log(f"downloading demo {sha[:10]} ({size / 1e6:.0f} MB)")
        path = f"/render/jobs/{job['id']}/demo"
        if source_index is not None:
            path += f"?source={source_index}"
        etag = f'"{sha}"'
        digest = hashlib.sha256()
        received = 0
        tmp = None
        try:
            with ExitStack() as staging:
                output = None
                for attempt in range(3):
                    if attempt:
                        time.sleep(attempt)
                    offset = received if 0 < received < size else 0
                    options = {"headers": {"Range": f"bytes={offset}-", "If-Range": etag}} if offset else {}
                    try:
                        response = self._open(path, timeout=600, **options)
                    except urllib.error.HTTPError as error:
                        error.close()
                        raise
                    except DeviceRelinkRequired:
                        raise
                    except (OSError, http.client.HTTPException):
                        if attempt == 2:
                            raise
                        continue

                    with response:
                        status = getattr(response, "status", 200)
                        headers = getattr(response, "headers", None)
                        lengths = headers.get_all("Content-Length") if headers is not None else None
                        if status == 206:
                            if (not offset or headers is None or headers.get_all("ETag") != [etag]
                                    or headers.get_all("Content-Range") != [f"bytes {offset}-{size - 1}/{size}"]):
                                raise RenderError(f"demo {sha[:10]} received an invalid partial response")
                        elif status == 200:
                            offset = 0
                            received = 0
                            digest = hashlib.sha256()
                        else:
                            raise RenderError(f"demo {sha[:10]} received an unexpected HTTP status")
                        if (lengths is not None or status == 206) and (
                                not lengths or len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0].strip())
                                or lengths[0].strip().lstrip("0") != str(size - offset)):
                            raise RenderError(f"demo {sha[:10]} Content-Length did not match the expected size")
                        if output is None:
                            output = staging.enter_context(NamedTemporaryFile(dir=DEMO_CACHE, suffix=".part", delete=False))
                            tmp = Path(output.name)
                        elif not offset:
                            output.seek(0)
                            output.truncate()
                        while True:
                            try:
                                chunk = response.read(min(1 << 20, size - received + 1))
                            except http.client.IncompleteRead as error:
                                chunk = error.partial
                                interrupted = True
                            except (OSError, http.client.HTTPException):
                                if attempt == 2:
                                    raise
                                interrupted = True
                                break
                            else:
                                interrupted = False
                            if len(chunk) > size - received:
                                raise RenderError(f"demo {sha[:10]} exceeded the expected size")
                            if chunk:
                                output.write(chunk)
                                digest.update(chunk)
                                received += len(chunk)
                            if interrupted or not chunk:
                                break
                        if received == size and not interrupted:
                            if digest.hexdigest() != sha:
                                raise RenderError(f"demo {sha[:10]} did not match the expected size and SHA-256")
                            break
                else:
                    raise RenderError(f"demo {sha[:10]} did not match the expected size and SHA-256")
            tmp.replace(dest)
            tmp = None
            return dest
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    log(f"could not remove {tmp}. Close any programs using it, then remove it manually.")

    def complete(self, job_id: int, mp4: Path, duration: float) -> None:
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in (("agent", self.agent), ("duration_s", f"{duration:.2f}")):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.mp4"\r\n'
                     f"Content-Type: video/mp4\r\n\r\n".encode())
        head = b"".join(parts)
        tail = f"\r\n--{boundary}--\r\n".encode()
        with mp4.open("rb") as source:
            size = os.fstat(source.fileno()).st_size
            headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
                       "Content-Length": str(len(head) + size + len(tail))}

            def body() -> Iterable[bytes]:
                yield head
                remaining = size
                while remaining:
                    chunk = source.read(min(remaining, 256 * 1024))
                    if not chunk:
                        raise OSError("Rendered video was truncated during upload")
                    remaining -= len(chunk)
                    yield chunk
                yield tail

            authorization = ""

            def send() -> None:
                nonlocal authorization
                authorization = self.headers["Authorization"]
                source.seek(0)
                with self._open(f"/render/jobs/{job_id}/complete", body(),
                                {**headers, "Authorization": authorization}, timeout=600):
                    pass

            try:
                send()
            except urllib.error.HTTPError as error:
                if self.token or error.code not in (401, 403):
                    raise
                error.close()
                self._refresh(authorization)
                send()

    @staticmethod
    def _open_import(url: str, headers: dict, *, data: Iterable[bytes] | None = None, timeout: int = 60):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        request = urllib.request.Request(url, headers=headers, data=data,
                                         method="POST" if data is not None else "GET")
        return urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout)

    @staticmethod
    def _normalized_import_base(base: str) -> str:
        try:
            parts = urllib.parse.urlsplit(base)
            port = parts.port
            host = parts.hostname
            if (parts.scheme not in ("http", "https") or not host or parts.username is not None
                    or parts.query or parts.fragment):
                raise ValueError
        except ValueError:
            raise OSError("Invalid demo import server") from None
        if ":" in host:
            host = f"[{host}]"
        default_port = 443 if parts.scheme == "https" else 80
        if port is not None and port != default_port:
            host += f":{port}"
        return urllib.parse.urlunsplit((parts.scheme, host, parts.path.rstrip("/"), "", ""))

    def _import_credentials(self, authorization: str | None = None) -> tuple[str, str, str]:
        """Resolve scope for the exact server and authorization used by the upload."""
        base = self.base
        normalized = self._normalized_import_base(base)
        authorization = authorization if authorization is not None else self.headers["Authorization"]
        if authorization.startswith("Agent "):
            principal = "operator"
        elif authorization.startswith("Device "):
            cached = self._import_identity
            if cached is not None and cached[:2] == (base, authorization):
                return base, authorization, cached[2]
            with self._open_import(base + "/auth/device/self", {"Authorization": authorization}) as response:
                payload = response.read(MAX_DEMO_RESPONSE_BYTES + 1)
            if len(payload) > MAX_DEMO_RESPONSE_BYTES:
                raise OSError("Invalid demo import device identity")
            try:
                identity = json.loads(payload)
            except (ValueError, RecursionError):
                raise OSError("Invalid demo import device identity") from None
            if not isinstance(identity, dict) or not all(
                type(identity.get(field)) is int and identity[field] > 0
                for field in ("account_id", "device_id")
            ):
                raise OSError("Invalid demo import device identity")
            principal = "account:" + str(identity["account_id"])
        else:
            raise OSError("Invalid demo import authorization")
        scope = hashlib.sha256(f"{normalized}\0{principal}".encode()).hexdigest()
        if principal != "operator":
            self._import_identity = (base, authorization, scope)
        return base, authorization, scope

    def import_scope(self) -> str:
        return self._import_credentials()[2]

    def send_demo(self, path: Path, faceit_match_id: str, *, expected_scope: str | None = None,
                  expected_sha256: str | None = None,
                  expected_signature: tuple[int, int, int, int, int] | None = None) -> dict:
        """Stream multipart from an open demo without writing a second copy."""
        if not FACEIT_MATCH_ID.fullmatch(faceit_match_id):
            raise ValueError("Invalid FACEIT match ID")
        suffix = path.name.lower()
        if suffix.endswith(".dem.zst"):
            filename = "demo.dem.zst"
        elif suffix.endswith(".dem"):
            filename = "demo.dem"
        else:
            raise ValueError("Unsupported demo file extension")
        boundary = uuid.uuid4().hex
        head = (f'--{boundary}\r\nContent-Disposition: form-data; name="faceit_match_id"\r\n\r\n{faceit_match_id.lower()}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        expected = _demo_path_signature(path)
        if expected_signature is not None and expected != expected_signature:
            raise OSError("Demo file no longer matches the import reservation")
        with open(path, "rb", opener=_open_demo_file) as source:
            size = expected[2]
            headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
                       "Content-Length": str(len(head) + size + len(tail))}

            def check_source() -> None:
                if (_demo_handle_signature(source.fileno()) != expected
                        or _demo_path_signature(path) != expected):
                    raise OSError("Demo changed during upload")

            def body() -> Iterable[bytes]:
                digest = hashlib.sha256() if expected_sha256 is not None else None
                yield head
                remaining = size
                while remaining:
                    chunk = source.read(min(remaining, 256 * 1024))
                    if _demo_handle_signature(source.fileno()) != expected:
                        raise OSError("Demo changed during upload")
                    if not chunk:
                        raise OSError("Demo was truncated during upload")
                    remaining -= len(chunk)
                    if digest is not None:
                        digest.update(chunk)
                    yield chunk
                check_source()
                if digest is not None and digest.hexdigest() != expected_sha256:
                    raise OSError("Demo content no longer matches the import reservation")
                yield tail

            authorization = ""

            def send() -> dict:
                nonlocal authorization
                check_source()
                source.seek(0)
                authorization = self.headers["Authorization"]
                if expected_scope is None:
                    response_context = self._open("/render/demos", body(),
                                                  {**headers, "Authorization": authorization}, timeout=900)
                else:
                    base, authorization, scope = self._import_credentials(authorization)
                    if scope != expected_scope:
                        raise OSError("Demo import account changed")
                    check_source()
                    response_context = self._open_import(base + "/render/demos",
                                                         {**headers, "Authorization": authorization},
                                                         data=body(), timeout=900)
                with response_context as response:
                    payload = response.read(MAX_DEMO_RESPONSE_BYTES + 1)
                if len(payload) > MAX_DEMO_RESPONSE_BYTES:
                    raise OSError("Demo upload acknowledgement was too large")
                try:
                    result = json.loads(payload)
                except (ValueError, RecursionError):
                    raise OSError("Invalid demo upload acknowledgement") from None
                if (not isinstance(result, dict)
                        or type(result.get("demo_id")) is not int or result["demo_id"] <= 0
                        or type(result.get("users")) is not int or result["users"] <= 0
                        or not isinstance(result.get("status"), str) or not result["status"].strip()):
                    raise OSError("Invalid demo upload acknowledgement")
                return result

            try:
                return send()
            except urllib.error.HTTPError as error:
                if self.token or error.code not in (401, 403):
                    raise
                with error:
                    rejection = error.read(4096)
                try:
                    details = json.loads(rejection)
                except (ValueError, RecursionError):
                    details = None
                if isinstance(details, dict) and details.get("code") in ("storage_quota", "faceit_link_changed"):
                    raise urllib.error.HTTPError(error.url, error.code, error.reason, error.headers,
                                                 io.BytesIO(rejection)) from None
                self._refresh(authorization)
                return send()

    def alive(self, job_id: int) -> None:
        self.post_json(f"/render/jobs/{job_id}/alive", {"agent": self.agent})

    def release(self, job_id: int) -> None:
        self.post_json(f"/render/jobs/{job_id}/release", {"agent": self.agent})

    def fail(self, job_id: int, error: str) -> str:
        return self.post_json(f"/render/jobs/{job_id}/fail", {"agent": self.agent, "error": error})["status"]


# FACEIT demos the user downloads in their own browser (match page -> "Download demo") land here;
# the agent hands them to the server, so no FACEIT credentials or cookies are ever shared.
FACEIT_FILE = re.compile(r"^(1-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}).*\.dem(\.zst)?$", re.I)
SEEN = WORK_ROOT / "imported-demos.json"
QUOTA_RETRY_SECONDS = 300
MAX_QUOTA_RETRY_SECONDS = 24 * 60 * 60


def _watch_folder_identity(folder: Path) -> tuple[tuple[int, int], ...]:
    if not folder.is_absolute() or folder == folder.parent or ".." in folder.parts:
        raise ValueError("An absolute folder below the filesystem root is required")
    if os.name == "nt" and (
        not re.fullmatch(r"[a-zA-Z]:", folder.drive) or any(":" in part for part in folder.parts[1:])
    ):
        raise ValueError("A local drive path is required")
    identities = []
    for part in (*reversed(folder.parents), folder):
        info = part.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Demo import folders cannot traverse links or reparse points")
        identities.append((info.st_dev, info.st_ino))
    return tuple(identities)


def _import_folder(worker_mode: bool) -> tuple[Path | None, str]:
    if worker_mode or os.environ.get("DEMO_IMPORT_ENABLED") != "1":
        return None, "demo_import_off"
    folder = Path(os.environ.get("DEMO_WATCH_DIR", ""))
    try:
        _watch_folder_identity(folder)
    except (OSError, ValueError):
        return None, "demo_import_invalid"
    return folder, "demo_import_on"


def _save_import_state(path: Path, state) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as out:
            tmp = Path(out.name)
            json.dump(state, out)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _watch_signature(path: Path) -> list[int] | None:
    try:
        return list(_demo_path_signature(path))
    except OSError:
        return None


def _import_retry_after(headers, now: float) -> int:
    from email.utils import parsedate_to_datetime
    import math

    value = headers.get("Retry-After", "") if headers else ""
    if not isinstance(value, str) or len(value) > 64:
        return 0
    value = value.strip()
    if value.isascii() and value.isdecimal():
        seconds = int(value)
    else:
        try:
            deadline = parsedate_to_datetime(value)
            if deadline.tzinfo is None:
                return 0
            seconds = math.ceil(deadline.timestamp() - now)
        except (ValueError, TypeError, OverflowError, OSError):
            return 0
    return min(max(0, seconds), MAX_QUOTA_RETRY_SECONDS)


def _import_error(error: urllib.error.HTTPError) -> tuple[bool, bool]:
    """Return whether to retry and whether the error was a quota refusal."""
    payload = None
    with error:
        if error.code in (400, 403):
            try:
                payload = json.loads(error.read(4096))
            except (ValueError, OSError, RecursionError, http.client.HTTPException):
                pass
    code = payload.get("code") if isinstance(payload, dict) else None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if error.code == 400:
        return code == "faceit_unavailable" or detail == "FACEIT is unavailable right now.", False
    if error.code == 403:
        return code not in ("permission_denied", "faceit_link_changed"), code == "storage_quota"
    return error.code in (401, 408, 425, 429) or error.code >= 500, False


_IMPORT_DIGEST_CACHE: dict[Path, tuple[tuple[int, ...], str]] = {}
_IMPORT_CANDIDATE = re.compile(rf"{FACEIT_MATCH_ID.pattern}:[0-9a-f]{{64}}", re.ASCII)
_IMPORT_SCOPE = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _import_fingerprint(path: Path, signature: list[int]) -> str:
    fingerprint = tuple(signature)
    cached = _IMPORT_DIGEST_CACHE.get(path)
    if cached is not None and cached[0] == fingerprint:
        return cached[1]
    with open(path, "rb", opener=_open_demo_file) as source:
        if list(_demo_handle_signature(source.fileno())) != signature:
            raise OSError("Demo changed before hashing")
        hasher = hashlib.sha256()
        remaining = signature[2]
        while remaining:
            block = source.read(min(remaining, 256 * 1024))
            if not block:
                raise OSError("Demo truncated during hashing")
            hasher.update(block)
            remaining -= len(block)
        if source.read(1):
            raise OSError("Demo grew during hashing")
        digest = hasher.hexdigest()
        if (list(_demo_handle_signature(source.fileno())) != signature
                or _watch_signature(path) != signature):
            raise OSError("Demo changed during hashing")
    _IMPORT_DIGEST_CACHE[path] = (fingerprint, digest)
    return digest


def _legacy_match_ids(names) -> set[str]:
    return {
        match.group(1).lower()
        for name in names
        if isinstance(name, str) and (match := FACEIT_FILE.fullmatch(name))
    }


def _read_import_json(path: Path, absent):
    def unique_keys(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate import history key")
        return result

    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except FileNotFoundError:
        return absent


def _load_import_history() -> dict:
    state = _read_import_json(SEEN, [])
    if isinstance(state, list) and all(isinstance(name, str) for name in state):
        # Legacy state identifies no owner and may refer to a browser alias.
        retries = _read_import_json(SEEN.with_suffix(".quota-retry.json"), {})
        if not isinstance(retries, dict):
            raise ValueError("Invalid legacy import retries")
        return {"version": 2, "legacy": sorted(_legacy_match_ids(state) | _legacy_match_ids(retries)),
                "entries": {}}

    if (not isinstance(state, dict) or state.get("version") != 2
            or not isinstance(state.get("entries"), dict) or not isinstance(state.get("legacy"), list)
            or not all(isinstance(mid, str) and FACEIT_MATCH_ID.fullmatch(mid) and mid == mid.lower()
                       for mid in state["legacy"])):
        raise ValueError("Invalid import history")
    for key, entry in state["entries"].items():
        if (not _IMPORT_CANDIDATE.fullmatch(key) or not isinstance(entry, dict)
                or not isinstance(entry.get("scope"), str) or not _IMPORT_SCOPE.fullmatch(entry["scope"])
                or type(entry.get("done")) is not bool or type(entry.get("delay")) is not int
                or not 0 <= entry["delay"] <= MAX_QUOTA_RETRY_SECONDS
                or type(entry.get("blocked_at")) not in (int, float)
                or not 0 <= entry["blocked_at"] <= 253402300799):
            raise ValueError("Invalid import entry")
    return state


def _lock_import_scan(lock) -> None:
    # A held file handle releases the OS lock even if the process exits unexpectedly.
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def import_downloads(api: Api, folder: Path) -> None:
    try:
        identity = _watch_folder_identity(folder)
    except (OSError, ValueError):
        return
    try:
        SEEN.parent.mkdir(parents=True, exist_ok=True)
        with SEEN.with_suffix(".lock").open("a+b") as lock:
            _lock_import_scan(lock)
            _scan_downloads(api, folder, identity)
    except OSError:
        log("FACEIT demo scan paused because the import history is unavailable")


def _scan_downloads(api: Api, folder: Path, identity: tuple[tuple[int, int], ...]) -> None:
    def folder_still_valid() -> bool:
        try:
            return _watch_folder_identity(folder) == identity
        except (OSError, ValueError):
            return False

    if not folder_still_valid():
        return
    try:
        state = _load_import_history()
    except (OSError, ValueError, RecursionError):
        log("FACEIT demo scan paused because the import history could not be read")
        return
    legacy, entries = set(state["legacy"]), state["entries"]
    try:
        paths = sorted(folder.iterdir())
    except OSError:
        return
    current_paths = set(paths)
    for path in _IMPORT_DIGEST_CACHE.keys() - current_paths:
        del _IMPORT_DIGEST_CACHE[path]

    scope = None
    for path in paths:
        match = FACEIT_FILE.fullmatch(path.name)
        if not match:
            continue
        match_id = match.group(1).lower()
        if match_id in legacy:
            continue
        if not folder_still_valid():
            return
        signature = _watch_signature(path)
        now = time.time()
        if signature is None or now - signature[3] / 1_000_000_000 < 5:
            continue
        try:
            digest = _import_fingerprint(path, signature)
        except OSError:
            continue
        key = f"{match_id}:{digest}"
        entry = entries.get(key)
        if entry and (entry["done"] or max(0, now - entry["blocked_at"]) < entry["delay"]):
            continue

        if not folder_still_valid():
            return
        if scope is None:
            try:
                scope = api.import_scope()
                if not isinstance(scope, str) or not _IMPORT_SCOPE.fullmatch(scope):
                    raise ValueError("Missing import scope")
            except (OSError, http.client.HTTPException, ValueError, RecursionError):
                log("FACEIT demo scan paused because the import account could not be verified")
                return
        if not folder_still_valid():
            return
        if entry and entry["scope"] != scope:
            continue
        if entry is None:
            entry = entries[key] = {"scope": scope, "done": False, "delay": 0, "blocked_at": 0}
            _save_import_state(SEEN, state)

        if not folder_still_valid():
            return
        retryable, quota, retry_after = False, False, 0
        try:
            api.send_demo(path, match_id, expected_scope=scope, expected_sha256=digest,
                          expected_signature=tuple(signature))
        except urllib.error.HTTPError as error:
            retry_after = _import_retry_after(error.headers, time.time())
            retryable, quota = _import_error(error)
            log(f"FACEIT demo upload returned HTTP {error.code}")
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            retryable = True
            log("FACEIT demo upload failed")
        else:
            log("FACEIT demo upload accepted")
        if _watch_signature(path) != signature:
            continue
        if retryable:
            next_delay = min(max(QUOTA_RETRY_SECONDS, entry["delay"] * 2), MAX_QUOTA_RETRY_SECONDS)
            next_delay = max(next_delay, retry_after)
            entry.update(delay=next_delay, blocked_at=time.time())
            reason = "storage quota" if quota else "temporary upload failure"
            log(f"FACEIT demo retry after {next_delay} seconds ({reason})")
        else:
            entry.update(done=True, delay=0, blocked_at=0)
        _save_import_state(SEEN, state)


def keep_alive(api: Api, job_id: int) -> threading.Event:
    """Ping the server in the background while a job runs. Set the returned event to stop."""
    done = threading.Event()

    def loop() -> None:
        while not done.wait(ALIVE_SECONDS):
            try:
                api.alive(job_id)
            except Exception as e:  # noqa: BLE001 - a missed ping must never stop a render
                log(f"job {job_id}: could not report progress: {e}")

    threading.Thread(target=loop, daemon=True).start()
    return done


def source_segments(source: dict) -> list[list[int]]:
    return source.get("segments") or [[source["start_tick"], source["end_tick"]]]


@contextmanager
def render_work_directory(job_id: int):
    folder = TemporaryDirectory(prefix=f"clip-{job_id}-", dir=OUT_DIR)
    try:
        yield Path(folder.name)
    finally:
        try:
            folder.cleanup()
        except OSError:
            log(f"job {job_id}: could not remove {folder.name}. Close any programs using it, then remove it manually.")


def run_job(api: Api, job: dict) -> None:
    t0 = time.time()
    pinging = keep_alive(api, job["id"])
    finalized = False
    try:
        multi_match = "sources" in job
        sources = job["sources"] if multi_match else [job]
        if not sources:
            raise RenderError("montage has no sources")
        tick_s = 0.0
        options = job.get("options")
        try:
            studio.normalize_branding(options or {})
        except ValueError as error:
            raise RenderError(str(error)) from error
        except ImportError as error:
            raise RenderError("custom branding requires Pillow") from error
        is_uhd = bool(options and options.get("quality") == "2160p")
        if is_uhd and not api.can_render_uhd():
            raise RenderError("This agent is not ready to render UHD")
        max_bytes = job.get("max_output_bytes", DEFAULT_CLIP_MAX_BYTES if is_uhd else None)
        if ("max_output_bytes" in job or is_uhd) and (type(max_bytes) is not int or max_bytes <= 0):
            raise RenderError("The job has an invalid upload limit")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        with render_work_directory(job["id"]) as work:
            clips = []
            for index, source in enumerate(sources):
                segments = source_segments(source)
                rate = source.get("tickrate") or 64
                tick_s += sum(max(0, end - start) for start, end in segments) / rate
                log(f"job {job['id']}: source {index + 1}/{len(sources)}, {source['player_name']}, {len(segments)} segment(s)")
                capture = {"capture_root": work} if multi_match or is_uhd else {}
                if multi_match:
                    demo = api.download_demo({**source, "id": job["id"]}, source_index=index)
                else:
                    demo = api.download_demo(job)
                out = work / f"source-{index}.mp4"
                source_options = options
                if multi_match and options:
                    source_options = options.copy()
                    if index:
                        source_options.pop("intro_text", None)
                    if index != len(sources) - 1:
                        source_options.pop("outro_text", None)
                render_clip(demo, source["player_name"], segments, out, tickrate=rate, options=source_options,
                            kill_ticks=source.get("kill_ticks"), hud_timeline=source.get("hud_timeline"),
                            victim_views=source.get("victim_views"), log=log, **capture)
                clips.append(out)
            if len(clips) > 1:
                log(f"job {job['id']}: joining {len(clips)} matches")
                out = work / "montage.mp4"
                join_clips(clips, out, options=options)
            dimensions = output_size((options or {}).get("quality", "1080p"), (options or {}).get("format", "16:9"))
            seconds = validate_rendered_video(out, dimensions, max_bytes)
            try:
                api.complete(job["id"], out, seconds)
                finalized = True
                pinging.set()
            except urllib.error.HTTPError as error:
                if error.code != 409:
                    raise
                # A terminal quota rejection already refunded the job. A second /fail
                # could target a new attempt if the user immediately queued it again.
                with error:
                    try:
                        response = json.loads(error.read(4096))
                    except (ValueError, OSError, http.client.HTTPException):
                        response = None
                code = response.get("code") if isinstance(response, dict) else None
                if code not in ("mp4_storage_full", "mp4_storage_unknown"):
                    raise
                finalized = True
                pinging.set()
                log(f"job {job['id']} failed: {code}")
                worker.record(STATS_FILE, job=job["id"], ok=False, wall_s=round(time.time() - t0, 1), error=code)
                return
            worker.record(STATS_FILE, job=job["id"], ok=True, wall_s=round(time.time() - t0, 1), video_s=round(seconds, 1), game_s=round(tick_s, 1),
                          options={key: value for key, value in (options or {}).items()
                                   if key not in studio.BRANDING_FIELDS})
            log(f"job {job['id']}: uploaded")
    except (RenderError, OSError, http.client.HTTPException, ValueError) as e:
        if finalized:
            log(f"job {job['id']}: server already finalized the job, local cleanup or reporting failed ({type(e).__name__})")
            return
        detail = str(e) if isinstance(e, RenderError) else "".join(traceback.format_exception_only(e)).strip()
        log(f"job {job['id']} failed: {detail}")
        worker.record(STATS_FILE, job=job["id"], ok=False, wall_s=round(time.time() - t0, 1), error=detail[:200])
        try:
            log(f"job {job['id']}: now {api.fail(job['id'], detail)}")
        except (OSError, http.client.HTTPException) as e2:
            log(f"could not report the failure: {e2}")
    except BaseException:  # Ctrl+C, or a bug: give the job back instead of leaving it "rendering"
        if finalized:
            raise
        log(f"job {job['id']}: stopped before it finished, returning it to the queue")
        try:
            api.release(job["id"])
        except Exception as e2:  # noqa: BLE001 - the server takes it back by itself after a few minutes
            log(f"could not return the job: {e2}")
        raise
    finally:
        pinging.set()


def single_instance(path: Path):
    """The open lock file while this is the only agent running here, else None. Two agents would share one device token;
    renewing it from both looks like a stolen token and the server removes the device."""
    import msvcrt

    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    return f


def console_parser(argv: list[str]) -> tuple[argparse.ArgumentParser, str]:
    # Parse the exact language option before building translated help. The full
    # parser reports malformed arguments and handles all other CLI options.
    locale_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, exit_on_error=False)
    locale_parser.add_argument("--lang")
    try:
        explicit = locale_parser.parse_known_args(argv)[0].lang
    except argparse.ArgumentError:
        explicit = None
    lang = agent_locale.select_language(explicit)

    def translated(key: str) -> str:
        return agent_locale.message(lang, key)

    class HelpFormatter(argparse.HelpFormatter):
        def add_usage(self, usage, actions, groups, prefix=None):
            super().add_usage(usage, actions, groups, prefix=translated("usage") + " ")

    ap = argparse.ArgumentParser(add_help=False, allow_abbrev=False, formatter_class=HelpFormatter,
                                 description=translated("description"))
    flags = ap.add_argument_group(translated("options"))
    flags.add_argument("-h", "--help", action="help", help=translated("help"))
    flags.add_argument("--lang", metavar="LANG", help=f"{translated('lang')} ({', '.join(agent_locale.LANGUAGES)})")
    flags.add_argument("--once", action="store_true", help=translated("once"))
    flags.add_argument("--version", action="store_true", help=translated("version_help"))
    flags.add_argument("--install-autostart", action="store_true", help=translated("install_help"))
    flags.add_argument("--uninstall-autostart", action="store_true", help=translated("uninstall_help"))
    flags.add_argument("--status", action="store_true", help=translated("status_help"))
    flags.add_argument("--worker", action="store_true", help=translated("worker_help"))
    flags.add_argument("--preflight", action="store_true", help=translated("preflight_help"))
    flags.add_argument("--stats", action="store_true", help=translated("stats_help"))
    flags.add_argument("--hourly-usd", type=float, default=None, help=translated("hourly_help"))
    flags.add_argument("--utilisation", type=float, default=1.0, help=translated("utilisation_help"))
    return ap, lang


def capture_blocker() -> str | None:
    """Return the localized message key for a Windows capture blocker."""
    if sys.platform != "win32":
        return None
    try:
        return "capture_busy" if cs2_running() else None
    except RenderError:
        return "capture_unknown"


def claim_blocker() -> str | None:
    if sys.platform != "win32":
        return None
    if blocker := capture_blocker():
        return blocker
    try:
        if worker.free_disk_bytes(WORK_ROOT) < worker.MIN_FREE_BYTES:
            return "disk_low"
    except OSError:
        return "disk_unknown"
    return None


def main() -> None:
    # Windows consoles may use cp1252 and external tools can emit any character.
    if WINDOWLESS:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(WORK_ROOT / "agent.log", "a", encoding="utf-8", buffering=1)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap, lang = console_parser(sys.argv[1:])
    args = ap.parse_args()

    def translated(key: str, **values: str) -> str:
        return agent_locale.message(lang, key, **values)

    if args.version:
        print(VERSION)
        return
    if args.install_autostart:
        extra = ("--worker",) if args.worker else ()
        if args.lang is not None:
            extra += ("--lang", lang)
        where = autostart.install(Path(sys.executable if FROZEN else __file__).resolve(), extra=extra)
        print(translated("installed", where=where))
        return
    if args.uninstall_autostart:
        print(translated("removed" if autostart.uninstall() else "not_installed"))
        return
    if args.status:
        _, import_state = _import_folder(args.worker)
        linked = "yes" if secure_store.load(DEVICE_FILE).get("refresh") else "no"
        protection = "dpapi" if secure_store.available() else "owner_only"
        autostart_status = "on" if autostart.installed() else "off"
        print(
            f"{translated('version')} {VERSION}\n"
            f"{translated('linked')}: {translated(linked)}\n"
            f"{translated('protection')}: {translated(protection)}\n"
            f"{translated('autostart')}: {translated(autostart_status)}\n"
            f"{translated(import_state)}"
        )
        return
    if args.stats:
        print(json.dumps(worker.summarize(STATS_FILE, args.hourly_usd, args.utilisation), indent=2))
        return
    if args.preflight:
        base = os.environ.get("API_URL", "http://localhost:8000/api/v1")

        def http_get(url: str) -> int:
            with urllib.request.urlopen(url, timeout=10) as r:
                return r.status

        checks = worker.preflight(
            cs2_exe=CS2_EXE, hlae_dir=HLAE_DIR, work_dir=WORK_ROOT,
            ffmpeg=resolve_tool("ffmpeg"), ffprobe=resolve_tool("ffprobe"),
            api_ready_url=f"{base}/ready", http_get=http_get,
        )
        if sys.platform == "win32":
            blocker = capture_blocker()
            checks.append((translated("capture_check"), blocker is None, translated(blocker or "capture_ready")))
        if os.environ.get("RENDER_UHD_ENABLED") == "1":
            ready = worker.uhd_ready(WORK_ROOT, resolve_tool("ffmpeg"), resolve_tool("ffprobe"))
            checks.append(("UHD render", ready, "Both orientations passed NVENC and disk checks" if ready else
                           "Check UHD NVENC support, FFprobe and available disk space"))
        for name, ok, detail in checks:
            print(f"[{'ok' if ok else 'FAIL'}] {name}: {detail}")
        sys.exit(0 if all(ok for _, ok, _ in checks) else 1)
    lock = single_instance(WORK_ROOT / "agent.lock")  # held until the process ends
    if not lock:
        log("another DemoLens agent is already running on this computer; close it first")
        sys.exit(1)
    uhd_v1 = False
    if os.environ.get("RENDER_UHD_ENABLED") == "1":
        uhd_v1 = worker.uhd_ready(WORK_ROOT, resolve_tool("ffmpeg"), resolve_tool("ffprobe"))
        if not uhd_v1:
            log("UHD disabled for this run: check UHD NVENC support, FFprobe and available disk space")
    api = Api(os.environ.get("API_URL", "http://localhost:8000/api/v1"), os.environ.get("RENDER_AGENT_TOKEN", ""),
              os.environ.get("AGENT_NAME") or os.environ.get("COMPUTERNAME", "agent"), uhd_v1=uhd_v1, lang=lang)
    log(f"render agent '{api.agent}' polling {api.base} ({'operator token' if api.token else 'linked device'})")
    last_beat = 0.0
    last_claim_blocker = None
    stop = worker.Stop()
    import_folder, import_state = _import_folder(args.worker)
    log(translated(import_state))
    if args.worker:
        stop.install()
        log("worker mode: stops after the current job on Ctrl+C / SIGTERM")
    while not stop.flag:
        if time.time() - last_beat > 30:
            try:
                api.heartbeat("idle")
            except DeviceRelinkRequired as e:
                log(str(e))
                break
            except (OSError, http.client.HTTPException):
                pass
            last_beat = time.time()
        blocker = claim_blocker()
        if stop.flag:
            break
        if blocker != last_claim_blocker:
            recovery = "disk_ready" if last_claim_blocker in ("disk_low", "disk_unknown") else "capture_ready"
            log(translated(blocker or recovery, minimum=str(worker.MIN_FREE_GB)))
            last_claim_blocker = blocker
        job = None
        if blocker is None:
            try:
                job = api.claim()
            except DeviceRelinkRequired as e:
                log(str(e))
                break
            except (OSError, http.client.HTTPException) as e:  # URLError, or the server dropping mid-answer
                log(f"API unreachable: {e}")
        if not job and import_folder is not None:
            import_downloads(api, import_folder)
        if job:
            try:
                api.heartbeat("rendering")
            except (OSError, http.client.HTTPException):
                pass
            try:
                run_job(api, job)
            except KeyboardInterrupt:
                break
            if args.worker:
                worker.trim_cache(DEMO_CACHE, DEMO_CACHE_MAX_BYTES)
        elif args.once and blocker is None:
            log("no job")
        if args.once:
            return
        if not job:
            for _ in range(POLL_SECONDS):  # short sleeps so a stop request is noticed quickly
                if stop.flag:
                    break
                time.sleep(1)
    log("stopped")


if __name__ == "__main__":
    main()
