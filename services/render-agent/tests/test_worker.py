import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import worker  # noqa: E402


def fake_run(gpu=True, nvenc=True):
    def run(cmd):
        if cmd[0] == "nvidia-smi":
            return (0, "NVIDIA A10G, 23028 MiB, 551.61\n") if gpu else (1, "not found")
        return (0, "V....D h264_nvenc NVIDIA NVENC H.264\n" if nvenc else "V....D libx264\n")
    return run


class Preflight(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "hlae" / "x64").mkdir(parents=True)
        (self.tmp / "hlae" / "HLAE.exe").write_text("x")
        (self.tmp / "hlae" / "x64" / "AfxHookSource2.dll").write_text("x")
        (self.tmp / "cs2.exe").write_text("x")

    def checks(self, *, free_gb=20, **kw):
        args = dict(cs2_exe=self.tmp / "cs2.exe", hlae_dir=self.tmp / "hlae", work_dir=self.tmp / "work", ffmpeg="ffmpeg", run=fake_run())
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

    def test_each_missing_piece_is_reported_by_name(self):
        c = self.checks(run=fake_run(gpu=False), ffmpeg=None, cs2_exe=self.tmp / "nope.exe", hlae_dir=self.tmp / "none")
        for name in ("NVIDIA GPU", "ffmpeg with NVENC", "CS2 installed", "HLAE"):
            self.assertFalse(c[name][0], name)
        self.assertFalse(self.checks(run=fake_run(nvenc=False))["ffmpeg with NVENC"][0])

    def test_spaces_in_the_work_dir_and_api_errors_fail(self):
        self.assertFalse(self.checks(work_dir=self.tmp / "my work")["Work dir has no spaces"][0])
        def boom(url): raise OSError("refused")
        c = self.checks(api_ready_url="http://x/ready", http_get=boom)
        self.assertFalse(c["API reachable"][0])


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
