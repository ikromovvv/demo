import array
import hashlib
import http.client
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent
import record_clip
from record_clip import RenderError, join_clips


class MultiMatchTests(unittest.TestCase):
    @staticmethod
    def download_response(body, status=200, **headers):
        response = io.BytesIO(body)
        response.status = status
        response.headers = Message()
        for key, value in headers.items():
            response.headers[key.replace("_", "-")] = value
        return response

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
                    api._open.side_effect = [response, io.BytesIO(b""), io.BytesIO(b"")]
                    with patch.object(agent.time, "sleep"), self.assertRaisesRegex(RenderError, error):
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

    def test_demo_resumes_from_written_bytes_or_restarts_on_legacy_200(self):
        data = b"one complete demo"
        sha = hashlib.sha256(data).hexdigest()
        job = {"id": 14, "demo_sha256": sha, "demo_size": len(data)}
        for ranged in (True, False):
            with (self.subTest(ranged=ranged), tempfile.TemporaryDirectory() as folder,
                  patch.object(agent, "DEMO_CACHE", Path(folder)), patch.object(agent.time, "sleep") as wait,
                  patch.object(agent, "NamedTemporaryFile", wraps=agent.NamedTemporaryFile) as staging):
                first = self.download_response(b"")
                first.read = Mock(side_effect=[b"one", http.client.IncompleteRead(b" ")])
                if ranged:
                    second = self.download_response(
                        data[4:], 206, ETag=f'"{sha}"', Content_Length=str(len(data) - 4),
                        Content_Range=f"bytes 4-{len(data) - 1}/{len(data)}",
                    )
                else:
                    second = self.download_response(data, Content_Length=str(len(data)))
                api = Mock()
                api._open.side_effect = [first, second]
                dest = agent.Api.download_demo(api, job, source_index=2)
                self.assertEqual(dest.read_bytes(), data)
                self.assertEqual(list(Path(folder).iterdir()), [dest])
                self.assertTrue(first.closed and second.closed)
                self.assertEqual(api._open.call_args_list, [
                    call("/render/jobs/14/demo?source=2", timeout=600),
                    call("/render/jobs/14/demo?source=2", timeout=600,
                         headers={"Range": "bytes=4-", "If-Range": f'"{sha}"'}),
                ])
                wait.assert_called_once_with(1)
                staging.assert_called_once()

    def test_demo_resumes_real_loopback_transfer_after_short_response(self):
        data = b"demo fixture" * 32_768
        sha = hashlib.sha256(data).hexdigest()
        offset = 1 << 17
        etag = f'"{sha}"'
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, self.headers.get("Authorization"),
                                 self.headers.get("Range"), self.headers.get("If-Range")))
                if len(requests) == 1:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    body = data[:offset]
                else:
                    self.send_response(206)
                    self.send_header("Content-Length", str(len(data) - offset))
                    self.send_header("Content-Range", f"bytes {offset}-{len(data) - 1}/{len(data)}")
                    body = data[offset:]
                self.send_header("ETag", etag)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        direct = agent.urllib.request.build_opener(agent.urllib.request.ProxyHandler({}))
        with (ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
              tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)),
              patch.object(agent.urllib.request, "urlopen", direct.open), patch.object(agent.time, "sleep")):
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            thread.start()
            try:
                api = agent.Api(f"http://127.0.0.1:{server.server_port}", "fixture", "worker")
                dest = api.download_demo({"id": 14, "demo_sha256": sha, "demo_size": len(data)})
            finally:
                server.shutdown()
                thread.join()
            self.assertEqual(dest.read_bytes(), data)
            self.assertEqual(list(Path(folder).iterdir()), [dest])
        self.assertEqual(requests, [
            ("/render/jobs/14/demo", "Agent fixture", None, None),
            ("/render/jobs/14/demo", "Agent fixture", f"bytes={offset}-", etag),
        ])

    def test_demo_rejects_malformed_partial_response_and_bad_digest(self):
        data = b"demo"
        sha = hashlib.sha256(data).hexdigest()
        job = {"id": 14, "demo_sha256": sha, "demo_size": len(data)}
        cases = [
            ("invalid partial", b"mo", {"ETag": '"other"'}),
            ("invalid partial", b"mo", {"Content_Range": "bytes 1-3/4"}),
            ("invalid partial", b"mo", {"Content_Range": "bytes 2-3/6"}),
            ("Content-Length", b"mo", {"Content_Length": "3"}),
            ("expected size and SHA-256", b"xx", {}),
        ]
        with (tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)),
              patch.object(agent.time, "sleep")):
            for expected, body, changes in cases:
                with self.subTest(changes=changes):
                    headers = {"ETag": f'"{sha}"', "Content_Range": "bytes 2-3/4", "Content_Length": "2"}
                    api = Mock()
                    api._open.side_effect = [self.download_response(b"de"),
                                             self.download_response(body, 206, **(headers | changes))]
                    with self.assertRaisesRegex(RenderError, expected):
                        agent.Api.download_demo(api, job)
                    self.assertEqual(api._open.call_count, 2)
                    self.assertEqual(list(Path(folder).iterdir()), [])

    def test_demo_retries_are_bounded_and_http_errors_are_terminal(self):
        data = b"demo"
        sha = hashlib.sha256(data).hexdigest()
        job = {"id": 14, "demo_sha256": sha, "demo_size": len(data)}
        with (tempfile.TemporaryDirectory() as folder, patch.object(agent, "DEMO_CACHE", Path(folder)),
              patch.object(agent.time, "sleep") as wait):
            api = Mock()
            api._open.side_effect = [self.download_response(b"de"), ConnectionResetError(), TimeoutError()]
            with self.assertRaises(TimeoutError):
                agent.Api.download_demo(api, job)
            self.assertEqual(wait.call_args_list, [call(1), call(2)])
            self.assertEqual(api._open.call_count, 3)
            for code in (401, 403, 410, 416):
                with self.subTest(status=code):
                    api = Mock()
                    api._open.side_effect = [self.download_response(b"de"),
                                             urllib.error.HTTPError("", code, "terminal", None, None)]
                    with self.assertRaises(urllib.error.HTTPError):
                        agent.Api.download_demo(api, job)
                    self.assertEqual(api._open.call_count, 2)
                    self.assertEqual(list(Path(folder).iterdir()), [])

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
                     patch.object(agent, "join_clips", side_effect=join) as compose, \
                     patch.object(agent, "validate_rendered_video", return_value=3) as validate:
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
                    validate.assert_not_called()
                    api.fail.assert_called_once_with(14, "second capture failed")
                else:
                    self.assertEqual(api.complete.call_count, 1)
                    validate.assert_called_once_with(api.complete.call_args.args[1], (1440, 1080), None)
                    api.fail.assert_not_called()
                    self.assertEqual(stats.call_args.kwargs["game_s"], 3)

    def test_final_non_uhd_video_must_pass_probe_and_limit_before_upload(self):
        for failure in (None, "no-audio", "no-video", "dimensions", "duration", "boolean-duration", "malformed", "timeout", "limit"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                out_dir = Path(folder)
                job = {"id": 14, "player_name": "player", "segments": [[0, 64]],
                       "options": {"quality": "720p", "format": "4:3-stretched"},
                       "max_output_bytes": 2 if failure == "limit" else 3}
                api = Mock()

                def capture(_demo, _player, _segments, out, **_kwargs):
                    out.write_bytes(b"mp4")
                    return 2

                def inspect(command, **kwargs):
                    self.assertEqual(kwargs["timeout"], 20)
                    self.assertEqual(Path(command[-1]).read_bytes(), b"mp4")
                    if failure == "timeout":
                        raise subprocess.TimeoutExpired(command, kwargs["timeout"])
                    streams = []
                    if failure != "no-audio":
                        streams.append({"codec_type": "audio"})
                    if failure != "no-video":
                        streams.append({"codec_type": "video", "width": 960 if failure == "dimensions" else 1280,
                                        "height": 720})
                    durations = {"duration": "NaN", "boolean-duration": True}
                    metadata = {"streams": streams, "format": {"duration": durations.get(failure, "1.25")}}
                    return subprocess.CompletedProcess(command, 0, "{broken" if failure == "malformed"
                                                       else json.dumps(metadata), "")

                with (patch.object(agent, "OUT_DIR", out_dir),
                      patch.object(agent.worker, "record"),
                      patch.object(agent, "keep_alive", return_value=threading.Event()),
                      patch.object(agent, "render_clip", side_effect=capture),
                      patch.object(record_clip, "find_tool", return_value="ffprobe"),
                      patch.object(record_clip.subprocess, "run", side_effect=inspect) as probe):
                    agent.run_job(api, job)
                self.assertEqual(list(out_dir.iterdir()), [])
                self.assertEqual(probe.call_count, int(failure != "limit"))
                if failure:
                    api.complete.assert_not_called()
                    api.fail.assert_called_once()
                else:
                    api.complete.assert_called_once()
                    self.assertEqual(api.complete.call_args.args[2], 1.25)
                    api.fail.assert_not_called()

    def test_intermediate_duration_probe_is_bounded_and_rejects_invalid_duration(self):
        for returncode, stdout in ((1, "1.5"), (0, "NaN"), (0, "Inf"), (0, "-1"), (0, "0"), (0, "N/A")):
            with (self.subTest(returncode=returncode, stdout=stdout),
                  patch.object(record_clip, "find_tool", return_value="ffprobe"),
                  patch.object(record_clip.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], returncode, stdout, "")) as probe,
                  self.assertRaisesRegex(RenderError, "positive duration")):
                record_clip.ffprobe_duration(Path("capture.mp4"))
            self.assertEqual(probe.call_args.kwargs["timeout"], 20)
        with (patch.object(record_clip, "find_tool", return_value="ffprobe"),
              patch.object(record_clip.subprocess, "run", side_effect=subprocess.TimeoutExpired("ffprobe", 20)),
              self.assertRaisesRegex(RenderError, "Timed out")):
            record_clip.ffprobe_duration(Path("capture.mp4"), video_only=True)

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
            self.assertEqual(record_clip.validate_rendered_video(out, (960, 720), None), duration)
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
