"""Server-side render worker helpers: pre-flight checks for a fresh GPU machine, per-job statistics (so a pilot can measure time and
cost per clip), demo-cache trimming and a graceful stop flag. No network or game code here: everything is injectable and unit-tested."""
from __future__ import annotations

from configparser import ConfigParser, Error as ConfigError
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import time
from pathlib import Path
from typing import Callable
from xml.etree import ElementTree

MIN_FREE_GB = 20
MIN_FREE_BYTES = MIN_FREE_GB * 1024 ** 3
MAX_FFMPEG_INI_BYTES = 16 * 1024
MAX_STEAM_INFO_BYTES = 16 * 1024
MAX_HLAE_CHANGELOG_BYTES = 256 * 1024
Check = tuple[str, bool, str]  # name, passed, detail


def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 1, ""


# A tiny probe can fall below the encoder's minimum frame dimensions on RTX 50 GPUs.
def _check_nvenc(ffmpeg: str | None, run: Callable[[list[str]], tuple[int, str]],
                 width: int = 1280, height: int = 720, fps: int = 30) -> Check:
    name = "ffmpeg with NVENC"
    if not ffmpeg:
        return name, False, "ffmpeg not found (install Gyan.FFmpeg or use the HLAE ffmpeg/bin folder)"
    code, _ = run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror",
        "-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}",
        "-frames:v", "1", "-an", "-c:v", "h264_nvenc", "-preset", "p5",
        "-abort_on", "empty_output", "-f", "null", "-",
    ])
    if code == 0:
        return name, True, "Encoded one test frame with h264_nvenc"
    return name, False, "NVENC test encode failed. Check FFmpeg, the NVIDIA driver and GPU availability."


def uhd_ready(work_dir: Path, ffmpeg: str | None, ffprobe: str | None, *,
              run: Callable[[list[str]], tuple[int, str]] = _run) -> bool:
    if not ffmpeg or not ffprobe or not uhd_disk_available(work_dir):
        return False
    if run([ffprobe, "-version"])[0] != 0:
        return False
    return all(_check_nvenc(ffmpeg, run, width, height, 120)[1]
               for width, height in ((3840, 2160), (2160, 3840)))


def free_disk_bytes(work_dir: Path) -> int:
    return shutil.disk_usage(work_dir).free


def uhd_disk_available(work_dir: Path) -> bool:
    try:
        return free_disk_bytes(work_dir) >= MIN_FREE_BYTES
    except OSError:
        return False


def _hlae_ffmpeg_configured(hlae_dir: Path) -> bool:
    ffmpeg_dir = hlae_dir / "ffmpeg"
    ini = ffmpeg_dir / "ffmpeg.ini"
    try:
        try:
            ini.lstat()
        except FileNotFoundError:
            return (ffmpeg_dir / "bin" / "ffmpeg.exe").is_file()
        if not ini.is_file():
            return False
        with ini.open("rb") as config:
            data = config.read(MAX_FFMPEG_INI_BYTES + 1)
        if len(data) > MAX_FFMPEG_INI_BYTES:
            return False
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        parser = ConfigParser(interpolation=None)
        parser.read_string(data.decode(encoding))
        sections = [section for section in parser.sections() if section.casefold() == "ffmpeg"]
        if len(sections) != 1 or parser.defaults():
            return False
        value = parser.get(sections[0], "Path", fallback="").strip()
        if not value or any(ord(char) < 32 for char in value):
            return False
        path = Path(value)
        if os.name == "nt" and (len(path.drive) != 2 or not path.drive[0].isascii() or not path.drive[0].isalpha()):
            return False
        return path.is_absolute() and path.suffix.casefold() == ".exe" and path.is_file()
    except (OSError, ValueError, ConfigError):
        return False


def _read_version_metadata(path: Path, limit: int) -> str:
    try:
        if path.is_file():
            with path.open("rb") as file:
                data = file.read(limit + 1)
            if len(data) <= limit:
                return data.decode("utf-8-sig")
    except (OSError, UnicodeError):
        pass
    return ""


def _cs2_patch_version(cs2_exe: Path) -> str | None:
    if tuple(part.casefold() for part in cs2_exe.parts[-4:]) != ("game", "bin", "win64", "cs2.exe"):
        return None
    steam_info = _read_version_metadata(cs2_exe.parents[2] / "csgo" / "steam.inf", MAX_STEAM_INFO_BYTES)
    fields = (line.partition("=") for line in steam_info.splitlines())
    versions = [value.strip() for key, _, value in fields if key.strip().casefold() == "patchversion"]
    return versions[0] if len(versions) == 1 and re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", versions[0]) else None


def _latest_hlae_release(path: Path, component: str) -> ElementTree.Element | None:
    text = _read_version_metadata(path, MAX_HLAE_CHANGELOG_BYTES)
    if not text or "<!DOCTYPE" in text:
        return None
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None
    release = root.find("release") if root.tag == "changelog" else None
    if release is not None and release.findtext("name") == component:
        return release
    return None


def _hlae_cs2_version_check(cs2_exe: Path, hlae_dir: Path) -> Check:
    name = "HLAE / CS2 version check"
    unverified = name, True, "Compatibility unverified. Check the HLAE release notes for the installed CS2 build."
    cs2_version = _cs2_patch_version(cs2_exe)
    if cs2_version != "1.41.3.5":
        return unverified
    hlae = _latest_hlae_release(hlae_dir / "changelog.xml", "HLAE")
    hook = _latest_hlae_release(hlae_dir / "AfxHookSource2_changelog.xml", "AfxHookSource2")
    if hlae is None or hook is None:
        return unverified
    hlae_version = hlae.findtext("version")
    hook_version = hook.findtext("version")
    if (hlae_version, hook_version) in {("2.193.2", "0.42.2"), ("2.189.5", "0.38.5")}:
        return name, False, (f"HLAE {hlae_version} with AfxHookSource2 {hook_version} showed startup errors "
                             "on the tested CS2 1.41.3.5 build. Set HLAE_DIR to the tested 2.189.4 folder "
                             "and verify with a compatible offline demo.")
    if (hlae_version, hook_version) == ("2.189.4", "0.38.4"):
        return name, True, "CS2 1.41.3.5 and HLAE 2.189.4 recorded an offline bot POV in local testing."
    return unverified


def preflight(*, cs2_exe: Path, hlae_dir: Path, work_dir: Path, ffmpeg: str | None, ffprobe: str | None = None,
              api_ready_url: str | None = None,
              run: Callable[[list[str]], tuple[int, str]] = _run, http_get: Callable[[str], int] | None = None) -> list[Check]:
    """Everything a new machine needs before it can render. Returns one line per check; the machine is ready when all pass."""
    out: list[Check] = []
    code, text = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])
    gpu = code == 0 and bool(text.strip())
    out.append(("NVIDIA GPU", gpu, "Detected with nvidia-smi" if gpu else "nvidia-smi not found or no GPU"))
    out.append(_check_nvenc(ffmpeg, run))
    if ffprobe:
        code, _ = run([ffprobe, "-version"])
        out.append(("ffprobe", code == 0, "Version check passed" if code == 0 else "Could not run ffprobe"))
    else:
        out.append(("ffprobe", False, "ffprobe not found (install Gyan.FFmpeg or use the HLAE ffmpeg/bin folder)"))
    cs2 = cs2_exe.is_file()
    out.append(("CS2 installed", cs2, "Executable found" if cs2 else "Check the configured CS2 executable"))
    hook = hlae_dir / "x64" / "AfxHookSource2.dll"
    hlae = (hlae_dir / "HLAE.exe").is_file() and hook.is_file()
    out.append(("HLAE", hlae, "Executable and hook found" if hlae else "Check HLAE.exe and x64/AfxHookSource2.dll"))
    if cs2 and hlae:
        out.append(_hlae_cs2_version_check(cs2_exe, hlae_dir))
    capture_ffmpeg = _hlae_ffmpeg_configured(hlae_dir)
    out.append(("HLAE FFmpeg", capture_ffmpeg, "Capture FFmpeg configured" if capture_ffmpeg else
                "Add ffmpeg/bin/ffmpeg.exe under HLAE or set its absolute path in ffmpeg/ffmpeg.ini"))
    no_spaces = " " not in str(work_dir)
    out.append(("Work dir has no spaces", no_spaces, "Work directory accepted" if no_spaces else "Choose a work directory without spaces"))
    work_exists = work_dir.exists()
    work_path_ok = not work_exists or work_dir.is_dir()
    out.append(("Work dir path", work_path_ok,
                "Can use a directory at this path" if work_path_ok else "Choose a work directory path that is not a file"))
    try:
        base = work_dir if work_exists and work_path_ok else work_dir.parent
        free = free_disk_bytes(base)
        out.append((f"Free disk >= {MIN_FREE_GB} GB", free >= MIN_FREE_BYTES, f"{free / 1024 ** 3:.0f} GB free"))
    except OSError:
        out.append((f"Free disk >= {MIN_FREE_GB} GB", False, "Could not check free disk space for the work directory"))
    if api_ready_url and http_get:
        try:
            status = http_get(api_ready_url)
            out.append(("API reachable", status == 200, f"HTTP {status}"))
        except Exception:  # noqa: BLE001
            out.append(("API reachable", False, "Could not reach the API readiness endpoint"))
    return out


# ------------------------------------------------------------------ statistics

def record(path: Path, **fields) -> None:
    """Append one job line (JSONL). Failure to write stats must never fail a render."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": int(time.time()), **fields}) + "\n")
    except OSError:
        pass


def summarize(path: Path, hourly_usd: float | None = None, utilisation: float = 1.0) -> dict:
    """Time and cost per clip from the job lines. `hourly_usd` is the machine's price per hour; `utilisation` (0-1) is the share of
    that hour spent rendering: the cost of an idle machine is charged to the clips it does render."""
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    ok = [r for r in rows if r.get("ok") and r.get("wall_s")]
    s: dict = {"jobs": len(rows), "succeeded": len(ok), "failed": len(rows) - len(ok)}
    if not ok:
        return s
    walls = sorted(r["wall_s"] for r in ok)
    avg = statistics.fmean(walls)
    video = sum(r.get("video_s") or 0 for r in ok)
    s.update({"avg_wall_s": round(avg, 1), "median_wall_s": round(statistics.median(walls), 1),
              "p95_wall_s": round(walls[min(len(walls) - 1, int(0.95 * len(walls)))], 1),
              "wall_per_video_s": round(sum(walls) / video, 2) if video else None,
              "clips_per_hour_busy": round(3600 / avg, 1)})
    if hourly_usd:
        u = min(max(utilisation, 0.01), 1.0)
        s["usd_per_clip"] = round(hourly_usd * avg / 3600 / u, 4)
        s["assumed_utilisation"] = u
    return s


# ------------------------------------------------------------------ housekeeping

def trim_cache(folder: Path, max_bytes: int) -> int:
    """Delete the least recently used cached demos until the folder fits. Returns how many files were removed."""
    if not folder.exists():
        return 0
    files = sorted((f for f in folder.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime)
    total = sum(f.stat().st_size for f in files)
    n = 0
    for f in files:
        if total <= max_bytes:
            break
        try:
            size = f.stat().st_size
            f.unlink()
            total -= size
            n += 1
        except OSError:
            continue
    return n


class Stop:
    """Set by SIGINT/SIGTERM (and Ctrl+Break on Windows): the loop finishes the current job, then exits, so a restart or deploy
    never kills a render half way and leaves a clip claimed until the timeout."""
    def __init__(self):
        self.flag = False

    def install(self) -> None:
        for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is not None:
                try:
                    signal.signal(sig, self._handle)
                except (ValueError, OSError):
                    pass

    def _handle(self, *_):
        self.flag = True
