"""Server-side render worker helpers: pre-flight checks for a fresh GPU machine, per-job statistics (so a pilot can measure time and
cost per clip), demo-cache trimming and a graceful stop flag. No network or game code here: everything is injectable and unit-tested."""
from __future__ import annotations

import json
import shutil
import signal
import statistics
import subprocess
import time
from pathlib import Path
from typing import Callable

MIN_FREE_GB = 20
Check = tuple[str, bool, str]  # name, passed, detail


def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def preflight(*, cs2_exe: Path, hlae_dir: Path, work_dir: Path, ffmpeg: str | None, api_ready_url: str | None = None,
              run: Callable[[list[str]], tuple[int, str]] = _run, http_get: Callable[[str], int] | None = None) -> list[Check]:
    """Everything a new machine needs before it can render. Returns one line per check; the machine is ready when all pass."""
    out: list[Check] = []
    code, text = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])
    out.append(("NVIDIA GPU", code == 0 and bool(text.strip()), text.strip().splitlines()[0] if code == 0 and text.strip() else "nvidia-smi not found or no GPU (NVENC encoding needs one)"))
    if ffmpeg:
        code, text = run([ffmpeg, "-hide_banner", "-encoders"])
        out.append(("ffmpeg with NVENC", code == 0 and "h264_nvenc" in text, ffmpeg if "h264_nvenc" in text else "h264_nvenc encoder missing"))
    else:
        out.append(("ffmpeg with NVENC", False, "ffmpeg not found (winget install Gyan.FFmpeg)"))
    out.append(("CS2 installed", cs2_exe.exists(), str(cs2_exe)))
    hook = hlae_dir / "x64" / "AfxHookSource2.dll"
    out.append(("HLAE", (hlae_dir / "HLAE.exe").exists() and hook.exists(), str(hlae_dir)))
    spaces = " " in str(work_dir)
    out.append(("Work dir has no spaces", not spaces, str(work_dir)))
    try:
        base = work_dir if work_dir.exists() else work_dir.parent
        free = shutil.disk_usage(base).free / 1024 ** 3
        out.append((f"Free disk >= {MIN_FREE_GB} GB", free >= MIN_FREE_GB, f"{free:.0f} GB free"))
    except OSError as e:
        out.append((f"Free disk >= {MIN_FREE_GB} GB", False, str(e)))
    if api_ready_url and http_get:
        try:
            status = http_get(api_ready_url)
            out.append(("API reachable", status == 200, f"{api_ready_url} -> {status}"))
        except Exception as e:  # noqa: BLE001
            out.append(("API reachable", False, str(e)[:120]))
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
