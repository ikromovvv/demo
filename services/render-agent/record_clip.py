"""Render agent: record a real in-game POV clip from a CS2 demo with HLAE.

How it works:
  1. Copy the demo into a work folder (no game files are touched).
  2. Write a small mirv-script (JS) that runs inside the game every frame: when the demo
     is loaded it jumps to the clip, locks the camera to the player's eyes, starts HLAE's
     recording at the start tick, stops it at the end tick and quits the game.
  3. Launch CS2 through HLAE with -insecure (VAC off, so no ban risk; offline only).
     HLAE renders frames from the game itself at a fixed fps: no screen capture, no focus
     needed, and game audio is written to a WAV.
  4. Mux the video with the audio into one MP4 with ffmpeg.

Usage:
  python record_clip.py --demo match.dem --player TestPlayer \
      --start-tick 13743 --end-tick 14667 --out clip.mp4
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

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
  mirv.events.clientFrameStageNotify.on(id, (e) => {
    if (e.isBefore || !mirv.isPlayingDemo()) return;
    const t = mirv.getDemoTick();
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
      log(`player ${s.player} -> slot ${slot}`);
      phase = 'armed';
    }
    if (slot !== null && (phase === 'armed' || phase === 'rec')) mirv.exec(`spec_player ${slot}`);
    if (phase === 'rec' && CFG.slow.length) slow(CFG.slow.some((k) => t >= k - CFG.slowBefore && t < k + CFG.slowAfter));
    if (phase === 'armed' && t >= s.start) { phase = 'rec'; log(`record start at ${t}`); mirv.exec('mirv_streams record start'); }
    else if (phase === 'rec' && t >= s.end) {
      slow(false);
      log(`record end at ${t}`);
      mirv.exec('mirv_streams record end');
      i += 1;
      if (i < CFG.segments.length) seek(); else { phase = 'done'; doneAt = t; }
    }
    else if (phase === 'done' && t >= doneAt + CFG.rate) { phase = 'quit'; log('quit'); mirv.exec('quit'); }
  });
  log('script loaded');
}
"""


class RenderError(RuntimeError):
    pass


def find_tool(name: str = "ffmpeg") -> str:
    found = shutil.which(name)
    if found:
        return found
    pkgs = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Packages"
    for p in pkgs.glob(f"Gyan.FFmpeg*/**/bin/{name}.exe"):
        return str(p)
    raise RenderError(f"{name} not found (winget install Gyan.FFmpeg)")


def find_ffmpeg() -> str:
    return find_tool("ffmpeg")


def fwd(p: Path) -> str:
    return str(p).replace("\\", "/")


def cs2_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq cs2.exe", "/NH"], capture_output=True, text=True).stdout
    return "cs2.exe" in out


def ffprobe_duration(path: Path) -> float:
    probe = find_tool("ffprobe")
    out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


# Web delivery bitrate cap by output height (the shorter side of the 16:9 recording)
MAXRATE_MBIT = {720: 6, 1080: 10, 1440: 18}


def join_takes(takes: list[tuple[Path, Path | None]], out: Path, fade: float = 0.25, *,
               size: tuple[int, int] = (1920, 1080), vertical: bool = False, fps: int = 60) -> float:
    """Mux each take with its audio, fade the cuts, and concatenate into one web-ready MP4.
    vertical=True makes a 9:16 video: the 16:9 gameplay centered over a blurred, enlarged copy of itself."""
    out_w, out_h = (size[1], size[0]) if vertical else size
    cmd = [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"]
    for video, wav in takes:
        cmd += ["-i", str(video)]
        cmd += ["-i", str(wav)] if wav else ["-f", "lavfi", "-t", "3600", "-i", "anullsrc=r=48000:cl=stereo"]
    filters, labels, total = [], [], 0.0
    for n, (video, _) in enumerate(takes):
        d = ffprobe_duration(video)
        total += d
        if vertical:
            filters.append(f"[{2 * n}:v]split=2[bg{n}][fg{n}];"
                           f"[bg{n}]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},boxblur=30:6[b{n}];"
                           f"[fg{n}]scale={out_w}:-2[f{n}];[b{n}][f{n}]overlay=(W-w)/2:(H-h)/2[s{n}]")
        else:
            filters.append(f"[{2 * n}:v]scale={out_w}:{out_h},setsar=1[s{n}]")  # setsar: really stretch, no side bars
        if len(takes) == 1:
            filters.append(f"[s{n}]null[v{n}]")
            filters.append(f"[{2 * n + 1}:a]atrim=0:{d:.3f}[a{n}]")
        else:
            filters.append(f"[s{n}]fade=t=in:d={fade},fade=t=out:st={max(0, d - fade):.3f}:d={fade}[v{n}]")
            filters.append(f"[{2 * n + 1}:a]atrim=0:{d:.3f},afade=t=in:d={fade},"
                           f"afade=t=out:st={max(0, d - fade):.3f}:d={fade}[a{n}]")
        labels.append(f"[v{n}][a{n}]")
    filters.append(f"{''.join(labels)}concat=n={len(takes)}:v=1:a=1[v][a]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[v]", "-map", "[a]",
            "-c:a", "aac", "-b:a", "160k",
            "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "24",
            "-maxrate", f"{int(MAXRATE_MBIT[size[1]] * (1.5 if fps > 60 else 1))}M",
            "-bufsize", f"{int(MAXRATE_MBIT[size[1]] * 2 * (1.5 if fps > 60 else 1))}M", "-r", str(fps),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return total


QUALITY = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)}


def frame_size(quality: str, format: str) -> tuple[int, int]:
    """The resolution the game is started at. 4:3 keeps the quality's height (1080p -> 1440x1080) and the finished video is then
    stretched to the full 16:9 picture, as players see it on a stretched monitor; 9:16 is cut from 16:9."""
    width, height = QUALITY[quality]
    return (height * 4 // 3, height) if format == "4:3" else (width, height)


SLOW_SCALE, SLOW_BEFORE_S, SLOW_AFTER_S = 0.5, 0.6, 0.9  # playback speed and window around each kill


def slow_take(video: Path, wav: Path | None, windows: list[tuple[float, float]], fps: int,
              out_dir: Path) -> tuple[Path, Path | None]:
    """Slow the given [start, end] second windows of one take to SLOW_SCALE speed (video and audio).
    Done after recording because CS2 demo playback ignores host/demo timescale."""
    dur = ffprobe_duration(video)
    cuts = [0.0]
    for a, b in sorted(windows):
        a, b = max(a, cuts[-1]), min(b, dur)
        if b - a > 0.05:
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
    cmd = [find_ffmpeg(), "-y", "-v", "error", "-i", str(video)] + (["-i", str(wav)] if wav else []) + [
        "-filter_complex", flt, "-map", "[vo]", "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", str(ov)]
    if wav:
        cmd += ["-map", "[ao]", str(oa)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RenderError(f"slow-motion failed: {r.stderr[-400:]}")
    return ov, (oa if wav else None)


def plan_takes(player: str, segments: list[list[int]], victim_views: list[dict] | None, rate: int) -> list[dict]:
    """What to record, in order: each of the player's spans, followed by the victims' view of the kills made in it."""
    def take(who: str, start: int, end: int) -> dict:
        return {"player": who, "setup": max(rate, start - 2 * rate), "start": max(rate, start), "end": end}

    out = []
    for s, e in sorted(segments):
        out.append(take(player, s, e))
        out += [take(v["player"], v["start"], v["end"]) for v in victim_views or [] if s <= v["tick"] <= e]
    return out


def render_clip(demo: Path, player: str, segments: list[list[int]], out: Path, *, tickrate: float = TICKRATE,
                options: dict | None = None, kill_ticks: list[int] | None = None, victim_views: list[dict] | None = None,
                timeout: int | None = None, log=print) -> float:
    """Record each [start, end] tick span from `player`'s eyes, in one game session, into one MP4.
    options (see core-api matches/pricing.py): quality, fps, format, hud, xray, slowmo. Returns seconds of video."""
    o = {"quality": "1080p", "fps": 60, "format": "16:9", "hud": True, "xray": False, "slowmo": False, **(options or {})}
    width, height = frame_size(o["quality"], o["format"])
    fps = int(o["fps"])
    if " " in str(WORK_ROOT):
        raise RenderError("RENDER_WORK_DIR must not contain spaces (it goes through the game's command line)")
    if not segments:
        raise RenderError("nothing to record")
    if cs2_running():
        raise RenderError("CS2 is already running; close it so the render can start its own instance")
    job = WORK_ROOT / time.strftime("job-%Y%m%d-%H%M%S")
    rec_dir = job / "rec"
    rec_dir.mkdir(parents=True)
    if " " in str(demo):  # the path goes through the game's command line unquoted
        shutil.copyfile(demo, job / "clip.dem")
        demo = job / "clip.dem"

    rate = int(round(tickrate))
    segs = plan_takes(player, segments, victim_views, rate)
    seconds = sum(x["end"] - x["start"] for x in segs) / rate
    kills = sorted(kill_ticks or []) if o["slowmo"] else []
    timeout = timeout or int(240 + seconds * 4 * (fps / 60) + 30 * len(segs))  # jumping back in a demo is slow
    cfg = {
        "rate": rate,
        "segments": segs,
        "slow": [],
        "setupCmds": [
            "volume 1",
            "r_show_build_info 0",
            "cl_hud_telemetry_frametime_show 0",
            "cl_hud_telemetry_ping_show 0",
            "cl_hud_telemetry_net_misdelivery_show 0",
            "cl_trueview_show_status 0",
            "spec_mode 1",
            f"spec_show_xray {1 if o['xray'] else 0}",
            f"cl_drawhud {1 if o['hud'] else 0}",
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

    cmdline = (
        f"-insecure -novid -condebug -sw -width {width} -height {height} "
        f"+mirv_script_load {fwd(script)} +playdemo {fwd(demo)}"
    )
    hlae = [
        str(HLAE_DIR / "HLAE.exe"),
        "-noGui", "-autoStart", "-noConfig", "-afxDisableSteamStorage", "-customLoader",
        "-hookDllPath", str(HLAE_DIR / "x64" / "AfxHookSource2.dll"),
        "-programPath", str(CS2_EXE),
        "-cmdLine", cmdline,
    ]
    log(f"job {job.name}: {player}, {len(segs)} segment(s), {seconds:.1f}s")
    t0 = time.time()
    subprocess.Popen(hlae)

    # The game quits itself after recording; wait for cs2.exe to appear and then exit.
    try:
        while not cs2_running():
            if time.time() - t0 > 120:
                raise RenderError("CS2 did not start")
            time.sleep(2)
        while cs2_running():
            if time.time() - t0 > timeout:
                subprocess.run(["taskkill", "/IM", "cs2.exe", "/F"], capture_output=True)
                raise RenderError(f"timed out after {timeout}s (see {job} and game/csgo/console.log)")
            time.sleep(3)
    except KeyboardInterrupt:
        # This game was started by us (we refuse to start while CS2 is already open), so close it rather than leave it recording.
        subprocess.run(["taskkill", "/IM", "cs2.exe", "/F"], capture_output=True)
        raise
    log(f"game exited after {time.time() - t0:.0f}s")

    takes = []
    for take in sorted(p for p in rec_dir.iterdir() if p.is_dir()):
        videos = [p for p in take.rglob("*") if p.suffix.lower() in (".mp4", ".mov", ".avi", ".mkv")]
        wavs = list(take.rglob("*.wav"))
        if videos:
            takes.append((videos[0], wavs[0] if wavs else None))
    if len(takes) != len(segs):
        raise RenderError(f"expected {len(segs)} recordings, got {len(takes)} in {rec_dir}")

    if kills:
        slowed = []
        for (video, wav), sg in zip(takes, segs):
            wins = [((k - sg["start"]) / rate - SLOW_BEFORE_S, (k - sg["start"]) / rate + SLOW_AFTER_S)
                    for k in kills if sg["start"] - rate <= k <= sg["end"] + rate]
            slowed.append(slow_take(video, wav, wins, fps, video.parent) if wins else (video, wav))
        takes = slowed
    out.parent.mkdir(parents=True, exist_ok=True)
    total = join_takes(takes, out, size=QUALITY[o["quality"]], vertical=o["format"] == "9:16", fps=fps)
    shutil.rmtree(job, ignore_errors=True)
    log(f"done: {out} ({out.stat().st_size / 1e6:.1f} MB, {total:.1f}s) in {time.time() - t0:.0f}s")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", required=True, type=Path)
    ap.add_argument("--player", required=True, help="player name as it appears in the demo")
    ap.add_argument("--start-tick", required=True, type=int)
    ap.add_argument("--end-tick", required=True, type=int)
    ap.add_argument("--pre", type=float, default=3.0, help="seconds before start tick")
    ap.add_argument("--post", type=float, default=2.0, help="seconds after end tick")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--quality", default="1080p", choices=list(QUALITY))
    ap.add_argument("--format", default="16:9", choices=["16:9", "4:3", "9:16"])
    ap.add_argument("--no-hud", action="store_true")
    ap.add_argument("--xray", action="store_true")
    ap.add_argument("--slowmo", action="store_true")
    ap.add_argument("--kill-ticks", default="", help="comma-separated ticks, for --slowmo")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    try:
        render_clip(args.demo, args.player,
                    [[args.start_tick - int(args.pre * TICKRATE), args.end_tick + int(args.post * TICKRATE)]],
                    args.out, options={"fps": args.fps, "quality": args.quality, "format": args.format,
                                       "hud": not args.no_hud, "slowmo": args.slowmo, "xray": args.xray},
                    kill_ticks=[int(t) for t in args.kill_ticks.split(",") if t])
    except RenderError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
