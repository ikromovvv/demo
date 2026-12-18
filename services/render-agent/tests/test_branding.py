import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from base64 import b64encode
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent
from record_clip import RenderError, join_takes, render_clip
from studio import BRANDING_TEXT_FIELDS, BroadcastHud, branding_tile, logo_mark_tile, normalize_branding


def valid_mark(bits=b"\xff" * 288):
    return "20F080:" + b64encode(bits).decode("ascii")


class BrandingTests(unittest.TestCase):
    def test_normalization_and_early_validation(self):
        self.assertEqual(normalize_branding({
            "intro_text": "  Cafe\u0301  ", "outro_text": "  ", "logo_text": " dl2 "
        }), {"intro_text": "Café", "logo_text": "DL2"})
        with patch("record_clip.cs2_running") as running:
            for field, value in (
                ("intro_text", "\nHello"),
                ("intro_text", "\u202eHello"),
                ("outro_text", "Hello\u2029World"),
                ("outro_text", "a" * 33),
                ("intro_text", " " * 129),
                ("outro_text", None),
                ("logo_text", "ß"),
                ("logo_text", "a-b"),
            ):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(RenderError, field):
                    render_clip(Path("demo.dem"), "Player", [[64, 128]], Path("video.mp4"), options={field: value})
            running.assert_not_called()

    def test_logo_validation_precedes_download_and_capture(self):
        mark = valid_mark()
        self.assertEqual(normalize_branding({"logo_mark": ""}), {})
        self.assertEqual(normalize_branding({"logo_mark": mark}), {"logo_mark": mark})
        invalid = [
            {"logo_mark": value}
            for value in (False, None, mark.lower(), mark[:-1], mark + "=", mark[:-1] + "_",
                          mark.replace(":", ";"), valid_mark(bytes(288)), "https://example.test/logo.png")
        ]
        invalid.append({"logo_mark": mark, "logo_text": "DL"})
        source = {"player_name": "Player", "segments": [[64, 128]]}
        for options in invalid:
            with self.subTest(options=options), patch("record_clip.cs2_running") as running:
                with self.assertRaisesRegex(RenderError, "logo_mark"):
                    render_clip(Path("demo.dem"), "Player", [[64, 128]], Path("video.mp4"), options=options)
                running.assert_not_called()
            api = Mock()
            job = {"id": 42, "sources": [source, source], "options": options}
            with patch.object(agent, "keep_alive", return_value=threading.Event()), \
                    patch.object(agent.worker, "record") as stats:
                agent.run_job(api, job)
            api.download_demo.assert_not_called()
            api.fail.assert_called_once()
            self.assertNotIn(mark, stats.call_args.kwargs["error"])

    def test_logo_tile_fits_and_decodes_most_significant_bit_first(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "mark.png"
            bits = bytes([0x81]) + bytes(287)
            mark = valid_mark(bits)
            for width, height in ((960, 720), (720, 1280), (720, 720), (3840, 2160)):
                with self.subTest(width=width, height=height):
                    left, top = logo_mark_tile(path, mark, (width, height))
                    with Image.open(path) as tile:
                        scale = min(width, height) // 720
                        self.assertEqual(tile.getpixel((7 * scale, 7 * scale)), (32, 240, 128, 255))
                        self.assertEqual(tile.getpixel((14 * scale, 7 * scale)), (32, 240, 128, 255))
                        self.assertNotEqual(tile.getpixel((8 * scale, 7 * scale)), (32, 240, 128, 255))
                        self.assertGreater(left, width // 2)
                        self.assertGreater(top, height // 2)
                        self.assertLess(left + tile.width, width)
                        self.assertLess(top + tile.height, height)

    def test_font_preflight_checks_all_sources_and_direct_capture(self):
        unsupported = "Outro \U0010ffff"
        with patch("record_clip.cs2_running") as running:
            with self.assertRaisesRegex(RenderError, "no font covering"):
                render_clip(Path("demo.dem"), "Player", [[64, 128]], Path("video.mp4"),
                            options={"intro_text": "Café", "outro_text": unsupported})
            running.assert_not_called()

        api = Mock()
        source = {"player_name": "Player", "segments": [[64, 128]]}
        job = {"id": 42, "sources": [source, source], "options": {"outro_text": unsupported}}
        with patch.object(agent, "keep_alive", return_value=threading.Event()), \
                patch.object(agent, "render_clip") as capture, patch.object(agent.worker, "record") as stats:
            agent.run_job(api, job)
        api.download_demo.assert_not_called()
        capture.assert_not_called()
        detail = "The render agent has no font covering all branding characters."
        api.fail.assert_called_once_with(42, detail)
        self.assertEqual(stats.call_args.kwargs["error"], detail)

        self.assertEqual(normalize_branding({"intro_text": "Café", "outro_text": "Раунд"}), {
            "intro_text": "Café", "outro_text": "Раунд",
        })

    def test_multi_match_scopes_titles_and_omits_text_from_worker_stats(self):
        title = {"intro_text": "Start", "outro_text": "End", "logo_text": "DL"}
        options = {**title, "quality": "720p"}
        source = {"player_name": "Player", "segments": [[64, 128]]}
        job = {"id": 42, "sources": [source, source, source], "options": options}
        api = Mock()
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(agent, "OUT_DIR", Path(folder)), \
                    patch.object(agent, "keep_alive", return_value=threading.Event()), \
                    patch.object(agent, "render_clip", return_value=1) as capture, \
                    patch.object(agent, "join_clips", return_value=3), \
                    patch.object(agent, "validate_rendered_video", return_value=3), \
                    patch.object(agent.worker, "record") as stats:
                agent.run_job(api, job)
        api.complete.assert_called_once()
        self.assertEqual([call.kwargs["options"] for call in capture.call_args_list], [
            {"quality": "720p", "logo_text": "DL", "intro_text": "Start"},
            {"quality": "720p", "logo_text": "DL"},
            {"quality": "720p", "logo_text": "DL", "outro_text": "End"},
        ])
        self.assertEqual(stats.call_args.kwargs["options"], {"quality": "720p"})
        self.assertEqual(job["options"], {**title, "quality": "720p"})

    def test_multi_match_keeps_graphic_logo_and_omits_it_from_worker_stats(self):
        title = {"intro_text": "Start", "outro_text": "End", "logo_mark": valid_mark()}
        options = {**title, "quality": "720p"}
        source = {"player_name": "Player", "segments": [[64, 128]]}
        job = {"id": 42, "sources": [source, source, source], "options": options}
        api = Mock()
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(agent, "OUT_DIR", Path(folder)), \
                    patch.object(agent, "keep_alive", return_value=threading.Event()), \
                    patch.object(agent, "render_clip", return_value=1) as capture, \
                    patch.object(agent, "join_clips", return_value=3), \
                    patch.object(agent, "validate_rendered_video", return_value=3), \
                    patch.object(agent.worker, "record") as stats:
                agent.run_job(api, job)
        api.complete.assert_called_once()
        self.assertEqual([call.kwargs["options"] for call in capture.call_args_list], [
            {"quality": "720p", "logo_mark": valid_mark(), "intro_text": "Start"},
            {"quality": "720p", "logo_mark": valid_mark()},
            {"quality": "720p", "logo_mark": valid_mark(), "outro_text": "End"},
        ])
        self.assertEqual(stats.call_args.kwargs["options"], {"quality": "720p"})
        self.assertEqual(job["options"], {**title, "quality": "720p"})

    def test_tiles_fit_all_social_canvases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "branding.png"
            for width, height in ((960, 720), (720, 1280), (720, 720), (3840, 2160)):
                for logo, text in ((False, "Ш" * 32), (True, "CODE")):
                    with self.subTest(width=width, height=height, logo=logo):
                        left, top = branding_tile(path, text, (width, height), logo=logo)
                        with Image.open(path) as image:
                            self.assertGreater(left, 0)
                            self.assertGreater(top, 0)
                            self.assertLess(left + image.width, width)
                            self.assertLess(top + image.height, height)
                            self.assertTrue(any(color == (244, 246, 248, 255) for _, color in image.getcolors(image.width * image.height)))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_graphic_logo_persists_without_covering_hud_or_crosshair(self):
        def ffmpeg(*args):
            return subprocess.check_output(["ffmpeg", "-v", "error", *map(str, args)])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "source.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=red:s=320x240:r=12:d=1", "-c:v", "libx264", raw)
            for width, height in ((960, 720), (720, 1280), (720, 720)):
                with self.subTest(width=width, height=height):
                    vertical = width < height
                    out = root / f"{width}-{height}.mp4"
                    mark = valid_mark()
                    tile_position = logo_mark_tile(root / "tile.png", mark, (width, height))
                    hud = BroadcastHud((width, height), vertical=vertical)
                    state = {"score": [9, 7], "round": 16, "k": 20, "d": 11, "a": 4}
                    playlist = hud.timeline(root / f"hud-{width}-{height}", [(0, state, 2)], "Player", 1, 12, [.25])
                    duration = join_takes(
                        [(raw, None)], out, size=(height, width) if vertical else (width, height),
                        vertical=vertical, fps=12, encoder="libx264", overlays=[playlist],
                        branding={"logo_mark": mark, "intro_text": "Intro", "outro_text": "Outro"},
                    )
                    self.assertAlmostEqual(duration, 1, delta=1 / 12)
                    for at in (.15, .75):
                        pixels = ffmpeg("-ss", at, "-i", out, "-frames:v", 1,
                                        "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
                        image = Image.frombytes("RGB", (width, height), pixels)
                        logo_x, logo_y = tile_position
                        self.assertGreater(image.getpixel((logo_x + 30, logo_y + 30))[1], 190)
                        self.assertGreater(image.getpixel((width // 2, height // 2))[0], 230)
                        self.assertLess(image.getpixel((width // 2, hud.top + 10))[0], 80)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_ffmpeg_branding_preserves_duration_and_beats(self):
        def ffmpeg(*args):
            return subprocess.check_output(["ffmpeg", "-v", "error", *map(str, args)])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw, plain, branded = [root / name for name in ("source.mp4", "plain.mp4", "branded.mp4")]
            ffmpeg("-f", "lavfi", "-i", "color=red:s=320x240:r=24:d=4", "-c:v", "libx264", raw)
            hud = BroadcastHud((960, 720), vertical=False)
            hud_dir = "HUD #1's frames" if sys.platform == "win32" else "hud"
            playlist = hud.timeline(root / hud_dir, [(0, None, None)], "Player", 4, 24, [])
            settings = dict(size=(960, 720), fps=24, beat=True, encoder="libx264", overlays=[playlist])
            plain_duration = join_takes([(raw, None)], plain, **settings)
            branding = dict(zip(BRANDING_TEXT_FIELDS, ("INTRO", "OUTRO", "DL")))
            branded_duration = join_takes([(raw, None)], branded, branding=branding, **settings)
            self.assertAlmostEqual(branded_duration, plain_duration, delta=1 / 24)
            self.assertEqual(ffmpeg("-i", branded, "-vn", "-f", "s16le", "-"),
                             ffmpeg("-i", plain, "-vn", "-f", "s16le", "-"))

            def red_at(at, x, y):
                return ffmpeg("-ss", at, "-i", branded, "-frames:v", 1,
                              "-vf", f"crop=2:2:{x}:{y}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")[0]

            self.assertLess(red_at(.5, 450, 443), 80)
            self.assertGreater(red_at(2, 450, 443), 230)
            self.assertLess(red_at(3.5, 450, 443), 80)
            for at in (.5, 2, 3.5):
                self.assertGreater(red_at(at, 480, 360), 230)
                self.assertLess(red_at(at, 70, 546), 80)


    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_short_square_titles_clear_hud_crosshair_and_each_other(self):
        def ffmpeg(*args):
            return subprocess.check_output(["ffmpeg", "-v", "error", *map(str, args)])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw, branded = root / "square-source.mp4", root / "square-branded.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=red:s=320x240:r=24:d=1", "-c:v", "libx264", raw)
            hud = BroadcastHud((720, 720), vertical=False)
            state = {"score": [9, 7], "round": 16, "k": 20, "d": 11, "a": 4}
            playlist = hud.timeline(root / "hud", [(0, state, 2)], "Player", 1, 24, [])
            intro, outro = "Ш" * 32, "End"
            branding = {"intro_text": intro, "outro_text": outro, "logo_text": "DL"}
            duration = join_takes([(raw, None)], branded, size=(720, 720), fps=24, encoder="libx264",
                                  overlays=[playlist], branding=branding)
            self.assertAlmostEqual(duration, 1, delta=1 / 24)
            for at in (.25, .75):
                data = ffmpeg("-ss", at, "-i", branded, "-frames:v", 1, "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
                image = Image.frombytes("RGB", (720, 720), data)
                self.assertGreater(image.getpixel((360, 360))[0], 230)
                self.assertLess(image.getpixel((360, 44))[0], 80)  # Score panel remains visible.
                self.assertLess(image.getpixel((350, 441))[0], 80)  # Both titles occupy the lower third.
                red = image.getpixel((90, 441))[0]  # Only the long intro extends to this position.
                if at < .5:
                    self.assertLess(red, 80)
                else:
                    self.assertGreater(red, 230)


if __name__ == "__main__":
    unittest.main()
