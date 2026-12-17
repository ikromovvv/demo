"""DemoLens render agent: polls the API for clip jobs and renders them with CS2 + HLAE.

Config comes from the environment or services/render-agent/.env:
  API_URL             e.g. http://localhost:8000/api/v1
  RENDER_AGENT_TOKEN  OPTIONAL operator shared secret (render farm). Without it the agent links itself to a DemoLens
                      account with the device flow: it prints a code, you enter it in Settings -> Desktop agents.
  AGENT_NAME          shown in the admin / device list

Run:  python agent.py          (loops; Ctrl+C to stop)
      python agent.py --once   (one job at most, then exit)
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterable
from importlib.util import find_spec
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import autostart
import secure_store
import worker

FROZEN = bool(getattr(sys, "frozen", False))  # built with PyInstaller (packaging/build.ps1)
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
    CS2_EXE, HLAE_DIR, WORK_ROOT, RenderError, find_tool, join_clips, output_size, render_clip, verify_video_size,
)

DEMO_CACHE = WORK_ROOT / "demos"
OUT_DIR = WORK_ROOT / "out"
POLL_SECONDS = 5
ALIVE_SECONDS = 60  # how often a job in progress tells the server it is still being worked on
STATS_FILE = WORK_ROOT / "worker-stats.jsonl"
DEMO_CACHE_MAX_BYTES = int(float(os.environ.get("DEMO_CACHE_MAX_GB", "30")) * 1024 ** 3)
DEFAULT_CLIP_MAX_BYTES = 300 * 1024 * 1024


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


VERSION = "0.4.0"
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


class Api:
    def __init__(self, base: str, token: str, agent: str, *, uhd_v1: bool = False):
        self.base, self.agent = base.rstrip("/"), agent
        self.token = token  # operator shared token; empty = device mode
        self.uhd_v1 = uhd_v1
        self.device: dict = {}
        if not token:
            self.device = self._load_device() or self._link_device()

    # --- device authorization (RFC 8628): the user approves a code on the website; no password ever reaches the agent ---
    def _load_device(self) -> dict:
        dev = secure_store.load(DEVICE_FILE)
        if dev.get("refresh") and "dpapi" not in DEVICE_FILE.read_text(errors="ignore"):
            secure_store.save(DEVICE_FILE, dev)  # upgrade a plain file left by an older version
        return dev

    def _save_device(self, tok: dict) -> None:
        self.device = {"access": tok["access_token"], "refresh": tok["refresh_token"],
                       "expires_at": time.time() + tok["expires_in"] - 60}
        secure_store.save(DEVICE_FILE, self.device)

    def _link_device(self) -> dict:
        import platform

        c = _post(self.base + "/auth/device/code", {"name": self.agent, "os": platform.system().lower(), "version": VERSION})
        log(f"To link this computer, open {c['verification_uri']} and enter the code:  {c['user_code']}")
        deadline, interval = time.time() + c["expires_in"], c["interval"]
        while time.time() < deadline:
            time.sleep(interval)
            try:
                self._save_device(_post(self.base + "/auth/device/token", {"device_code": c["device_code"]}))
                log("device linked")
                return self.device
            except urllib.error.HTTPError as e:
                err = _error(e)
                if err == "slow_down":
                    interval += 5
                elif err != "authorization_pending":
                    break
        raise SystemExit("device was not approved in time; start the agent again for a new code")

    def _refresh(self) -> None:
        try:
            self._save_device(_post(self.base + "/auth/device/refresh", {"refresh_token": self.device["refresh"]}))
        except urllib.error.HTTPError as e:
            if e.code == 400:  # revoked or replayed: forget it and link again
                DEVICE_FILE.unlink(missing_ok=True)
                log("this device was removed from your account; linking again")
                self.device = self._link_device()
            else:
                raise

    @property
    def headers(self) -> dict:
        if self.token:
            return {"Authorization": f"Agent {self.token}"}
        if time.time() >= self.device["expires_at"]:
            self._refresh()
        return {"Authorization": f"Device {self.device['access']}"}

    def _open(self, path: str, data: bytes | Iterable[bytes] | None = None,
              headers: dict | None = None, timeout: int = 60):
        req = urllib.request.Request(self.base + path, data=data, headers={**self.headers, **(headers or {})},
                                     method="POST" if data is not None else "GET")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code != 403 or self.token or not isinstance(data, (bytes, type(None))):
                raise
            self._refresh()  # the access token may have been revoked/expired between the check and the call
            req.headers["Authorization"] = self.headers["Authorization"]
            return urllib.request.urlopen(req, timeout=timeout)

    def heartbeat(self, state: str) -> None:
        if self.token:
            return
        body = {"version": VERSION, "state": state, "uhd_v1": self.can_render_uhd()}
        try:
            import psutil  # optional

            body.update(cpu=psutil.cpu_percent(), ram=psutil.virtual_memory().percent)
        except ImportError:
            pass
        self.post_json("/render/heartbeat", body)

    def post_json(self, path: str, body: dict) -> dict:
        with self._open(path, json.dumps(body).encode(), {"Content-Type": "application/json"}) as r:
            return json.load(r)

    def claim(self) -> dict | None:
        return self.post_json("/render/claim", {"agent": self.agent, "studio_v1": find_spec("PIL") is not None,
                                               "multi_match_v1": True, "format_4_3": True,
                                               "stretched_v1": True, "victim_pov_v1": True, "square_v1": True,
                                               "uhd_v1": self.can_render_uhd()})["job"]

    def can_render_uhd(self) -> bool:
        return self.uhd_v1 and worker.uhd_disk_available(WORK_ROOT)

    def download_demo(self, job: dict, *, source_index: int | None = None) -> Path:
        sha, size = job["demo_sha256"], job["demo_size"]
        if not re.fullmatch(r"[a-f0-9]{64}", sha):
            raise RenderError("invalid demo SHA-256")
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
        digest = hashlib.sha256()
        tmp = None
        try:
            with self._open(path, timeout=600) as response, NamedTemporaryFile(dir=DEMO_CACHE, suffix=".part", delete=False) as f:
                tmp = Path(f.name)
                while chunk := response.read(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
                if f.tell() != size or digest.hexdigest() != sha:
                    raise RenderError(f"demo {sha[:10]} did not match the expected size and SHA-256")
            tmp.replace(dest)
            return dest
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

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

            def send() -> None:
                source.seek(0)
                with self._open(f"/render/jobs/{job_id}/complete", body(), headers, timeout=600):
                    pass

            try:
                send()
            except urllib.error.HTTPError as error:
                if self.token or error.code not in (401, 403):
                    raise
                error.close()
                self._refresh()
                send()

    def send_demo(self, path: Path, faceit_match_id: str) -> dict:
        """Stream a (possibly 200 MB) demo to the server without loading it into memory."""
        boundary = uuid.uuid4().hex
        head = (f'--{boundary}\r\nContent-Disposition: form-data; name="faceit_match_id"\r\n\r\n{faceit_match_id}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        tmp = path.with_suffix(path.suffix + ".upload")
        with open(tmp, "wb") as out, open(path, "rb") as src:
            out.write(head)
            shutil.copyfileobj(src, out, 1 << 20)
            out.write(tail)
        try:
            with open(tmp, "rb") as body:
                req = urllib.request.Request(
                    self.base + "/render/demos", data=body, method="POST",
                    headers={**self.headers, "Content-Type": f"multipart/form-data; boundary={boundary}",
                             "Content-Length": str(tmp.stat().st_size)})
                with urllib.request.urlopen(req, timeout=900) as r:
                    return json.load(r)
        finally:
            tmp.unlink(missing_ok=True)

    def alive(self, job_id: int) -> None:
        self.post_json(f"/render/jobs/{job_id}/alive", {"agent": self.agent})

    def release(self, job_id: int) -> None:
        self.post_json(f"/render/jobs/{job_id}/release", {"agent": self.agent})

    def fail(self, job_id: int, error: str) -> str:
        return self.post_json(f"/render/jobs/{job_id}/fail", {"agent": self.agent, "error": error})["status"]


# FACEIT demos the user downloads in their own browser (match page -> "Download demo") land here;
# the agent hands them to the server, so no FACEIT credentials or cookies are ever shared.
WATCH_DIR = Path(os.environ.get("DEMO_WATCH_DIR") or Path.home() / "Downloads")
FACEIT_FILE = re.compile(r"^(1-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}).*\.dem(\.zst)?$", re.I)
SEEN = WORK_ROOT / "imported-demos.json"
QUOTA_RETRY_SECONDS = 300
MAX_QUOTA_RETRY_SECONDS = 24 * 60 * 60


def _save_import_state(path: Path, state) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as out:
            tmp = Path(out.name)
            json.dump(state, out)
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def import_downloads(api: Api) -> None:
    done = set(json.loads(SEEN.read_text())) if SEEN.exists() else set()
    retry_path = SEEN.with_suffix(".quota-retry.json")
    try:
        saved_retries = json.loads(retry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved_retries = {}
    try:
        files = sorted(WATCH_DIR.iterdir())
    except OSError:
        return
    names = {p.name for p in files}
    retries = {
        name: entry for name, entry in saved_retries.items()
        if name in names and name not in done and isinstance(entry, dict)
    } if isinstance(saved_retries, dict) else {}
    if retries != saved_retries:
        _save_import_state(retry_path, retries)
    for p in files:
        m = FACEIT_FILE.match(p.name)
        if not m or p.name in done:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        now = time.time()
        if now - st.st_mtime < 5:  # browser may still be writing it
            continue
        signature = [st.st_mtime_ns, st.st_size]
        retry = retries.get(p.name, {})
        delay = retry.get("delay")
        blocked_at = retry.get("blocked_at")
        if (retry.get("file") != signature or type(delay) is not int
                or not QUOTA_RETRY_SECONDS <= delay <= MAX_QUOTA_RETRY_SECONDS
                or type(blocked_at) not in (int, float) or not 0 <= blocked_at <= now):
            delay = None
        if delay is not None and now - blocked_at < delay:
            continue
        log(f"FACEIT demo {p.name} ({st.st_size / 1e6:.0f} MB): sending")
        try:
            res = api.send_demo(p, m.group(1))
            log(f"demo accepted (status {res['status']}, {res['users']} user(s))")
            done.add(p.name)
        except urllib.error.HTTPError as e:
            with e:
                body = e.read(4096)
            if e.code == 403:
                try:
                    error = json.loads(body)
                except ValueError:
                    error = None
                if isinstance(error, dict) and error.get("code") == "storage_quota":
                    next_delay = QUOTA_RETRY_SECONDS if delay is None else min(delay * 2, MAX_QUOTA_RETRY_SECONDS)
                    retries[p.name] = {"file": signature, "delay": next_delay, "blocked_at": time.time()}
                    _save_import_state(retry_path, retries)
                    log(f"demo storage quota reached, retrying in {next_delay // 60} minutes")
                    continue
            log(f"demo rejected: HTTP {e.code} {body[:200].decode('utf-8', 'replace')}")
            if 400 <= e.code < 500:
                done.add(p.name)  # will not get better by retrying
        except (urllib.error.URLError, OSError) as e:
            log(f"demo upload failed, will retry: {e}")
        if p.name in done:
            _save_import_state(SEEN, sorted(done))
            if p.name in retries:
                del retries[p.name]
                _save_import_state(retry_path, retries)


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


def run_job(api: Api, job: dict) -> None:
    t0 = time.time()
    pinging = keep_alive(api, job["id"])
    try:
        multi_match = "sources" in job
        sources = job["sources"] if multi_match else [job]
        if not sources:
            raise RenderError("montage has no sources")
        tick_s = 0.0
        options = job.get("options")
        is_uhd = bool(options and options.get("quality") == "2160p")
        if is_uhd:
            if not api.can_render_uhd():
                raise RenderError("This agent is not ready to render UHD")
            max_bytes = job.get("max_output_bytes", DEFAULT_CLIP_MAX_BYTES)
            if type(max_bytes) is not int or max_bytes <= 0:
                raise RenderError("The UHD job has an invalid upload limit")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=f"clip-{job['id']}-", dir=OUT_DIR) as folder:
            work = Path(folder)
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
                seconds = render_clip(demo, source["player_name"], segments, out, tickrate=rate, options=options,
                                      kill_ticks=source.get("kill_ticks"), hud_timeline=source.get("hud_timeline"),
                                      victim_views=source.get("victim_views"), log=log,
                                      **capture)
                clips.append(out)
            if len(clips) > 1:
                log(f"job {job['id']}: joining {len(clips)} matches")
                out = work / "montage.mp4"
                seconds = join_clips(clips, out, options=options)
            if is_uhd:
                if out.stat().st_size > max_bytes:
                    raise RenderError(f"UHD output exceeds the upload limit of {max_bytes} bytes")
                verify_video_size(out, output_size("2160p", options.get("format", "16:9")))
            api.complete(job["id"], out, seconds)
        worker.record(STATS_FILE, job=job["id"], ok=True, wall_s=round(time.time() - t0, 1), video_s=round(seconds, 1), game_s=round(tick_s, 1),
                      options=job.get("options"))
        log(f"job {job['id']}: uploaded")
    except (RenderError, OSError, http.client.HTTPException, ValueError) as e:
        detail = str(e) if isinstance(e, RenderError) else "".join(traceback.format_exception_only(e)).strip()
        log(f"job {job['id']} failed: {detail}")
        worker.record(STATS_FILE, job=job["id"], ok=False, wall_s=round(time.time() - t0, 1), error=detail[:200])
        try:
            log(f"job {job['id']}: now {api.fail(job['id'], detail)}")
        except urllib.error.URLError as e2:
            log(f"could not report the failure: {e2}")
    except BaseException:  # Ctrl+C, or a bug: give the job back instead of leaving it "rendering"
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


def main() -> None:
    # Windows consoles default to cp1252; errors from ffmpeg/CS2 may contain any character.
    if sys.stdout is None or sys.stderr is None:  # the windowless build has no console: keep a log file instead
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(WORK_ROOT / "agent.log", "a", encoding="utf-8", buffering=1)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--version", action="store_true", help="print the agent version and exit")
    ap.add_argument("--install-autostart", action="store_true", help="start this agent when you sign in to this computer")
    ap.add_argument("--uninstall-autostart", action="store_true", help="remove that entry")
    ap.add_argument("--status", action="store_true", help="show link, token protection and auto-start state, then exit")
    ap.add_argument("--worker", action="store_true", help="server mode: no Downloads watcher, finish the current job on stop, trim the demo cache")
    ap.add_argument("--preflight", action="store_true", help="check this machine can render (GPU, ffmpeg NVENC, CS2, HLAE, disk, API), then exit")
    ap.add_argument("--stats", action="store_true", help="print time and cost per clip from this machine's job log, then exit")
    ap.add_argument("--hourly-usd", type=float, default=None, help="with --stats: the machine's price per hour")
    ap.add_argument("--utilisation", type=float, default=1.0, help="with --stats: share of each hour spent rendering (0-1)")
    args = ap.parse_args()
    if args.version:
        print(VERSION)
        return
    if args.install_autostart:
        print("auto-start installed:", autostart.install(Path(sys.executable if FROZEN else __file__).resolve(), extra=("--worker",) if args.worker else ()))
        return
    if args.uninstall_autostart:
        print("auto-start removed" if autostart.uninstall() else "auto-start was not installed")
        return
    if args.status:
        print(f"version {VERSION}\nlinked: {'yes' if secure_store.load(DEVICE_FILE).get('refresh') else 'no'}\n"
              f"token protection: {secure_store.protection()}\nauto-start: {'on' if autostart.installed() else 'off'}")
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
              os.environ.get("AGENT_NAME") or os.environ.get("COMPUTERNAME", "agent"), uhd_v1=uhd_v1)
    log(f"render agent '{api.agent}' polling {api.base} ({'operator token' if api.token else 'linked device'})")
    last_beat = 0.0
    stop = worker.Stop()
    if args.worker:
        stop.install()
        log("worker mode: Downloads watcher off, stops after the current job on Ctrl+C / SIGTERM")
    while not stop.flag:
        if time.time() - last_beat > 30:
            try:
                api.heartbeat("idle")
            except (urllib.error.URLError, OSError):
                pass
            last_beat = time.time()
        try:
            job = api.claim()
        except urllib.error.URLError as e:
            log(f"API unreachable: {e}")
            job = None
        if not job and not args.worker:
            import_downloads(api)
        if job:
            try:
                api.heartbeat("rendering")
            except (urllib.error.URLError, OSError):
                pass
            try:
                run_job(api, job)
            except KeyboardInterrupt:
                break
            if args.worker:
                worker.trim_cache(DEMO_CACHE, DEMO_CACHE_MAX_BYTES)
        elif args.once:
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
