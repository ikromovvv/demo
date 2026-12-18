import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import worker  # noqa: E402
import record_clip  # noqa: E402


def fake_run(gpu=True, nvenc=True, ffprobe=True):
    def run(cmd):
        if cmd[0] == "nvidia-smi":
            return (0, "NVIDIA A10G, 23028 MiB, 551.61\n") if gpu else (1, "not found")
        if cmd[0] == "ffprobe":
            return (0, "ffprobe version 7") if ffprobe else (1, "could not launch")
        if "-encoders" in cmd:
            return (0, "V....D h264_nvenc NVIDIA NVENC H.264\n")
        return (0, "") if nvenc else (1, "NVENC driver initialization failed")
    return run


class Preflight(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        (self.tmp / "hlae" / "x64").mkdir(parents=True)
        (self.tmp / "hlae" / "HLAE.exe").write_text("x")
        (self.tmp / "hlae" / "x64" / "AfxHookSource2.dll").write_text("x")
        self.capture_tools = self.tmp / "hlae" / "ffmpeg" / "bin"
        self.capture_tools.mkdir(parents=True)
        (self.capture_tools / "ffmpeg.exe").touch()
        (self.tmp / "cs2.exe").write_text("x")

    def checks(self, *, free_gb=20, **kw):
        args = dict(cs2_exe=self.tmp / "cs2.exe", hlae_dir=self.tmp / "hlae", work_dir=self.tmp / "work",
                    ffmpeg="ffmpeg", ffprobe="ffprobe", run=fake_run())
        args.update(kw)
        disk_usage = SimpleNamespace(free=free_gb * 1024 ** 3)
        with patch.object(worker.shutil, "disk_usage", return_value=disk_usage):
            return {n: (ok, d) for n, ok, d in worker.preflight(**args)}

    def test_a_ready_machine_passes_everything(self):
        c = self.checks(api_ready_url="http://x/ready", http_get=lambda u: 200)
        self.assertTrue(all(ok for ok, _ in c.values()), c)

    def test_disk_space_below_the_minimum_fails(self):
        c = self.checks(free_gb=19)
        self.assertEqual(c["Free disk >= 20 GB"], (False, "19 GB free"))
        self.assertEqual(self.checks(free_gb=20)["Free disk >= 20 GB"], (True, "20 GB free"))

    def test_each_missing_piece_is_reported_by_name(self):
        c = self.checks(run=fake_run(gpu=False), ffmpeg=None, ffprobe=None,
                        cs2_exe=self.tmp / "nope.exe", hlae_dir=self.tmp / "none")
        for name in ("NVIDIA GPU", "ffmpeg with NVENC", "ffprobe", "CS2 installed", "HLAE", "HLAE FFmpeg"):
            self.assertFalse(c[name][0], name)

    def test_hlae_ini_is_inspected_without_running_configured_executable(self):
        (self.capture_tools / "ffmpeg.exe").unlink()
        self.assertFalse(self.checks()["HLAE FFmpeg"][0])
        configured = self.tmp / "private 100% кадры.exe"
        configured.touch()
        ini = self.capture_tools.parent / "ffmpeg.ini"
        for encoding in ("utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                ini.write_text(f"; capture config\n[Ffmpeg]\nPath={configured}\n", encoding=encoding)
                run = Mock(side_effect=fake_run())
                checks = self.checks(run=run)
                self.assertTrue(checks["HLAE FFmpeg"][0])
                self.assertEqual([call.args[0][0] for call in run.call_args_list], ["nvidia-smi", "ffmpeg", "ffprobe"])
                self.assertNotIn(str(configured), repr(checks))

    def test_broken_hlae_ini_override_is_reported_even_with_bundle(self):
        ini = self.capture_tools.parent / "ffmpeg.ini"
        for payload in (
            "malformed config", "[Ffmpeg]\nPath=bin/ffmpeg.exe\n",
            f"[Ffmpeg]\nPath={self.tmp / 'missing.exe'}\n",
            ";" * (worker.MAX_FFMPEG_INI_BYTES + 1),
        ):
            with self.subTest(payload=payload[:64]):
                ini.write_text(payload, encoding="utf-8")
                self.assertFalse(self.checks()["HLAE FFmpeg"][0])

    def test_hlae_version_check_fails_only_the_observed_mismatch(self):
        game = self.tmp / "CS2 install" / "game"
        cs2 = game / "bin" / "win64" / "cs2.exe"
        cs2.parent.mkdir(parents=True)
        cs2.touch()
        steam_info = game / "csgo" / "steam.inf"
        steam_info.parent.mkdir()
        hlae = self.tmp / "hlae"
        hlae_notes = hlae / "changelog.xml"
        hook_notes = hlae / "AfxHookSource2_changelog.xml"

        def release(component, version):
            return f"<release><name>{component}</name><version>{version}</version><changes/></release>"

        def notes(path, *releases):
            xml = '<?xml version="1.0" encoding="UTF-8"?>\n<?xml-stylesheet type="text/xsl" href="changelog.xsl"?>'
            path.write_text(xml + f"<changelog>{''.join(releases)}</changelog>", encoding="utf-8")

        latest_hlae = release("HLAE", "2.193.2")
        latest_hook = release("AfxHookSource2", "0.42.2")
        notes(hlae_notes, latest_hlae)
        notes(hook_notes, latest_hook)
        steam_info.write_text("ClientVersion=2000628\nPatchVersion = 1.41.3.5\n", encoding="utf-8-sig")
        check = "HLAE / CS2 version check"
        passed, detail = self.checks(cs2_exe=cs2)[check]
        self.assertFalse(passed)
        self.assertIn("2.193.2", detail)
        self.assertIn("1.41.3.5", detail)
        self.assertIn("HLAE_DIR", detail)
        self.assertIn("2.189.4", detail)
        self.assertNotIn(str(self.tmp), detail)

        for content in ("PatchVersion=1.42.0.0\n", "PatchVersion=1.41.3.5\nPatchVersion=1.42.0.0\n",
                        "PatchVersion=1.41.3.5\n" + "#" * worker.MAX_STEAM_INFO_BYTES):
            with self.subTest(steam_info=content[:64]):
                steam_info.write_text(content, encoding="utf-8")
                passed, detail = self.checks(cs2_exe=cs2)[check]
                self.assertTrue(passed)
                self.assertIn("unverified", detail)
        steam_info.write_text("PatchVersion=1.41.3.5\n", encoding="utf-8")

        for content in ("<changelog>", f"<!DOCTYPE changelog><changelog>{latest_hook}</changelog>",
                        f"<changelog>{latest_hook}</changelog>" + " " * worker.MAX_HLAE_CHANGELOG_BYTES):
            with self.subTest(changelog=content[:64]):
                hook_notes.write_text(content, encoding="utf-8")
                passed, detail = self.checks(cs2_exe=cs2)[check]
                self.assertTrue(passed)
                self.assertIn("unverified", detail)

        notes(hlae_notes, release("HLAE", "2.194.0"), latest_hlae)
        notes(hook_notes, release("AfxHookSource2", "0.43.0"), latest_hook)
        passed, detail = self.checks(cs2_exe=cs2)[check]
        self.assertTrue(passed)
        self.assertIn("unverified", detail)

        notes(hlae_notes, release("HLAE", "2.189.5"))
        notes(hook_notes, release("AfxHookSource2", "0.38.5"))
        passed, detail = self.checks(cs2_exe=cs2)[check]
        self.assertFalse(passed)
        self.assertIn("2.189.5", detail)
        notes(hlae_notes, release("HLAE", "2.189.4"))
        notes(hook_notes, release("AfxHookSource2", "0.38.4"))
        passed, detail = self.checks(cs2_exe=cs2)[check]
        self.assertTrue(passed)
        self.assertIn("offline bot POV", detail)

    def test_directories_cannot_stand_in_for_binaries_or_files_for_work_directory(self):
        cs2 = self.tmp / "cs2.exe"
        cs2.unlink()
        cs2.mkdir()
        self.assertFalse(self.checks()["CS2 installed"][0])
        executable = self.tmp / "hlae" / "HLAE.exe"
        hook = self.tmp / "hlae" / "x64" / "AfxHookSource2.dll"
        for binary in (executable, hook):
            binary.unlink()
            binary.mkdir()
            self.assertFalse(self.checks()["HLAE"][0])
            binary.rmdir()
            binary.write_text("x")
        file = self.tmp / "existing-file"
        file.write_text("x")
        self.assertFalse(self.checks(work_dir=file)["Work dir path"][0])

    def test_listed_encoder_must_encode_a_frame(self):
        calls = []
        driver_failure = fake_run(nvenc=False)

        def run(cmd):
            calls.append(cmd)
            return driver_failure(cmd)

        self.assertFalse(self.checks(run=run)["ffmpeg with NVENC"][0])
        self.assertEqual(calls[1], [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror",
            "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=30",
            "-frames:v", "1", "-an", "-c:v", "h264_nvenc", "-preset", "p5",
            "-abort_on", "empty_output", "-f", "null", "-",
        ])
        self.assertEqual(calls[2], ["ffprobe", "-version"])
        self.assertFalse(self.checks(run=fake_run(ffprobe=False))["ffprobe"][0])

    def test_timeout_and_malformed_path_fail_without_printing_process_details(self):
        private_path = str(self.tmp / "private-ffmpeg.exe")
        for exc, path in (
            (subprocess.TimeoutExpired([private_path], 20, stderr="private debug output"), private_path),
            (ValueError("embedded null byte in " + private_path), private_path + "\0"),
            (FileNotFoundError(private_path), private_path),
        ):
            with self.subTest(exc=type(exc).__name__):
                def subprocess_run(cmd, *, capture_output, text, timeout):
                    self.assertEqual(timeout, 20)
                    self.assertTrue(capture_output and text)
                    if cmd[0] == path:
                        raise exc
                    return SimpleNamespace(returncode=0, stdout="tool ready", stderr="")

                with patch.object(worker.subprocess, "run", side_effect=subprocess_run):
                    c = self.checks(ffmpeg=path, run=worker._run)
                self.assertFalse(c["ffmpeg with NVENC"][0])
                self.assertNotIn(str(self.tmp), repr(c))
                self.assertNotIn("private debug output", repr(c))

    def test_spaces_in_the_work_dir_and_api_errors_fail(self):
        self.assertFalse(self.checks(work_dir=self.tmp / "my work")["Work dir has no spaces"][0])
        def boom(url):
            raise OSError(url)

        c = self.checks(api_ready_url="http://api.example/ready?token=example-secret", http_get=boom)
        self.assertFalse(c["API reachable"][0])
        self.assertNotIn("example-secret", repr(c))


class ToolDiscovery(unittest.TestCase):
    def test_windows_path_and_winget_precede_hlae_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            hlae = root / "hlae"
            bundled = hlae / "ffmpeg" / "bin"
            winget = root / "Microsoft" / "WinGet" / "Packages" / "Gyan.FFmpeg-test" / "bin"
            bundled.mkdir(parents=True)
            winget.mkdir(parents=True)
            with (patch.object(record_clip.sys, "platform", "win32"),
                  patch.object(record_clip, "HLAE_DIR", hlae), patch.dict(os.environ, {"LOCALAPPDATA": str(root)}),
                  patch.object(record_clip.shutil, "which") as which):
                for tool in ("ffmpeg", "ffprobe"):
                    with self.subTest(tool=tool):
                        bundle_exe, winget_exe = (folder / f"{tool}.exe" for folder in (bundled, winget))
                        bundle_exe.touch()
                        winget_exe.touch()
                        which.return_value = f"on-path-{tool}"
                        self.assertEqual(record_clip.find_tool(tool), f"on-path-{tool}")
                        which.return_value = None
                        self.assertEqual(record_clip.find_tool(tool), str(winget_exe))
                        winget_exe.unlink()
                        self.assertEqual(record_clip.find_tool(tool), str(bundle_exe))
                        bundle_exe.unlink()
                        bundle_exe.mkdir()
                        with self.assertRaisesRegex(record_clip.RenderError, f"{tool} not found"):
                            record_clip.find_tool(tool)


class PreflightCli(unittest.TestCase):
    def test_dotenv_paths_load_before_renderer_and_environment_overrides_them(self):
        source = Path(worker.__file__).parent
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "agent.py"
            shutil.copyfile(source / script.name, script)
            hlae = root / "custom-hlae"
            (hlae / "x64").mkdir(parents=True)
            (hlae / "HLAE.exe").touch()
            (hlae / "x64" / "AfxHookSource2.dll").touch()
            (hlae / "ffmpeg" / "bin").mkdir(parents=True)
            (hlae / "ffmpeg" / "bin" / "ffmpeg.exe").touch()
            cs2 = root / "custom-cs2.exe"
            cs2.touch()
            work = root / "custom-work"
            work.mkdir()
            config = {"CS2_EXE": str(cs2), "HLAE_DIR": str(hlae), "RENDER_WORK_DIR": str(work)}
            (root / ".env").write_text("".join(f"{key}={value}\n" for key, value in config.items()), encoding="utf-8")
            env = {key: value for key, value in os.environ.items() if key not in config}
            env["PYTHONPATH"] = str(source)
            harness = """
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch
import worker

real_preflight = worker.preflight

def preflight(**kwargs):
    kwargs.update(ffmpeg='ffmpeg', ffprobe='ffprobe', run=lambda cmd: (0, 'ready'),
                  http_get=lambda url: 200)
    return real_preflight(**kwargs)

with patch.object(worker, 'preflight', preflight), patch.object(
    worker.shutil, 'disk_usage', return_value=SimpleNamespace(free=20 * 1024 ** 3)
):
    sys.argv = [sys.argv[1], '--preflight']
    runpy.run_path(sys.argv[0], run_name='__main__')
"""
            command = [sys.executable, "-c", harness, str(script)]
            ready = subprocess.run(command, env=env, capture_output=True, text=True, timeout=20)
            for check in ("CS2 installed", "HLAE", "HLAE FFmpeg", "Work dir path"):
                self.assertIn(f"[ok] {check}:", ready.stdout, ready.stderr)

            override_env = dict(env, CS2_EXE=str(root / "missing.exe"), HLAE_DIR=str(root / "missing"),
                                RENDER_WORK_DIR=str(cs2))
            overridden = subprocess.run(command, env=override_env, capture_output=True, text=True, timeout=20)
            self.assertEqual(overridden.returncode, 1, overridden.stderr)
            for check in ("CS2 installed", "HLAE", "HLAE FFmpeg", "Work dir path"):
                self.assertIn(f"[FAIL] {check}:", overridden.stdout)

            import_check = """
import os
import runpy
import sys

runpy.run_path(sys.argv[1])
assert all(key not in os.environ for key in ('CS2_EXE', 'HLAE_DIR', 'RENDER_WORK_DIR'))
"""
            imported = subprocess.run([sys.executable, "-c", import_check, str(script)],
                                      env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(imported.returncode, 0, imported.stderr)


class Stats(unittest.TestCase):
    def test_time_and_cost_per_clip(self):
        p = Path(tempfile.mkdtemp()) / "s.jsonl"
        for wall, video in ((100, 20), (200, 40), (300, 60)):
            worker.record(p, job=1, ok=True, wall_s=wall, video_s=video)
        worker.record(p, job=2, ok=False, wall_s=50, error="x")
        s = worker.summarize(p, hourly_usd=1.2, utilisation=0.5)
        self.assertEqual((s["jobs"], s["succeeded"], s["failed"]), (4, 3, 1))
        self.assertEqual((s["avg_wall_s"], s["median_wall_s"], s["wall_per_video_s"]), (200.0, 200.0, 5.0))
        self.assertEqual(s["usd_per_clip"], round(1.2 * 200 / 3600 / 0.5, 4))  # an idle half of the hour is charged to the clips
        self.assertEqual(s["clips_per_hour_busy"], 18.0)

    def test_empty_or_damaged_logs_do_not_crash(self):
        d = Path(tempfile.mkdtemp())
        self.assertEqual(worker.summarize(d / "none.jsonl"), {"jobs": 0, "succeeded": 0, "failed": 0})
        (d / "bad.jsonl").write_text("not json\n" + json.dumps({"ok": True, "wall_s": 10, "video_s": 5}) + "\n")
        self.assertEqual(worker.summarize(d / "bad.jsonl")["succeeded"], 1)

    def test_unwritable_stats_never_raise(self):
        worker.record(Path(tempfile.mkdtemp()), job=1, ok=True)  # a directory, not a file


class Housekeeping(unittest.TestCase):
    def test_trim_cache_removes_least_recently_used_until_it_fits(self):
        d = Path(tempfile.mkdtemp())
        for i, age in enumerate((300, 200, 100)):
            f = d / f"{i}.dem"
            f.write_bytes(b"x" * 1000)
            os.utime(f, (time.time() - age, time.time() - age))
        self.assertEqual(worker.trim_cache(d, 2500), 1)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["1.dem", "2.dem"])
        self.assertEqual(worker.trim_cache(d / "missing", 0), 0)

    def test_stop_flag(self):
        s = worker.Stop()
        self.assertFalse(s.flag)
        s._handle()
        self.assertTrue(s.flag)


if __name__ == "__main__":
    unittest.main()


class WorkerAutostart(unittest.TestCase):
    def test_worker_flag_is_part_of_the_registered_command(self):
        import autostart
        self.assertEqual(autostart.command(Path("a.py"), "py.exe", ("--worker",))[-1], "--worker")
        self.assertEqual(autostart.command(Path("a.py"), "py.exe")[-1], "a.py")


class FrozenAutostart(unittest.TestCase):
    def test_packaged_build_registers_the_windowless_twin_without_a_script(self):
        import autostart
        d = Path(tempfile.mkdtemp())
        (d / "DemoLensAgent.exe").write_text("x")
        old_exe, old_frozen = sys.executable, getattr(sys, "frozen", None)
        sys.executable, sys.frozen = str(d / "DemoLensAgent.exe"), True
        try:
            self.assertEqual(autostart.command(Path("agent.py"), extra=("--worker",)), [str(d / "DemoLensAgent.exe"), "--worker"])  # no twin yet
            (d / "DemoLensAgentBg.exe").write_text("x")
            self.assertEqual(autostart.command(Path("agent.py")), [str(d / "DemoLensAgentBg.exe")])
        finally:
            sys.executable = old_exe
            if old_frozen is None:
                del sys.frozen
            else:
                sys.frozen = old_frozen
