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
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent
from record_clip import RenderError, join_clips


class MultiMatchTests(unittest.TestCase):
    def test_invalid_demo_size_is_rejected_before_cache_or_network_io(self):
        api = Mock()
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder) / "cache"):
            for size in (0, -1, True, "4", 4.0, None):
                with self.subTest(size=size), self.assertRaisesRegex(RenderError, "invalid demo size"):
                    agent.Api.download_demo(api, {"id": 14, "demo_sha256": "a" * 64, "demo_size": size})
            with self.assertRaisesRegex(RenderError, "invalid demo size"):
                agent.Api.download_demo(api, {"id": 14, "demo_sha256": "a" * 64})
            self.assertFalse(agent.DEMO_CACHE.exists())
            api._open.assert_not_called()

    def test_demo_content_length_is_checked_before_body_read(self):
        data = b"demo"
        job = {"id": 14, "demo_sha256": hashlib.sha256(data).hexdigest(), "demo_size": len(data)}
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)):
            for values in (("5",), ("+4",), ("4, 4",), ("4", "4")):
                with self.subTest(values=values):
                    with patch.object(agent, "NamedTemporaryFile") as staging:
                        response = io.BytesIO(data)
                        response.read = Mock(side_effect=AssertionError("unexpected read"))
                        response.headers = Message()
                        for value in values:
                            response.headers["Content-Length"] = value
                        api = Mock()
                        api._open.return_value = response
                        with self.assertRaisesRegex(RenderError, "Content-Length"):
                            agent.Api.download_demo(api, job)
                        staging.assert_not_called()
                        response.read.assert_not_called()
                        self.assertTrue(response.closed)

            response = io.BytesIO(data)
            response.headers = Message()
            response.headers["Content-Length"] = "004"
            api._open.return_value = response
            self.assertEqual(agent.Api.download_demo(api, job).read_bytes(), data)

    def test_demo_overrun_and_truncation_leave_existing_cache_untouched(self):
        block = 1 << 20
        data = b"a" * (block + 3)
        sha = hashlib.sha256(data).hexdigest()
        job = {"id": 14, "demo_sha256": sha, "demo_size": len(data)}
        api = Mock()

        class EndlessResponse(io.BytesIO):
            def read(self, size):
                return b"a" * size

        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)):
            dest = Path(folder) / f"{sha}.dem"
            dest.write_bytes(b"previous")
            for response, error, reads in (
                (EndlessResponse(), "exceeded the expected size", [call(block), call(4)]),
                (io.BytesIO(data + b"x"), "exceeded the expected size", [call(block), call(4)]),
                (io.BytesIO(data[:-1]), "expected size and SHA-256", [call(block), call(4), call(2)]),
            ):
                with self.subTest(response=response):
                    response.read = Mock(side_effect=response.read)
                    api._open.return_value = response
                    with self.assertRaisesRegex(RenderError, error):
                        agent.Api.download_demo(api, job)
                    self.assertEqual(response.read.call_args_list, reads)
                    self.assertTrue(response.closed)
                    self.assertEqual(dest.read_bytes(), b"previous")
                    self.assertEqual(list(Path(folder).iterdir()), [dest])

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

    def test_locked_capture_directory_preserves_interruption_and_original_failure(self):
        job = {"id": 14, "player_name": "player", "segments": [[0, 64]]}
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "OUT_DIR", Path(folder)):
            for error in (KeyboardInterrupt(), RenderError("capture failed")):
                api = Mock()
                stopped = threading.Event()
                with (self.subTest(error=error),
                      patch.object(agent, "TemporaryDirectory") as work,
                      patch.object(agent, "keep_alive", return_value=stopped),
                      patch.object(agent, "render_clip", side_effect=error),
                      patch.object(agent.worker, "record"),
                      patch.object(agent, "log") as log):
                    work.return_value.name = folder
                    work.return_value.cleanup.side_effect = PermissionError("file locked")
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            agent.run_job(api, job)
                        api.release.assert_called_once_with(14)
                        api.fail.assert_not_called()
                    else:
                        agent.run_job(api, job)
                        api.fail.assert_called_once_with(14, "capture failed")
                        api.release.assert_not_called()
                    self.assertTrue(stopped.is_set())
                    self.assertTrue(any("remove it manually" in item.args[0] for item in log.call_args_list))

    def test_locked_partial_demo_does_not_mask_interrupt_and_job_release(self):
        job = {"id": 14, "player_name": "player", "segments": [[0, 64]],
               "demo_sha256": "a" * 64, "demo_size": 4}
        api = Mock()
        api.download_demo.side_effect = lambda item: agent.Api.download_demo(api, item)
        response = io.BytesIO(b"")
        response.read = Mock(side_effect=[b"d", KeyboardInterrupt()])
        api._open.return_value = response
        stopped = threading.Event()

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with (patch.object(agent, "DEMO_CACHE", root / "cache"),
                  patch.object(agent, "OUT_DIR", root / "out"),
                  patch.object(agent, "keep_alive", return_value=stopped),
                  patch.object(agent, "log") as log,
                  patch.object(Path, "unlink", side_effect=PermissionError("file locked")) as unlink):
                with self.assertRaises(KeyboardInterrupt):
                    agent.run_job(api, job)
                unlink.assert_called_once_with(missing_ok=True)
                parts = list((root / "cache").glob("*.part"))
                self.assertEqual(len(parts), 1)
                self.assertEqual(parts[0].read_bytes(), b"d")
                self.assertFalse((root / "cache" / f"{'a' * 64}.dem").exists())
                self.assertTrue(any(str(parts[0]) in item.args[0] and "remove it manually" in item.args[0]
                                    for item in log.call_args_list))
            api.release.assert_called_once_with(14)
            api.fail.assert_not_called()
            self.assertTrue(stopped.is_set())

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
