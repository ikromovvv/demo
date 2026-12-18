import array
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from record_clip import find_tool, join_clips, validate_rendered_video
import worker


@unittest.skipUnless(sys.platform == "win32" and os.environ.get("DEMOLENS_TEST_NVENC") == "1",
                     "Set DEMOLENS_TEST_NVENC=1 on a Windows NVIDIA host")
class WindowsNvencTests(unittest.TestCase):
    def test_preflight_accepts_the_hardware_encoder(self):
        _, ok, detail = worker._check_nvenc(find_tool("ffmpeg"), worker._run)
        self.assertTrue(ok, detail)

    def test_synthetic_montages_encode_and_decode_in_all_aspects(self):
        ffmpeg = find_tool("ffmpeg")
        ffprobe = find_tool("ffprobe")
        formats = {
            "16:9": (1280, 720),
            "4:3": (960, 720),
            "4:3-stretched": (1280, 720),
            "9:16": (720, 1280),
            "1:1": (720, 720),
        }

        def run(tool, *args):
            return subprocess.check_output([tool, "-v", "error", *map(str, args)], timeout=30)

        with tempfile.TemporaryDirectory(prefix="demolens-nvenc-") as folder:
            root = Path(folder)
            clips = [root / "first clip.mp4", root / "second clip.mp4"]
            # The first tone ends early and the second runs long. The join must pad and trim them.
            for path, color, video_s, audio_s, frequency, rate in (
                (clips[0], "red", 0.5, 0.25, 440, 44100),
                (clips[1], "blue", 0.75, 0.9, 880, 48000),
            ):
                run(ffmpeg, "-f", "lavfi", "-i", f"color={color}:s=320x240:r=60:d={video_s}",
                    "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate={rate}:duration={audio_s}",
                    "-c:v", "libx264", "-c:a", "aac", path)

            for index, (aspect, dimensions) in enumerate(formats.items()):
                with self.subTest(aspect=aspect):
                    out = root / f"montage-{index}.mp4"
                    duration = join_clips(clips, out, options={"quality": "720p", "format": aspect, "fps": 60},
                                          encoder="h264_nvenc")
                    self.assertEqual(validate_rendered_video(out, dimensions, None), duration)
                    self.assertAlmostEqual(duration, 1.25, delta=0.03)

                    streams = json.loads(run(ffprobe, "-show_streams", "-of", "json", out))["streams"]
                    self.assertEqual([stream["codec_type"] for stream in streams], ["video", "audio"])
                    video, audio = streams
                    self.assertEqual(video["codec_name"], "h264")
                    self.assertEqual((video["width"], video["height"]), dimensions)
                    self.assertEqual(video["sample_aspect_ratio"], "1:1")
                    self.assertEqual(video["avg_frame_rate"], "60/1")
                    self.assertEqual((audio["codec_name"], audio["channels"], audio["sample_rate"]), ("aac", 2, "48000"))
                    for stream in streams:
                        self.assertAlmostEqual(float(stream["duration"]), 1.25, delta=0.03)

                    run(ffmpeg, "-xerror", "-i", out, "-map", "0:v:0", "-f", "null", "-")
                    samples = array.array("h", run(ffmpeg, "-xerror", "-i", out, "-map", "0:a:0",
                                                   "-ac", "1", "-f", "s16le", "-"))
                    self.assertGreater(max(samples[4800:9600]), 1000)
                    self.assertLess(max(map(abs, samples[16000:21000])), 100)
                    self.assertGreater(max(samples[25000:30000]), 1000)
