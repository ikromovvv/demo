import array
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent
from record_clip import RenderError, join_clips


class MultiMatchTests(unittest.TestCase):
    def test_indexed_download_replaces_corrupt_cache_and_rejects_mismatched_response(self):
        data = b"demo"
        sha = hashlib.sha256(data).hexdigest()
        api = Mock()
        job = {"id": 14, "demo_sha256": sha, "demo_size": len(data)}
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)):
            dest = Path(folder) / f"{sha}.dem"
            dest.write_bytes(b"fake")
            api._open.side_effect = [io.BytesIO(b"fake"), io.BytesIO(data)]
            with self.assertRaisesRegex(RenderError, "expected size and SHA-256"):
                agent.Api.download_demo(api, job, source_index=1)
            self.assertEqual(list(Path(folder).glob("*.part")), [])
            self.assertEqual(agent.Api.download_demo(api, job, source_index=1), dest)
            self.assertEqual(dest.read_bytes(), data)
            self.assertEqual(agent.Api.download_demo(api, job, source_index=1), dest)
            self.assertEqual(api._open.call_args_list, [call("/render/jobs/14/demo?source=1", timeout=600)] * 2)

    def test_renders_sources_in_claim_order_uploads_once_and_cleans_up_after_failure(self):
        victim_views = [{"player": "victim", "tick": 210, "start": 80, "end": 240}]
        sources = [{"player_name": "first", "segments": [[200, 300]], "tickrate": 50, "kill_ticks": [210],
                    "hud_timeline": [{"tick": 200}], "victim_views": victim_views},
                   {"player_name": "second", "start_tick": 64, "end_tick": 128}]
        job = {"id": 14, "sources": sources, "options": {"format": "4:3", "beat": True}}

        def render(demo, player, segments, out, **kwargs):
            (kwargs["capture_root"] / f"raw-{player}").touch()
            if fail and player == "second":
                raise RenderError("second capture failed")
            out.write_text(player)
            return 2

        def join(clips, out, **kwargs):
            self.assertEqual(kwargs["options"], job["options"])
            out.write_text(" ".join(clip.read_text() for clip in clips))
            return 3

        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as folder:
                api = Mock()
                api.download_demo.side_effect = [Path("demo0"), Path("demo1")]
                api.complete.side_effect = lambda pk, out, seconds: self.assertEqual(
                    (pk, out.read_text(), seconds), (14, "first second", 3))
                done = threading.Event()
                with patch.object(agent, "OUT_DIR", Path(folder)), patch.object(agent.worker, "record") as stats, \
                     patch.object(agent, "keep_alive", return_value=done) as keep_alive, \
                     patch.object(agent, "render_clip", side_effect=render) as capture, \
                     patch.object(agent, "join_clips", side_effect=join) as compose:
                    agent.run_job(api, job)
                keep_alive.assert_called_once_with(api, 14)
                self.assertTrue(done.is_set())
                self.assertEqual(api.download_demo.call_args_list,
                                 [call({**source, "id": 14}, source_index=i) for i, source in enumerate(sources)])
                first, second = capture.call_args_list
                self.assertEqual(first.args[:3], (Path("demo0"), "first", [[200, 300]]))
                self.assertEqual(second.args[:3], (Path("demo1"), "second", [[64, 128]]))
                self.assertEqual(first.kwargs["tickrate"], 50)
                self.assertEqual(first.kwargs["hud_timeline"], [{"tick": 200}])
                self.assertEqual(first.kwargs["kill_ticks"], [210])
                self.assertEqual(first.kwargs["victim_views"], victim_views)
                self.assertIsNone(second.kwargs["victim_views"])
                self.assertEqual(list(Path(folder).iterdir()), [])
                if fail:
                    api.complete.assert_not_called()
                    compose.assert_not_called()
                    api.fail.assert_called_once_with(14, "second capture failed")
                else:
                    self.assertEqual(api.complete.call_count, 1)
                    api.fail.assert_not_called()
                    self.assertEqual(stats.call_args.kwargs["game_s"], 3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_native_ffmpeg_joins_decodable_4_3_video_and_aligned_audio(self):
        def ffmpeg(*args):
            return subprocess.check_output(["ffmpeg", "-v", "error", *map(str, args)])

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            clips = [root / "red clip.mp4", root / "blue clip.mp4"]
            for path, color, video_s, audio_s, frequency, rate in zip(
                    clips, ("red", "blue"), (0.5, 0.75), (0.25, 0.9), (440, 880), (44100, 48000)):
                ffmpeg("-f", "lavfi", "-i", f"color={color}:s=320x240:r=24:d={video_s}",
                       "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate={rate}:duration={audio_s}",
                       "-c:v", "libx264", "-c:a", "aac", path)
            out = root / "montage.mp4"
            duration = join_clips(clips, out, options={"quality": "720p", "format": "4:3", "fps": 24}, encoder="libx264")
            self.assertAlmostEqual(duration, 1.25, delta=0.05)
            streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", out]))["streams"]
            video, audio = streams
            self.assertEqual((video["width"], video["height"], video["r_frame_rate"]), (960, 720, "24/1"))
            self.assertEqual((audio["codec_name"], audio["channels"], audio["sample_rate"]), ("aac", 2, "48000"))

            def pixel(at):
                return ffmpeg("-ss", at, "-i", out, "-frames:v", 1, "-vf", "crop=2:2", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")[:3]

            red, _, _ = pixel(.1)
            _, _, blue = pixel(.6)
            self.assertGreater(red, 230)
            self.assertGreater(blue, 230)
            samples = array.array("h", ffmpeg("-i", out, "-vn", "-ac", 1, "-f", "s16le", "-"))
            self.assertGreater(max(samples[4800:9600]), 1000)
            self.assertLess(max(samples[16000:21000]), 100)
            self.assertGreater(max(samples[25000:30000]), 1000)

            stretched = root / "stretched montage.mp4"
            duration = join_clips(clips, stretched, options={"quality": "720p", "format": "4:3-stretched", "fps": 24},
                                  encoder="libx264")
            self.assertAlmostEqual(duration, 1.25, delta=0.05)
            stretched_video = json.loads(subprocess.check_output(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", stretched]))["streams"][0]
            self.assertEqual((stretched_video["width"], stretched_video["height"], stretched_video["sample_aspect_ratio"]),
                             (1280, 720, "1:1"))


if __name__ == "__main__":
    unittest.main()
