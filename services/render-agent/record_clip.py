"""Render agent: record a real in-game POV clip from a CS2 demo with HLAE.

How it works:
  1. Copy the demo into a work folder (no game files are touched).
  2. Write a small mirv-script (JS) that runs inside the game every frame: when the demo
     is loaded it jumps to the clip, locks the camera to the player's eyes, starts HLAE's
     recording at the start tick, stops it at the end tick and quits the game.
  3. Launch CS2 through HLAE with -insecure for offline capture only.
     HLAE renders frames from the game itself at a fixed fps: no screen capture, no focus
     needed, and game audio is written to a WAV.
  4. Mux the video with the audio into one MP4 with ffmpeg.

Usage:
  python record_clip.py --demo match.dem --player TestPlayer \
      --start-tick 13743 --end-tick 14667 --out clip.mp4
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import csv
import ctypes
from ctypes import wintypes
from functools import cache
from itertools import pairwise
import json
from math import ceil, isfinite
import os
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from pathlib import Path

from studio import (
    BroadcastHud, FAST_TEMPLATES, HUD_LABELS, HUD_PALETTES, SLOW_SCALE, TEMPLATES, hud_frames, merge_windows,
    branding_tile, logo_mark_tile, normalize_branding, slow_time, supports_localized_hud, trim_fast_segments,
)
from studio_audio import write_beat

HLAE_DIR = Path(os.environ.get("HLAE_DIR", str(Path.home() / "demolens-tools" / "hlae")))
WORK_ROOT = Path(os.environ.get("RENDER_WORK_DIR", str(Path.home() / "demolens-tools" / "work")))
CS2_EXE = Path(os.environ.get("CS2_EXE") or r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe")
TICKRATE = 64

SCRIPT = r"""
"use strict";
{
  // Records CFG.segments in order in one game session: seek, lock the camera, record, next.
  const id = 'demolens-clip';
  const CFG = __CFG__;
  let phase = 'load', i = 0, slot = null, configured = false, doneAt = 0, slowOn = false;
  function slow(on) {
    if (on === slowOn) return;
    slowOn = on;
    mirv.exec(`demo_timescale ${on ? CFG.slowScale : 1}`);
  }
  const log = (m) => mirv.message(`[demolens] ${m}\n`);
  function findSlot(name) {
    if (CFG.botSlot != null) {
      const bot = mirv.getEntityFromIndex(CFG.botSlot);
      return bot && bot.isPlayerController() && bot.getSteamId() === 0n &&
        (bot.getTeam() === 2 || bot.getTeam() === 3) ? CFG.botSlot : null;
    }
    for (let k = 0; k < 64; k++) {
      const e = mirv.getEntityFromIndex(k + 1);
      if (e !== null && e.isPlayerController() && e.getSanitizedPlayerName() === name) return k + 1;
    }
    return null;
  }
  function seek() {
    const s = CFG.segments[i];
    phase = 'seek';
    log(`segment ${i + 1}/${CFG.segments.length}: jumping to ${s.setup}`);
    mirv.exec(`demo_gototick ${s.setup}`);
  }
  function onFrame(e) {
    if (e.isBefore || !mirv.isPlayingDemo()) return;
    const t = mirv.getDemoTick();
    if (!Number.isFinite(t) || t < 0) return;
    if (phase === 'load') {
      if (t < CFG.rate) return;
      log(`demo loaded at tick ${t}`);
      seek();
      return;
    }
    const s = CFG.segments[i];
    if (phase === 'seek') {
      if (t < s.setup - 2 || t > s.start) return; // a jump backwards has not happened yet while t is past the start
      if (!configured) {
        for (const c of CFG.setupCmds) mirv.exec(c);
        configured = true;
      }
      slot = findSlot(s.player);
      log(`spectator slot ${slot}`);
      phase = 'armed';
    }
    if (CFG.botSlot != null && (phase === 'armed' || phase === 'rec')) {
      slot = findSlot(s.player);
      if (slot === null && phase === 'rec') {
        phase = 'quit';
        mirv.exec('mirv_streams record end');
        mirv.exec('quit');
        return;
      }
    } else if (phase === 'armed' && slot === null) slot = findSlot(s.player);
    if (phase === 'armed' && t >= s.start && slot === null) {
      phase = 'quit';
      log(`no spectator slot at tick ${t}`);
      mirv.exec('quit');
      return;
    }
    if (slot !== null && (phase === 'armed' || phase === 'rec')) mirv.exec(`spec_player ${slot}`);
    if (phase === 'rec' && CFG.slow.length) slow(CFG.slow.some((k) => t >= k - CFG.slowBefore && t < k + CFG.slowAfter));
    if (phase === 'armed' && t >= s.start) { phase = 'rec'; log(`record start at ${t}`); mirv.exec('mirv_streams record start'); }
    else if (phase === 'rec' && t >= s.end) {
      slow(false);
      log(`record end at ${t}`);
      mirv.exec('mirv_streams record end');
      i += 1;
      if (i < CFG.segments.length) seek(); else {
        if (CFG.botSlot != null) log(CFG.completion);
        phase = 'done'; doneAt = t;
      }
    }
    else if (phase === 'done' && t >= doneAt + CFG.rate) { phase = 'quit'; log('quit'); mirv.exec('cl_demo_predict 1'); mirv.exec('quit'); }
  }
  // AfxHookSource2 0.38 handles the callback as a property.
  const frames = mirv.events && mirv.events.clientFrameStageNotify;
  if (frames && typeof frames.on === 'function') frames.on(id, onFrame);
  else mirv.onClientFrameStageNotify = onFrame;
  log('script loaded');
}
"""


class RenderError(RuntimeError):
    pass


def find_tool(name: str = "ffmpeg") -> str:
    found = shutil.which(name)
    if found:
        return found
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        pkgs = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        for path in pkgs.glob(f"Gyan.FFmpeg*/**/bin/{name}.exe"):
            if path.is_file():
                return str(path)
    bundled = HLAE_DIR / "ffmpeg" / "bin" / f"{name}.exe"
    if sys.platform == "win32" and bundled.is_file():
        return str(bundled.absolute())
    raise RenderError(f"{name} not found (install Gyan.FFmpeg or use the HLAE ffmpeg/bin folder)")


def find_ffmpeg() -> str:
    return find_tool("ffmpeg")


def fwd(p: Path) -> str:
    return str(p).replace("\\", "/")


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


def _windows_cs2_running() -> bool:
    # The process-only Toolhelp snapshot does not open or alter any game process.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel.CreateToolhelp32Snapshot
    snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot.restype = wintypes.HANDLE
    first = kernel.Process32FirstW
    next_entry = kernel.Process32NextW
    first.argtypes = next_entry.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    first.restype = next_entry.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    handle = snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not handle or handle == ctypes.c_void_p(-1).value:
        raise OSError("Cannot create a process snapshot")
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        entry_pointer = ctypes.byref(entry)
        if not first(handle, entry_pointer):
            raise OSError("Cannot read the initial process entry")
        while True:
            if entry.szExeFile.casefold() == "cs2.exe":
                return True
            if not next_entry(handle, entry_pointer):
                if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                    raise OSError("Cannot finish reading the process snapshot")
                return False
    finally:
        if not close(handle):
            raise OSError("Cannot close the process snapshot handle")


def cs2_running() -> bool:
    try:
        if sys.platform == "win32":
            return _windows_cs2_running()
        # The fallback reads all rows to avoid localized "no matching tasks" messages.
        listing = subprocess.run(
            ["tasklist.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
            check=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        rows = list(csv.reader(listing.stdout.splitlines(), strict=True))
        if not rows or any(
            len(row) != 5 or not row[0].strip() or not re.fullmatch(r"[0-9]+", row[1]) for row in rows
        ):
            raise ValueError("invalid tasklist CSV")
    except (OSError, AttributeError, ctypes.ArgumentError, subprocess.SubprocessError, csv.Error, ValueError):
        raise RenderError("Cannot verify whether CS2 is running. Check Task Manager before retrying.") from None
    return any(row[0].casefold() == "cs2.exe" for row in rows)


def wait_for_cs2(running: bool, deadline: float, interval: float, failure: str) -> None:
    while cs2_running() != running:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RenderError(failure)
        time.sleep(min(interval, remaining))


def ffprobe_duration(path: Path, *, video_only: bool = False) -> float:
    cmd = [find_tool("ffprobe"), "-v", "error"]
    cmd += ["-select_streams", "v:0", "-show_entries", "stream=duration"] if video_only else ["-show_entries", "format=duration"]
    try:
        probe = subprocess.run([*cmd, "-of", "csv=p=0", str(path)], capture_output=True, text=True,
                               encoding="utf-8", timeout=20)
    except subprocess.TimeoutExpired as error:
        raise RenderError(f"Timed out reading the duration of {path.name}") from error
    except (OSError, UnicodeError) as error:
        raise RenderError(f"Could not read the duration of {path.name}") from error
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        duration = float("nan")
    if probe.returncode or not isfinite(duration) or duration <= 0:
        raise RenderError(f"Could not read a positive duration from {path.name}")
    return duration


# Web delivery bitrate cap by output height (the shorter side of the 16:9 recording)
MAXRATE_MBIT = {720: 6, 1080: 10, 1440: 18, 2160: 36}
WINDOWS_COMMAND_LIMIT = 32_767  # Includes the terminating NUL passed to CreateProcessW.


def square_layout(side: int, *, framed: bool, motion: bool = False) -> str:
    # An even inner width keeps YUV 4:2:0 boundaries stable at every quality.
    band = (side * 86 // 100) & ~1 if framed or motion else side
    background = "0x0D1729" if framed else "0x101420"
    return (f"scale={band}:{band}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={side}:{side}:(ow-iw)/2:(oh-ih)/2:color={background},setsar=1")


def square_accents(side: int) -> list[str]:
    """Original edge accents outside both the gameplay and the broadcast score card."""
    # Corner brackets surround the square gameplay band without covering any of the 16:9 action.
    inset, arm, thick = side * 5 // 100, side * 9 // 100, max(2, side // 180)
    top, bottom = side * 23 // 100, side * 76 // 100
    bottom_rule = side * 87 // 100
    purple, cyan, line = "0xA18BFF", "0x56D2E8", "0x283959"
    return [
        f"drawbox=x={inset}:y={top}:w={arm}:h={thick}:color={purple}:t=fill",
        f"drawbox=x={inset}:y={top}:w={thick}:h={arm}:color={purple}:t=fill",
        f"drawbox=x={side - inset - arm}:y={bottom}:w={arm}:h={thick}:color={cyan}:t=fill",
        f"drawbox=x={side - inset - thick}:y={bottom - arm}:w={thick}:h={arm}:color={cyan}:t=fill",
        f"drawbox=x={inset}:y={bottom_rule}:w={side - 2 * inset}:h={thick}:color={line}:t=fill",
    ]


def square_rule(side: int, fps: int, duration: float, take: int) -> str:
    """Slide a short highlight along the lower rule during this take."""
    inset, top = side * 5 // 100, side * 87 // 100
    width = (side * 18 // 100) & ~1
    height = max(2, (side // 180) & ~1)
    travel = side - 2 * inset - width
    full_duration = duration + 1 / fps  # The graphic cannot shorten the last gameplay frame.
    return (
        f"color=c=0x56D2E8:s={width}x{height}:r={fps}:d={full_duration:.6f}[rule{take}];"
        f"[framed{take}][rule{take}]overlay=x='{inset}+{travel}*min(1,t/{duration:.6f})':"
        f"y={top}:shortest=1[s{take}]"
    )


def join_takes(takes: list[tuple[Path, Path | None]], out: Path, fade: float = 0.25, *,
               size: tuple[int, int] = (1920, 1080), vertical: bool = False, fps: int = 60,
               template: str = "classic", accents: list[list[float]] | None = None,
               overlays: list[Path] | None = None, encoder: str = "h264_nvenc", beat: bool = False,
               shake: bool = False, freeze: bool = False, branding: dict | None = None) -> float:
    """Mux each take with its audio, fade the cuts, and concatenate into one web-ready MP4.
    Portrait and square layouts preserve the wide gameplay unless an explicit cropped template is selected."""
    out_w, out_h = (size[1], size[0]) if vertical else size
    square = not vertical and out_w == out_h
    uhd = min(size) >= 2160
    cmd = [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"]
    if uhd:
        cmd += ["-filter_complex_threads", "2"]
    for video, wav in takes:
        if uhd:
            cmd += ["-threads", "2"]
        cmd += ["-i", str(video)]
        cmd += ["-i", str(wav)] if wav else ["-f", "lavfi", "-t", "3600", "-i", "anullsrc=r=48000:cl=stereo"]
    for overlay in overlays or []:
        cmd += ["-f", "concat", "-safe", "0", "-i", str(overlay)]
    portrait_fill = f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}"
    if vertical and uhd:
        # Crop at source resolution to avoid upscaling the full widescreen frame before discarding its edges.
        crop_width = f"min(iw,2*trunc(ih*{out_w}/{out_h}/2))"
        crop_height = f"min(ih,2*trunc(iw*{out_h}/{out_w}/2))"
        portrait_fill = f"crop='{crop_width}':'{crop_height}',scale={out_w}:{out_h},setsar=1"
    filters, labels, impacts, total = [], [], [], 0.0
    for n, (video, _) in enumerate(takes):
        d = ffprobe_duration(video)
        beats = accents[n] if accents else []
        impacts.extend(total + at for at in beats)
        total += d
        if vertical and template == "hype":
            filters.append(f"[{2 * n}:v]{portrait_fill}[s{n}]")
        elif vertical:
            filters.append(f"[{2 * n}:v]split=2[bg{n}][fg{n}];"
                           f"[bg{n}]{portrait_fill},boxblur=30:6[b{n}];"
                           f"[fg{n}]scale={out_w}:-2[f{n}];[b{n}][f{n}]overlay=(W-w)/2:(H-h)/2[s{n}]")
        elif square:
            layout = square_layout(out_w, framed=template == "square", motion=bool(shake and beats))
            if template == "square":
                filters.extend([f"[{2 * n}:v]{layout},{','.join(square_accents(out_w))}[framed{n}]",
                                square_rule(out_w, fps, d, n)])
            else:
                filters.append(f"[{2 * n}:v]{layout}[s{n}]")
        else:
            filters.append(f"[{2 * n}:v]scale={out_w}:{out_h},setsar=1[s{n}]")
        video_fx = []
        if freeze and beats:
            gaps = []
            last_frame = round(d * fps) - 1
            hit_frames = sorted({ceil(at * fps) for at in beats if ceil(at * fps) < last_frame})
            for impact, following in pairwise([*hit_frames, last_frame]):
                end = min(impact + round(.16 * fps), following - 1)
                if impact < end:
                    gaps.append(f"between(n,{impact + 1},{end})")
            if gaps:
                video_fx += [f"select='not({'+'.join(gaps)})'", f"fps={fps}:start_time=0"]
        cut_fade = fade if len(takes) > 1 else 0
        if template in FAST_TEMPLATES:
            cut_fade = 0
        if template == "pulse" and beats:
            flash = "+".join(f"between(t,{at:.4f},{at + .11:.4f})" for at in beats)
            video_fx.append(f"eq=brightness=0.10:saturation=1.25:enable='{flash}'")
        if template == "hype":
            video_fx.append("eq=contrast=1.13:saturation=1.33:gamma=1.04")
        if beats and (template == "hype" or shake):
            video_fx.append(impact_camera(beats, fps, (out_w, out_h), punch=template == "hype", shake=shake))
        if template == "cinema":
            cut_fade = min(0.48, d / 3)
            video_fx += ["eq=contrast=1.09:saturation=0.78:brightness=-0.018",
                         "colorbalance=rs=-0.027:bs=0.045:rh=0.035:bh=-0.02", "vignette=PI/5"]
        audio_fx = [f"atrim=0:{d:.6f}"]
        if cut_fade:
            fades = f"t=in:d={cut_fade:.3f}", f"t=out:st={max(0, d - cut_fade):.3f}:d={cut_fade:.3f}"
            video_fx += [f"fade={spec}" for spec in fades]
            audio_fx += [f"afade={spec}" for spec in fades]
        output = f"g{n}" if overlays else f"v{n}"
        filters.append(f"[s{n}]{','.join(video_fx) or 'null'}[{output}]")
        if overlays:
            filters.append(f"[{output}][{2 * len(takes) + n}:v]overlay=shortest=1:eof_action=repeat[v{n}]")
        filters.append(f"[{2 * n + 1}:a]{','.join(audio_fx)}[a{n}]")
        labels.append(f"[v{n}][a{n}]")
    audio_out = "game" if beat else "a"
    video_out = "game_video" if branding else "v"
    filters.append(f"{''.join(labels)}concat=n={len(takes)}:v=1:a=1[{video_out}][{audio_out}]")
    if beat:
        beat_input = 2 * len(takes) + len(overlays or [])
        filters += ["[game]volume=0.9[game_mix]", f"[{beat_input}:a]volume=0.62[beat_mix]",
                    "[game_mix][beat_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.88:level=0:latency=1[a]"]
    encoding = ["-map", "[v]", "-map", "[a]",
            "-c:a", "aac", "-b:a", "160k",
            *video_encoder(encoder, 24),
            "-maxrate", f"{int(MAXRATE_MBIT[size[1]] * (1.5 if fps > 60 else 1))}M",
            "-bufsize", f"{int(MAXRATE_MBIT[size[1]] * 2 * (1.5 if fps > 60 else 1))}M", "-r", str(fps),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    with TemporaryDirectory(prefix="studio-compose-", dir=out.parent) as folder:
        work = Path(folder)
        if beat:
            bed = work / "beat.wav"
            write_beat(bed, total, impacts)
            cmd += ["-i", str(bed)]
        if branding:
            branding_input = 2 * len(takes) + len(overlays or []) + int(beat)
            append_branding(cmd, filters, work, branding, (out_w, out_h), total, branding_input)
        run_ffmpeg([*cmd, *filter_script(cmd[0], work, ";\n".join(filters)), *encoding], "clip composition")
    return ffprobe_duration(out)


def append_branding(cmd: list[str], filters: list[str], work: Path, branding: dict, size: tuple[int, int],
                    duration: float, first_input: int) -> None:
    # A short source can show both titles without overlap. The logo spans every frame.
    title_duration = min(1.6, duration / 2)
    timing = {
        "logo_text": "",
        "logo_mark": "",
        "intro_text": f":enable='lt(t,{title_duration:.6f})'",
        "outro_text": f":enable='gte(t,{duration - title_duration:.6f})'",
    }
    fields = [key for key in timing if key in branding]
    current = "game_video"
    for index, key in enumerate(fields):
        path = work / f"branding-{index}.png"
        if key == "logo_mark":
            x, y = logo_mark_tile(path, branding[key], size)
        else:
            x, y = branding_tile(path, branding[key], size, logo=key == "logo_text")
        cmd.extend(["-i", str(path)])
        output = "v" if index + 1 == len(fields) else f"branding{index}"
        filters.append(f"[{current}][{first_input + index}:v]"
                       f"overlay=x={x}:y={y}:eof_action=repeat{timing[key]}[{output}]")
        current = output


QUALITY = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440), "2160p": (3840, 2160)}
SLOW_BEFORE_S, SLOW_AFTER_S = 0.6, 0.9


def frame_size(quality: str, format: str) -> tuple[int, int]:
    """Return the game recording size. Portrait and square use widescreen gameplay."""
    width, height = QUALITY[quality]
    return (height * 4 // 3, height) if format in ("4:3", "4:3-stretched") else (width, height)


def composition_size(quality: str, format: str) -> tuple[int, int]:
    """Return the output dimensions before the optional portrait transform."""
    if format == "1:1":
        side = QUALITY[quality][1]
        return side, side
    return QUALITY[quality] if format == "4:3-stretched" else frame_size(quality, format)


def output_size(quality: str, format: str) -> tuple[int, int]:
    width, height = composition_size(quality, format)
    return (height, width) if format == "9:16" else (width, height)


def verify_video_size(path: Path, expected: tuple[int, int]) -> None:
    cmd = [find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
           "-of", "csv=p=0:s=x", str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired as error:
        raise RenderError("Timed out checking the rendered video dimensions") from error
    width, height = expected
    if result.returncode or result.stdout.strip() != f"{width}x{height}":
        raise RenderError(f"Rendered video dimensions do not match {width}x{height}")


def validate_rendered_video(path: Path, expected: tuple[int, int], max_bytes: int | None) -> float:
    """Check the final MP4 before upload and return its measured duration."""
    size = path.stat().st_size
    if size <= 0:
        raise RenderError("Rendered video is empty")
    if max_bytes is not None and size > max_bytes:
        raise RenderError(f"Rendered video exceeds the upload limit of {max_bytes} bytes")

    command = [find_tool("ffprobe"), "-v", "error", "-show_entries",
               "stream=codec_type,width,height:format=duration", "-of", "json", str(path)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=20)
    except subprocess.TimeoutExpired as error:
        raise RenderError("Timed out checking the rendered video") from error
    except (OSError, UnicodeError) as error:
        raise RenderError("Could not inspect the rendered video") from error
    if result.returncode or result.stderr.strip():
        raise RenderError("Could not inspect the rendered video")

    try:
        metadata = json.loads(result.stdout)
        streams = metadata["streams"]
        if not isinstance(streams, list) or not all(isinstance(stream, dict) for stream in streams):
            raise ValueError("Invalid stream list")
        raw_duration = metadata["format"]["duration"]
        if type(raw_duration) not in (float, int, str):
            raise ValueError("Invalid duration value")
        duration = float(raw_duration)
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise RenderError("Invalid rendered video metadata") from error
    if not isfinite(duration) or duration <= 0:
        raise RenderError("Rendered video duration must be finite and positive")
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video is None or not any(stream.get("codec_type") == "audio" for stream in streams):
        raise RenderError("Rendered video must have video and audio streams")
    width, height = expected
    if (video.get("width"), video.get("height")) != expected:
        raise RenderError(f"Rendered video dimensions do not match {width}x{height}")
    return duration


def impact_camera(beats: list[float], fps: int, size: tuple[int, int], *, punch: bool, shake: bool) -> str:
    zoom = "1"
    x, y = "iw/2-iw/zoom/2", "ih/2-ih/zoom/2"
    if punch:
        punches = "+".join(f"if(between(on/{fps},{at:.4f},{at + .27:.4f}),1-(on/{fps}-{at:.4f})/.27,0)"
                            for at in beats)
        zoom += f"+.22*min(1,{punches})"
    if shake:
        # Leave room to move the picture without exposing black edges.
        shakes = "+".join(f"if(between(on/{fps},{at:.4f},{at + .22:.4f}),1-(on/{fps}-{at:.4f})/.22,0)"
                           for at in beats)
        strength = f"min(1,{shakes})"
        zoom += f"+.075*{strength}"
        x += f"+(iw-iw/zoom)*.40*{strength}*sin(on*1.7+1.6)"
        y += f"+(ih-ih/zoom)*.40*{strength}*sin(on*1.3+.8)"
    width, height = size
    return f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={fps}"


def video_encoder(encoder: str, quality: int) -> list[str]:
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p5", "-cq", str(quality)]
    return ["-c:v", encoder, "-preset", "veryfast", "-crf", str(quality)]


@cache
def filter_script_option(ffmpeg: str) -> str:
    """FFmpeg 7 reads an option from a file with "-/filter_complex"; FFmpeg 8 dropped the old spelling."""
    try:
        first = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        first = ""
    version = re.match(r"ffmpeg version n?(\d+)\.", first or "")
    return "-filter_complex_script" if version and int(version[1]) < 7 else "-/filter_complex"


def filter_script(ffmpeg: str, directory: Path, graph: str) -> list[str]:
    path = directory / "filters.txt"
    path.write_text(graph, encoding="utf-8")
    return [filter_script_option(ffmpeg), str(path)]


def run_ffmpeg(cmd: list[str], step: str) -> None:
    if sys.platform == "win32":
        # subprocess serializes list arguments using the same Windows quoting rules.
        units = len(subprocess.list2cmdline(cmd).encode("utf-16-le", errors="surrogatepass")) // 2 + 1
        if units > WINDOWS_COMMAND_LIMIT:
            raise RenderError(f"{step} exceeds the Windows FFmpeg command limit ({units} of {WINDOWS_COMMAND_LIMIT}). "
                              "Use a shorter render work path or render fewer takes.")
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise RenderError(f"{step} failed: {result.stderr[-600:]}")


def join_clips(clips: list[Path], out: Path, *, options: dict | None = None, encoder: str = "h264_nvenc") -> float:
    """Join already composed matches, rebuilding timestamps and keeping audio aligned to their video."""
    options = options or {}
    fps = int(options.get("fps", 60))
    fmt = options.get("format", "16:9")
    width, height = composition_size(options.get("quality", "1080p"), fmt)
    maxrate = MAXRATE_MBIT[height] * (1.5 if fps > 60 else 1)
    if fmt == "9:16":
        width, height = height, width
    cmd = [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", "2"]
    filters, labels = [], []
    for index, clip in enumerate(clips):
        frames = round(ffprobe_duration(clip, video_only=True) * fps)
        if frames <= 0:
            raise RenderError(f"montage source {index + 1} has no video frames")
        samples = round(frames * 48000 / fps)
        cmd += ["-threads", "2", "-i", str(clip)]
        scale = square_layout(width, framed=False) if fmt == "1:1" else f"scale={width}:{height},setsar=1"
        filters += [f"[{index}:v]setpts=PTS-STARTPTS,fps={fps},{scale}[v{index}]",
                    f"[{index}:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad,atrim=end_sample={samples}[a{index}]"]
        labels.append(f"[v{index}][a{index}]")
    filters.append(f"{''.join(labels)}concat=n={len(clips)}:v=1:a=1[v][a]")
    with TemporaryDirectory(prefix="montage-join-", dir=out.parent) as folder:
        run_ffmpeg([*cmd, *filter_script(cmd[0], Path(folder), ";\n".join(filters)), "-map", "[v]", "-map", "[a]",
                    *video_encoder(encoder, 22), "-maxrate", f"{int(maxrate)}M", "-bufsize", f"{int(maxrate * 2)}M",
                    "-c:a", "aac", "-b:a", "160k", "-r", str(fps), "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(out)], "montage composition")
    return ffprobe_duration(out)


def slow_take(video: Path, wav: Path | None, windows: list[tuple[float, float]], fps: int,
              out_dir: Path, *, encoder: str = "h264_nvenc") -> tuple[Path, Path | None]:
    """Slow the given [start, end] second windows of one take to SLOW_SCALE speed (video and audio).
    Done after recording because CS2 demo playback ignores host/demo timescale."""
    dur = ffprobe_duration(video)
    cuts = [0.0]
    for a, b in merge_windows([(max(0, a), min(dur, b)) for a, b in windows]):
        cuts += [a, b]
    cuts.append(dur)
    pieces = [(cuts[i], cuts[i + 1], i % 2 == 1) for i in range(len(cuts) - 1) if cuts[i + 1] - cuts[i] > 0.01]
    vf, af = [], []
    for n, (a, b, slow) in enumerate(pieces):
        vf.append(f"[0:v]trim={a:.3f}:{b:.3f},setpts=(PTS-STARTPTS)" + (f"/{SLOW_SCALE}" if slow else "") + f"[v{n}]")
        af.append(f"[1:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS" + (f",atempo={SLOW_SCALE}" if slow else "") + f"[a{n}]")
    k = len(pieces)
    flt = ";".join(vf + ([] if not wav else af)
                   + [("".join(f"[v{n}]" for n in range(k)) + f"concat=n={k}:v=1:a=0,fps={fps}[vo]")]
                   + ([] if not wav else ["".join(f"[a{n}]" for n in range(k)) + f"concat=n={k}:v=0:a=1[ao]"]))
    ov, oa = out_dir / f"{video.stem}-slow.mp4", out_dir / f"{video.stem}-slow.wav"
    cmd = [find_ffmpeg(), "-y", "-v", "error", "-i", str(video)] + (["-i", str(wav)] if wav else [])
    encoding = ["-map", "[vo]", *video_encoder(encoder, 18), str(ov)]
    if wav:
        encoding += ["-map", "[ao]", str(oa)]
    with TemporaryDirectory(prefix="studio-slow-", dir=out_dir) as folder:
        run_ffmpeg([*cmd, *filter_script(cmd[0], Path(folder), flt), *encoding], "slow motion")
    return ov, (oa if wav else None)


def compose_takes(takes: list[tuple[Path, Path | None]], out: Path, starts: list[int], rate: int,
                  kills: list[int], player: str, snapshots: list[dict], *, size: tuple[int, int],
                  vertical: bool, fps: int, slowmo: bool, template: str, broadcast_hud: bool,
                  encoder: str = "h264_nvenc", beat: bool = False, shake: bool = False, freeze: bool = False,
                  victim_takes: dict[int, tuple[str, int]] | None = None, hud_lang: str = "en",
                  hud_palette: str = "default", branding: dict | None = None,
                  capture_plan: list[dict] | None = None) -> float:
    victim_takes = victim_takes or {}
    has_events = bool(kills or victim_takes)
    if not broadcast_hud and not beat and (not has_events or (not (slowmo or shake or freeze) and template not in FAST_TEMPLATES)):
        return join_takes(takes, out, size=size, vertical=vertical, fps=fps, template=template, encoder=encoder,
                          **({"branding": branding} if branding else {}))
    processed, accents, overlay_frames = [], [], []
    try:
        hud = BroadcastHud(size[::-1] if vertical else size, vertical, vertical and template == "hype",
                           lang=hud_lang, palette=hud_palette) if broadcast_hud else None
    except ImportError as error:
        raise RenderError("the broadcast HUD requires Pillow") from error
    except OSError as error:
        raise RenderError("could not load a font for the broadcast HUD") from error
    for index, ((video, wav), start) in enumerate(zip(takes, starts, strict=True)):
        duration = ffprobe_duration(video, video_only=True)
        if capture_plan:
            check_take_length(index + 1, duration, capture_plan[index], rate)
        victim = victim_takes.get(index)
        shot_player, shot_kills = (victim[0], [victim[1]]) if victim else (player, kills)
        events = [(kill - start) / rate for kill in shot_kills]
        windows = merge_windows([(max(0, event - SLOW_BEFORE_S), min(duration, event + SLOW_AFTER_S))
                                 for event in events if slowmo and -1 <= event <= duration + 1])
        windows = [(a, b) for a, b in windows if b - a > 0.05]
        take = slow_take(video, wav, windows, fps, video.parent, encoder=encoder) if windows else (video, wav)
        processed.append(take)
        accents.append([slow_time(event, windows) for event in events if 0 <= event < duration])
        if hud:
            frames = [(slow_time(at, windows), state, elapsed)
                      for at, state, elapsed in hud_frames(snapshots, start, duration, rate)]
            if victim:
                frames = [(at, {"score": state["score"], "round": state["round"]} if state else None, elapsed)
                          for at, state, elapsed in frames]
            cues = accents[index] if template == "hype" or size[0] == size[1] else []
            overlay_frames.append((shot_player, frames, ffprobe_duration(take[0]), cues))
    with ExitStack() as stack:
        overlays = []
        if hud:
            directory = Path(stack.enter_context(TemporaryDirectory(prefix="studio-hud-", dir=out.parent)))
            overlays = [hud.timeline(directory / str(index), frames, shot_player, duration, fps, cues)
                        for index, (shot_player, frames, duration, cues) in enumerate(overlay_frames)]
        return join_takes(processed, out, size=size, vertical=vertical, fps=fps, template=template,
                          accents=accents, overlays=overlays, encoder=encoder, beat=beat, shake=shake, freeze=freeze,
                          **({"branding": branding} if branding else {}))


def plan_takes(player: str, segments: list[list[int]], victim_views: list[dict] | None, rate: int) -> list[dict]:
    """Record each main span, then the victim views for the kills within it."""
    def take(who: str, start: int, end: int) -> dict:
        return {"player": who, "setup": max(rate, start - 2 * rate), "start": max(rate, start), "end": end}

    out = []
    for start, end in sorted(segments):
        out.append(take(player, start, end))
        for view in victim_views or []:
            if start <= view["tick"] <= end:
                out.append({**take(view["player"], view["start"], view["end"]), "victim_tick": view["tick"]})
    return out


def check_take_length(index: int, duration: float, segment: dict, rate: int) -> None:
    # HLAE can close a file early even when the console reports both tick markers.
    expected = (segment["end"] - segment["start"]) / rate
    if duration < expected - min(0.25, expected * 0.2):
        raise RenderError(f"Recording {index} truncated: {duration:.2f}s of {expected:.2f}s")


def _bot_completed(console: Path, marker: str) -> bool:
    # Old mirv-script builds have no file API. Only accept a fresh per-job
    # completion marker, never a partial take left by a lost spectator slot.
    try:
        with console.open("rb") as log:
            log.seek(max(0, log.seek(0, 2) - (1 << 20)))
            return b"[demolens] " + marker.encode("ascii") in log.read()
    except OSError:
        return False


def render_clip(demo: Path, player: str, segments: list[list[int]], out: Path, *, tickrate: float = TICKRATE,
                options: dict | None = None, kill_ticks: list[int] | None = None,
                hud_timeline: list[dict] | None = None, victim_views: list[dict] | None = None,
                timeout: int | None = None, log=print, bot_slot: int | None = None,
                capture_root: Path = WORK_ROOT) -> float:
    """Record each [start, end] tick span from `player`'s eyes, in one game session, into one MP4.
    Returns seconds of video. The job can include studio template options and HUD snapshots."""
    o = {"quality": "1080p", "fps": 60, "format": "16:9", "hud": True, "xray": False, "slowmo": False,
         "template": "classic", "broadcast_hud": False, "hud_lang": "en", "beat": False, "shake": False, "freeze": False,
         "hud_palette": "default",
         **(options or {})}
    try:
        branding = normalize_branding(o)
    except ValueError as error:
        raise RenderError(str(error)) from error
    except ImportError as error:
        raise RenderError("custom branding requires Pillow") from error
    if o["template"] not in TEMPLATES:
        raise RenderError("unknown montage template")
    if o["template"] == "square" and o["format"] != "1:1":
        raise RenderError("the Square template requires 1:1 output")
    if o["template"] == "hype" and o["format"] != "9:16":
        raise RenderError("the Hype template requires 9:16 output")
    if o["broadcast_hud"]:
        palette = o["hud_palette"]
        if not isinstance(palette, str) or palette not in HUD_PALETTES:
            raise RenderError("unknown broadcast HUD palette")
        lang = o["hud_lang"]
        if not isinstance(lang, str) or lang not in HUD_LABELS:
            raise RenderError("unknown broadcast HUD language")
        if lang != "en" and not supports_localized_hud():
            raise RenderError("no installed font covers the localized broadcast HUD labels")
    width, height = frame_size(o["quality"], o["format"])
    fps = int(o["fps"])
    if " " in str(capture_root):
        raise RenderError("RENDER_WORK_DIR must not contain spaces (it goes through the game's command line)")
    if bot_slot is not None and (type(bot_slot) is not int or not 1 <= bot_slot <= 64 or victim_views):
        raise RenderError("Offline bot capture requires one slot from 1 to 64 and no victim views")
    if not segments:
        raise RenderError("nothing to record")
    if cs2_running():
        raise RenderError("CS2 is already running; close it so the render can start its own instance")
    job = capture_root / time.strftime("job-%Y%m%d-%H%M%S")
    rec_dir = job / "rec"
    rec_dir.mkdir(parents=True)
    if " " in str(demo):  # the path goes through the game's command line unquoted
        shutil.copyfile(demo, job / "clip.dem")
        demo = job / "clip.dem"

    rate = int(round(tickrate))
    kills = sorted(set(kill_ticks or []))
    if o["template"] in FAST_TEMPLATES:
        segments = trim_fast_segments(segments, kills, rate, o["template"])
    segs = plan_takes(player, segments, victim_views, rate)
    seconds = sum(x["end"] - x["start"] for x in segs) / rate
    timeout = timeout or int(240 + seconds * 4 * (fps / 60) + 30 * len(segs))
    cfg = {
        "rate": rate,
        "botSlot": bot_slot,
        "completion": secrets.token_hex(16) if bot_slot is not None else None,
        "segments": segs,
        "slow": [],
        "setupCmds": [
            "volume 1",
            "r_show_build_info 0",
            "cl_hud_telemetry_frametime_show 0",
            "cl_hud_telemetry_ping_show 0",
            "cl_hud_telemetry_net_misdelivery_show 0",
            # TrueView shows the demo as the player saw it, so a shot no longer lands before the enemy peeks.
            # 2 forces it for demos recorded by an older game build, where CS2 would leave it off.
            "cl_demo_predict 2",
            "cl_trueview_show_status 0",
            "spec_mode 1",
            f"spec_show_xray {1 if o['xray'] else 0}",
            f"cl_drawhud {1 if o['hud'] and not o['broadcast_hud'] else 0}",
            "demoui",  # the demo playback bar is open by default; this toggles it off
            f'mirv_streams record name "{fwd(rec_dir)}"',
            f"mirv_streams record fps {fps}",
            "mirv_streams record screen enabled 1",
            "mirv_streams record screen settings afxFfmpeg",
            "mirv_streams record startMovieWav 1",
        ],
    }
    script = job / "clip.js"
    script.write_text(SCRIPT.replace("__CFG__", json.dumps(cfg)), encoding="utf-8")

    # Custom Loader passes game flags only through -cmdLine. Keep capture cvars
    # and Steam Cloud writes away from the player's normal CS2 configuration.
    profile = (job / "profile").absolute()
    (profile / "cfg").mkdir(parents=True)
    cmdline = (
        f"-steam -insecure -afxDisableSteamStorage +sv_lan 1 -novid -condebug -sw -width {width} -height {height} "
        f"+mirv_script_load {fwd(script)} +playdemo {fwd(demo)}"
    )
    hlae = [
        str(HLAE_DIR / "HLAE.exe"),
        "-noGui", "-autoStart", "-noConfig", "-customLoader",
        "-addEnv", f"USRLOCALCSGO={profile}",
        "-hookDllPath", str(HLAE_DIR / "x64" / "AfxHookSource2.dll"),
        "-programPath", str(CS2_EXE),
        "-cmdLine", cmdline,
    ]
    log(f"job {job.name}: {len(segs)} segment(s), {seconds:.1f}s")
    t0 = time.monotonic()
    cleanup = "If the recording session is still open, close it in CS2 before retrying."
    try:
        subprocess.Popen(hlae)
        # HLAE returns a launcher handle. An image-name match cannot establish who launched CS2.
        wait_for_cs2(True, t0 + min(120, timeout), 2, "CS2 did not start before the render deadline")
        wait_for_cs2(False, t0 + timeout, 3, f"timed out after {timeout}s (check the local CS2 console log)")
    except RenderError as error:
        raise RenderError(f"{error} {cleanup}") from error
    except KeyboardInterrupt:
        log(f"Recording interrupted. {cleanup}")
        raise
    log(f"game exited after {time.monotonic() - t0:.0f}s")
    if bot_slot is not None and not _bot_completed(CS2_EXE.parents[2] / "csgo" / "console.log", cfg["completion"]):
        raise RenderError("Bot capture did not finish with the requested spectator slot. Discarding partial footage.")

    takes = []
    for take in sorted(p for p in rec_dir.iterdir() if p.is_dir()):
        videos = [p for p in take.rglob("*") if p.suffix.lower() in (".mp4", ".mov", ".avi", ".mkv")]
        wavs = list(take.rglob("*.wav"))
        if videos:
            takes.append((videos[0], wavs[0] if wavs else None))
    if len(takes) != len(segs):
        hint = (" Check HLAE compatibility with the installed CS2 build, demo playback and HLAE FFmpeg settings."
                if not takes else "")
        raise RenderError(f"expected {len(segs)} recordings, got {len(takes)}.{hint}")

    if o["quality"] == "2160p":
        for index, (video, _) in enumerate(takes, 1):
            try:
                verify_video_size(video, (width, height))
            except RenderError as error:
                raise RenderError(f"UHD capture {index} rejected: {error}") from error

    out.parent.mkdir(parents=True, exist_ok=True)
    victim_takes = {index: (sg["player"], sg["victim_tick"]) for index, sg in enumerate(segs) if "victim_tick" in sg}
    total = compose_takes(takes, out, [sg["start"] for sg in segs], rate, kills, player, hud_timeline or [],
                          size=composition_size(o["quality"], o["format"]), vertical=o["format"] == "9:16",
                          fps=fps, slowmo=o["slowmo"],
                          template=o["template"], broadcast_hud=o["broadcast_hud"], beat=o["beat"],
                          shake=o["shake"], freeze=o["freeze"], victim_takes=victim_takes,
                          hud_lang=o["hud_lang"], hud_palette=o["hud_palette"], capture_plan=segs,
                          **({"branding": branding} if branding else {}))
    shutil.rmtree(job, ignore_errors=True)
    log(f"done: {out.stat().st_size / 1e6:.1f} MB, {total:.1f}s in {time.monotonic() - t0:.0f}s")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", required=True, type=Path)
    pov = ap.add_mutually_exclusive_group(required=True)
    pov.add_argument("--player", help="player name as it appears in the demo")
    pov.add_argument("--bot-slot", type=int, help="offline bot controller index (1 to 64)")
    ap.add_argument("--start-tick", required=True, type=int)
    ap.add_argument("--end-tick", required=True, type=int)
    ap.add_argument("--pre", type=float, default=3.0, help="seconds before start tick")
    ap.add_argument("--post", type=float, default=2.0, help="seconds after end tick")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--quality", default="1080p", choices=list(QUALITY))
    ap.add_argument("--format", default="16:9", choices=["16:9", "4:3", "4:3-stretched", "9:16", "1:1"])
    ap.add_argument("--no-hud", action="store_true")
    ap.add_argument("--xray", action="store_true")
    ap.add_argument("--slowmo", action="store_true")
    ap.add_argument("--template", default="classic", choices=TEMPLATES)
    ap.add_argument("--broadcast-hud", action="store_true")
    ap.add_argument("--hud-lang", default="en", choices=HUD_LABELS)
    ap.add_argument("--hud-palette", default="default", choices=HUD_PALETTES)
    ap.add_argument("--intro-text", default="")
    ap.add_argument("--outro-text", default="")
    ap.add_argument("--logo-text", default="")
    ap.add_argument("--logo-mark", default="", help="RGB hex plus colon and a 48 by 48 logo mask in base64")
    ap.add_argument("--beat", action="store_true")
    ap.add_argument("--shake", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--kill-ticks", default="", help="comma-separated confirmed kill ticks for timed effects")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    try:
        render_clip(args.demo.resolve(), args.player or f"BOT {args.bot_slot}",
                    [[args.start_tick - int(args.pre * TICKRATE), args.end_tick + int(args.post * TICKRATE)]],
                    args.out, bot_slot=args.bot_slot, options={"fps": args.fps, "quality": args.quality, "format": args.format,
                                       "hud": not args.no_hud, "slowmo": args.slowmo, "xray": args.xray,
                                       "template": args.template, "broadcast_hud": args.broadcast_hud,
                                       "hud_lang": args.hud_lang, "hud_palette": args.hud_palette, "beat": args.beat,
                                       "intro_text": args.intro_text, "outro_text": args.outro_text,
                                       "logo_text": args.logo_text, "logo_mark": args.logo_mark,
                                       "shake": args.shake, "freeze": args.freeze},
                    kill_ticks=[int(t) for t in args.kill_ticks.split(",") if t])
    except RenderError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
