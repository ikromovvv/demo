import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless

import agent
import record_clip as render
import worker


class UhdTests(TestCase):
    def test_uhd_dimensions_by_aspect_ratio(self):
        expected = {"16:9": (3840, 2160), "9:16": (2160, 3840), "1:1": (2160, 2160),
                    "4:3": (2880, 2160), "4:3-stretched": (3840, 2160)}
        for format, size in expected.items():
            with self.subTest(format=format):
                self.assertEqual(render.output_size("2160p", format), size)
        self.assertEqual(render.frame_size("2160p", "4:3-stretched"), (2880, 2160))

    def test_probe_requires_ffprobe_nvenc_both_orientations_and_disk(self):
        free = SimpleNamespace(free=worker.MIN_FREE_GB * 1024 ** 3)
        run = mock.Mock(return_value=(0, ""))
        with mock.patch.object(worker.shutil, "disk_usage", return_value=free):
            self.assertTrue(worker.uhd_ready(Path("work"), "ffmpeg", "ffprobe", run=run))
            probe, landscape, portrait = [call.args[0] for call in run.call_args_list]
            self.assertEqual(probe, ["ffprobe", "-version"])
            for size, cmd in (("3840x2160", landscape), ("2160x3840", portrait)):
                self.assertIn(f"color=c=black:s={size}:r=120", cmd)
                self.assertIn("h264_nvenc", cmd)
            run.side_effect = [(0, ""), (0, ""), (1, "")]
            self.assertFalse(worker.uhd_ready(Path("work"), "ffmpeg", "ffprobe", run=run))
            run.reset_mock()
            free.free -= 1
            self.assertFalse(worker.uhd_ready(Path("work"), "ffmpeg", "ffprobe", run=run))
            run.assert_not_called()

    def test_claim_and_linked_heartbeat_advertise_only_probed_capability_with_space(self):
        with mock.patch.object(agent.Api, "_load_device", return_value={"access": "test"}):
            for enabled, disk in ((False, True), (True, False), (True, True)):
                api = agent.Api("https://example.test", "", "test", uhd_v1=enabled)
                with (mock.patch.object(worker, "uhd_disk_available", return_value=disk),
                      mock.patch.object(api, "post_json", return_value={"job": None}) as post):
                    api.heartbeat("idle")
                    api.claim()
                self.assertEqual([call.args[0] for call in post.call_args_list], ["/render/heartbeat", "/render/claim"])
                for call in post.call_args_list:
                    self.assertIs(call.args[1]["uhd_v1"], enabled and disk)

    def test_uhd_job_verifies_limit_and_dimensions_before_upload(self):
        for ready, cap, correct_size, success in ((False, 5, True, False), (True, 2, True, False),
                                                  (True, 5, False, False), (True, 5, True, True)):
            with self.subTest(ready=ready, cap=cap, correct_size=correct_size), TemporaryDirectory() as folder:
                job = {"id": 7, "max_output_bytes": cap, "player_name": "player", "segments": [[0, 64]],
                       "options": {"quality": "2160p", "format": "9:16"}}
                api = mock.Mock()
                api.can_render_uhd.return_value = ready
                api.download_demo.return_value = Path("demo.dem")

                def write_file(_demo, _player, _segments, out, **_kwargs):
                    out.write_bytes(b"mp4")
                    return 1

                error = None if correct_size else render.RenderError("Wrong dimensions")
                with (mock.patch.object(agent, "OUT_DIR", Path(folder)),
                      mock.patch.object(agent.worker, "record"),
                      mock.patch.object(agent, "keep_alive", return_value=Event()),
                      mock.patch.object(agent, "render_clip", side_effect=write_file),
                      mock.patch.object(render, "find_tool", return_value="ffprobe"),
                      mock.patch.object(render.subprocess, "run", side_effect=error, return_value=SimpleNamespace(
                          returncode=0, stderr="", stdout='{"streams":[{"codec_type":"video","width":2160,"height":3840},'
                          '{"codec_type":"audio"}],"format":{"duration":"1.0"}}')) as verify):
                    agent.run_job(api, job)
                self.assertEqual(api.complete.call_count, int(success))
                self.assertEqual(api.fail.call_count, int(not success))
                if ready and cap >= 3:
                    verify.assert_called_once()
                else:
                    verify.assert_not_called()

    def test_a_lower_resolution_raw_take_fails_before_composing_and_cleans_up(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "out"
            output.mkdir()
            sentinel = output / "existing.mp4"
            sentinel.write_bytes(b"keep")
            demo = root / "cached.dem"
            demo.write_bytes(b"keep this too")
            job = {"id": 7, "player_name": "player", "segments": [[0, 64], [128, 192]],
                   "options": {"quality": "2160p", "format": "4:3-stretched"}}
            api = mock.Mock()
            api.can_render_uhd.return_value = True
            api.download_demo.return_value = demo

            def capture(hlae):
                self.assertIn("-width 2880 -height 2160 ", hlae[-1])
                temporary = next(output.glob("clip-7-*"))
                clips = next(temporary.glob("job-*")) / "rec"
                for index in range(2):
                    take = clips / f"{index}"
                    take.mkdir()
                    (take / "capture.mp4").write_bytes(b"synthetic capture")

            def probe(cmd, **kwargs):
                raw = Path(cmd[-1])
                self.assertTrue(raw.is_relative_to(output))
                return SimpleNamespace(returncode=0, stdout="2880x2160" if raw.parent.name == "0" else "1440x1080")

            with (mock.patch.object(agent, "OUT_DIR", output),
                  mock.patch.object(agent.worker, "record"),
                  mock.patch.object(agent, "keep_alive", return_value=Event()),
                  mock.patch.object(render, "cs2_running", side_effect=[False, True, False]),
                  mock.patch.object(render.subprocess, "Popen", side_effect=capture),
                  mock.patch.object(render.subprocess, "run", side_effect=probe) as ffprobe,
                  mock.patch.object(render, "find_tool", return_value="ffprobe"),
                  mock.patch.object(render, "compose_takes") as compose):
                agent.run_job(api, job)

            self.assertEqual(ffprobe.call_count, 2)
            compose.assert_not_called()
            api.complete.assert_not_called()
            api.fail.assert_called_once_with(7, "UHD capture 2 rejected: Rendered video dimensions do not match 2880x2160")
            self.assertEqual(list(output.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_bytes(), b"keep")
            self.assertEqual(demo.read_bytes(), b"keep this too")

    @skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_synthetic_portrait_clip_and_montage_keep_uhd_dimensions_and_audio(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, clip, classic, montage = (root / f"{name}.mp4" for name in ("source", "clip", "classic", "montage"))
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x180:r=2:d=1",
                            "-c:v", "libx264", str(source)], check=True)
            quality, format = "2160p", "9:16"
            for path, template in ((clip, "hype"), (classic, "classic")):
                render.join_takes([(source, None)], path, size=render.composition_size(quality, format), vertical=True,
                                  fps=2, template=template, encoder="libx264")
            duration = render.join_clips([clip, classic], montage, options={"quality": quality, "format": format, "fps": 2},
                                         encoder="libx264")
            self.assertAlmostEqual(duration, 2, delta=0.1)
            for path in (clip, classic, montage):
                render.verify_video_size(path, (2160, 3840))
                audio = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0",
                                                 "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)])
                self.assertEqual(audio.strip(), b"aac")
            with self.assertRaises(render.RenderError):
                render.verify_video_size(montage, (3840, 2160))
