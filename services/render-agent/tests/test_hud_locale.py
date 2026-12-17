import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageColor, ImageDraw, ImageFont

from record_clip import RenderError, compose_takes, render_clip
from studio import BroadcastHud, HUD_LABELS, localized_hud_font, supports_hud_labels, supports_localized_hud


class LocalizedHudTests(unittest.TestCase):
    def test_each_language_paints_readable_labels_inside_each_layout(self):
        self.assertTrue(supports_localized_hud(), "test host needs a font supporting Latin and Cyrillic")
        self.assertTrue(supports_hud_labels(ImageFont.truetype(localized_hud_font(), 19)))
        state = {"score": [13, 11], "round": 24, "k": 32, "d": 15, "a": 10}
        layouts = [
            ((960, 720), False, False),    # native 4:3
            ((720, 720), False, False),    # square
            ((720, 1280), True, True),    # Hype
            ((1280, 720), False, False),  # widescreen and stretched 4:3
        ]
        for size, vertical, social in layouts:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "hud.png"
                for lang, (team, round_label, kills) in HUD_LABELS.items():
                    with self.subTest(size=size, language=lang):
                        hud = BroadcastHud(size, vertical, social, lang=lang)
                        boxes, values = [], []
                        draw_text = ImageDraw.ImageDraw.text

                        def paint(draw, xy, value, **kwargs):
                            values.append(value)
                            boxes.append(draw.textbbox(xy, value, font=kwargs["font"], anchor=kwargs["anchor"]))
                            return draw_text(draw, xy, value, **kwargs)

                        with patch.object(ImageDraw.ImageDraw, "text", autospec=True, side_effect=paint):
                            hud.save(path, "Jett" * 40, state, 75, True)

                        self.assertEqual(values[:6], [f"{team} 1", "13", f"{team} 2", "11", f"{round_label} 24", "1:15"])
                        self.assertTrue(values[6].startswith("Jett"))
                        self.assertTrue(values[6].endswith("…"))
                        self.assertEqual(values[7:], ["K/D/A   32 / 15 / 10", f"{kills}  32"])
                        for left, top, right, bottom in boxes:
                            self.assertLess(left, right)
                            self.assertLess(top, bottom)
                            self.assertGreaterEqual(left, hud.left)
                            self.assertLessEqual(right, hud.left + hud.width)
                            self.assertGreaterEqual(top, hud.top)
                            self.assertLessEqual(bottom, size[1])
                        for label_indices in [(0, 4, 2), (1, 5, 3), (6, 7)]:
                            for a, b in zip(label_indices, label_indices[1:]):
                                self.assertLess(boxes[a][2], boxes[b][0])
                        with Image.open(path) as image:
                            self.assertEqual(image.size, size)
                            self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))
                            self.assertIsNotNone(image.getbbox())

    def test_missing_values_keep_dashes_and_no_kill_badge(self):
        with tempfile.TemporaryDirectory() as directory:
            hud = BroadcastHud((960, 720), False, lang="ru")
            path = Path(directory) / "hud.png"
            paint = ImageDraw.ImageDraw.text
            with patch.object(ImageDraw.ImageDraw, "text", autospec=True, side_effect=paint) as text:
                hud.save(path, "", None, None, True)
            self.assertEqual([call.args[2] for call in text.call_args_list],
                             ["КОМАНДА 1", "–", "КОМАНДА 2", "–", "РАУНД –", "–:––", "–", "K/D/A   – / – / –"])

    def test_render_forwarding_and_english_default(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch("record_clip.BroadcastHud") as hud, \
             patch("record_clip.ffprobe_duration", return_value=1), \
             patch("record_clip.join_takes"):
            options = dict(size=(1280, 720), vertical=True, fps=30, slowmo=False, template="hype", broadcast_hud=True)
            for hud_args, expected_lang, expected_palette in (
                ({}, "en", "default"),
                ({"hud_lang": "fr", "hud_palette": "sunset"}, "fr", "sunset"),
            ):
                compose_takes([(Path("take.mp4"), None)], Path(directory) / "clip.mp4", [64], 64,
                              [], "Player", [], **options, **hud_args)
                hud.assert_called_with((720, 1280), True, True, lang=expected_lang, palette=expected_palette)

    def test_job_option_reaches_composition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def capture(_command):
                shot = next(root.glob("job-*")) / "rec" / "0"
                shot.mkdir()
                (shot / "take.mp4").touch()

            def compose(_takes, out, *_args, **kwargs):
                self.assertEqual(kwargs["hud_lang"], "es")
                self.assertEqual(kwargs["hud_palette"], "mint")
                self.assertTrue(kwargs["broadcast_hud"])
                out.touch()
                return 1.0

            with patch("record_clip.cs2_running", side_effect=[False, True, False]), \
                 patch("record_clip.subprocess.Popen", side_effect=capture), \
                 patch("record_clip.compose_takes", side_effect=compose):
                duration = render_clip(root / "demo.dem", "Player", [[64, 128]], root / "clip.mp4",
                                       options={"broadcast_hud": True, "hud_lang": "es", "hud_palette": "mint"},
                                       capture_root=root)
            self.assertEqual(duration, 1.0)

    def test_missing_fonts_fail_before_capture(self):
        self.assertFalse(supports_hud_labels(ImageFont.load_default(size=19)))
        with patch("record_clip.supports_localized_hud", return_value=False), \
             patch("record_clip.cs2_running") as running:
            with self.assertRaisesRegex(RenderError, "no installed font"):
                render_clip(Path("demo.dem"), "Player", [[64, 128]], Path("clip.mp4"),
                            options={"broadcast_hud": True, "hud_lang": "ru"})
            running.assert_not_called()

    def test_unknown_palette_fails_before_capture(self):
        with patch("record_clip.cs2_running") as running:
            for palette in ("unrecognized", "#ff0000", ["mint"], None):
                with self.subTest(palette=palette), self.assertRaisesRegex(RenderError, "unknown broadcast HUD palette"):
                    render_clip(Path("demo.dem"), "Player", [[64, 128]], Path("clip.mp4"),
                                options={"broadcast_hud": True, "hud_palette": palette})
            running.assert_not_called()

    def test_palette_colors_paint_stripes_team_labels_and_kill_badge(self):
        state = {"score": [9, 7], "round": 16, "k": 20, "d": 11, "a": 4}
        layouts = [((960, 720), False, False), ((720, 720), False, False), ((720, 1280), True, True)]
        palettes = [
            ({}, "#ffc667", "#64ddff"),
            ({"palette": "mint"}, "#4de3b1", "#f9a8d4"),
            ({"palette": "sunset"}, "#7dd3fc", "#ff9966"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hud.png"
            for (size, vertical, social) in layouts:
                for options, first, second in palettes:
                    with self.subTest(size=size, **options):
                        team_1, team_2 = [ImageColor.getcolor(color, "RGBA") for color in (first, second)]
                        hud = BroadcastHud(size, vertical, social, **options)
                        hud.save(path, "Player", state, 75, True)
                        left, top, width = int(hud.left), hud.top, hud.width
                        badge_top = int(size[1] * .81 if size[0] == size[1] else top + 122)
                        with Image.open(path) as image:
                            self.assertEqual(image.size, size)
                            self.assertEqual(image.getpixel((left + int(width * .21), top + 3)), team_1)
                            self.assertEqual(image.getpixel((left + int(width * .79), top + 3)), team_2)
                            self.assertEqual(image.getpixel((left + 10, badge_top + 12)), team_1)
                            for center, color in ((.21, team_1), (.79, team_2)):
                                x = left + int(width * center)
                                label = image.crop((x - 50, top + 10, x + 50, top + 32))
                                self.assertIn(color, [pixel for _, pixel in label.getcolors(maxcolors=2200)])
