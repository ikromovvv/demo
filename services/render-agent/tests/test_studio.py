import importlib.util
from array import array
from io import BytesIO
import json
import math
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

from agent import Api, VERSION
from record_clip import (
    RenderError, WINDOWS_COMMAND_LIMIT, compose_takes, composition_size, frame_size, join_clips, join_takes, render_clip,
    run_ffmpeg, check_take_length,
)
from studio import BroadcastHud, hud_frames, merge_windows, slow_time, trim_fast_segments
from studio_audio import SAMPLE_RATE, write_beat


def snapshot(tick, *, start=64, round_number=1, score=(1, 0), kills=0):
    return {"tick": tick, "start_tick": start, "round": round_number, "score": score, "k": kills, "d": 0, "a": 0}


class StudioTests(unittest.TestCase):
    def test_pulse_rejects_a_short_take_before_mixing_the_beat(self):
        segment = {"start": 84132, "end": 84308}
        check_take_length(5, 2.7667, segment, 64)
        with patch("record_clip.ffprobe_duration", return_value=0.25), \
             self.assertRaisesRegex(RenderError, "Recording 5 truncated"):
            compose_takes([(Path("video.mp4"), None)] * 5, Path("out.mp4"), [84132] * 5,
                          64, [84238], "player", [], size=(1920, 1080), vertical=False, fps=60,
                          slowmo=False, template="pulse", broadcast_hud=False, beat=True,
                          capture_plan=[{"start": 84132, "end": 84148}] * 4 + [segment])

    def test_windows_hud_playlist_quotes_absolute_file_entries(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            hud_dir = root / "HUD #1's кадры"
            hud = object.__new__(BroadcastHud)
            with patch("studio.sys.platform", "win32"), patch.object(BroadcastHud, "save") as save:
                playlist = hud.timeline(hud_dir, [(0, None, None)], "Player", 1, 24, [])

            root_token = root.as_posix().replace("'", "'\\''")
            entry = f"file 'file:{root_token}/HUD #1'\\''s кадры/hud-0000.png'"
            self.assertEqual(playlist.read_text(encoding="utf-8").splitlines(), [
                "ffconcat version 1.0", entry, "option framerate 24", "duration 1.000000000",
                entry, "option framerate 24",
            ])
            save.assert_called_once_with(hud_dir / "hud-0000.png", "Player", None, None, False)

    def test_pulse_cuts_around_kills_and_preserves_empty_segments(self):
        self.assertEqual(trim_fast_segments([[0, 640], [700, 950]], [128, 192, 500], 64, "pulse"),
                         [[22, 262], [394, 570], [700, 950]])
        self.assertEqual(trim_fast_segments([[0, 640], [700, 950]], [128, 192, 500], 64, "hype"),
                         [[60, 242], [432, 550], [700, 950]])

    def test_original_percussion_adds_a_kill_accent_at_the_requested_time(self):
        with tempfile.TemporaryDirectory() as temp:
            clean = Path(temp) / "clean.wav"
            accented = Path(temp) / "accented.wav"
            write_beat(clean, 1, [])
            write_beat(accented, 1, [.51])
            with wave.open(str(clean), "rb") as source, wave.open(str(accented), "rb") as impact:
                one = source.readframes(SAMPLE_RATE)
                two = impact.readframes(SAMPLE_RATE)
        first_accent = round(.51 * SAMPLE_RATE) * 2
        self.assertEqual(one[:first_accent], two[:first_accent])
        self.assertNotEqual(one[first_accent:first_accent + SAMPLE_RATE // 5], two[first_accent:first_accent + SAMPLE_RATE // 5])

    def test_overlapping_slow_windows_and_mapped_events(self):
        windows = merge_windows([(0.1, 0.6), (0.3, 1), (1.4, 1.7)])
        self.assertEqual(windows, [(0.1, 1), (1.4, 1.7)])
        self.assertAlmostEqual(slow_time(0.5, windows), 0.9)
        self.assertAlmostEqual(slow_time(1.8, windows), 3.0)

    def test_hud_starts_from_prior_snapshot_and_updates_clock_stats_and_score(self):
        snapshots = [snapshot(64), snapshot(128, kills=1), snapshot(160, kills=2),
                     snapshot(176, score=(2, 0), kills=2), snapshot(200, start=200, round_number=2, score=(2, 0), kills=2)]
        frames = list(hud_frames(snapshots, 144, 1, 64))
        self.assertEqual([(at, state["round"], state["score"], state["k"], elapsed) for at, state, elapsed in frames],
                         [(0, 1, (1, 0), 1, 1), (.25, 1, (1, 0), 2, 1),
                          (.5, 1, (2, 0), 2, 1), (.75, 1, (2, 0), 2, 2), (.875, 2, (2, 0), 2, 0)])
        self.assertEqual(list(hud_frames([], 144, 1, 64)), [(0, None, None)])

    def test_claim_advertises_studio_only_with_pillow(self):
        self.assertEqual(VERSION, "0.8.13")
        api = Api("https://example.invalid", "test", "local")
        api.post_json = Mock(return_value={"job": None})
        for pillow in (None, object()):
            with patch("agent.find_spec", return_value=pillow), patch("studio.supports_localized_hud", return_value=True):
                self.assertIsNone(api.claim())
            api.post_json.assert_called_with("/render/claim", {"agent": "local", "studio_v1": pillow is not None,
                                                              "multi_match_v1": True, "format_4_3": True,
                                                              "stretched_v1": True, "victim_pov_v1": True, "square_v1": True,
                                                              "uhd_v1": False, "hud_i18n_v1": pillow is not None,
                                                              "hud_palette_v1": pillow is not None,
                                                              "branding_v1": pillow is not None,
                                                              "logo_mark_v1": pillow is not None})

    def test_square_uses_wide_capture_and_quality_height_for_output(self):
        for quality, native, side in (("720p", 1280, 720), ("1080p", 1920, 1080), ("1440p", 2560, 1440)):
            self.assertEqual(frame_size(quality, "1:1"), (native, side))
            self.assertEqual(composition_size(quality, "1:1"), (side, side))
        for template, format in (("square", "16:9"), ("hype", "1:1")):
            with self.subTest(template=template), patch("record_clip.cs2_running") as running:
                with self.assertRaisesRegex(RenderError, "requires"):
                    render_clip(Path("demo.dem"), "player", [[64, 160]], Path("clip.mp4"),
                                options={"template": template, "format": format})
                running.assert_not_called()

    def test_capture_plans_victim_pov_with_studio_and_stretched_options(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def launch(cmd):
                self.assertIn("-width 960 -height 720 ", cmd[-1])
                job = next(root.glob("job-*"))
                script = (job / "clip.js").read_text(encoding="utf-8")
                config = json.loads(script.split("const CFG = ", 1)[1].split(";\n", 1)[0])
                self.assertEqual(config["segments"], [
                    {"player": "attacker", "setup": 64, "start": 94, "end": 234},
                    {"player": "victim", "setup": 64, "start": 64, "end": 210, "victim_tick": 200},
                    {"player": "attacker", "setup": 272, "start": 400, "end": 520},
                ])
                for index in range(len(config["segments"])):
                    take = job / "rec" / str(index)
                    take.mkdir()
                    (take / "game.mp4").touch()

            def compose(takes, out, starts, rate, kills, player, snapshots, **kwargs):
                self.assertEqual(starts, [94, 64, 400])
                self.assertEqual(kwargs["size"], (1280, 720))
                self.assertEqual(kwargs["victim_takes"], {1: ("victim", 200)})
                self.assertEqual(kwargs["template"], "pulse")
                self.assertTrue(kwargs["broadcast_hud"])
                self.assertTrue(kwargs["beat"])
                out.touch()
                return 4.0

            views = [{"player": "victim", "tick": 200, "start": 30, "end": 210},
                     {"player": "outside", "tick": 399, "start": 320, "end": 410}]
            options = {"quality": "720p", "format": "4:3-stretched", "template": "pulse",
                       "broadcast_hud": True, "beat": True}
            with patch("record_clip.cs2_running", side_effect=[False, True, False]), \
                 patch("record_clip.subprocess.Popen", side_effect=launch), \
                 patch("record_clip.compose_takes", side_effect=compose):
                self.assertEqual(render_clip(root / "game.dem", "attacker", [[80, 234], [400, 520]], root / "game.mp4",
                                             options=options, kill_ticks=[200], victim_views=views, capture_root=root,
                                             log=Mock()), 4.0)

    def test_broadcast_hud_uses_victim_name_and_match_score_without_attacker_kda(self):
        shots = [(Path("attacker.mp4"), None), (Path("victim.mp4"), None)]
        timeline = [snapshot(64, score=(4, 1), kills=5)]
        hud = Mock()
        with tempfile.TemporaryDirectory() as folder, patch("record_clip.BroadcastHud", return_value=hud), \
             patch("record_clip.ffprobe_duration", return_value=2.0), patch("record_clip.join_takes"):
            compose_takes(shots, Path(folder) / "clip.mp4", [64, 64], 64, [96, 120], "attacker", timeline,
                          size=(1280, 720), vertical=True, fps=30, slowmo=False, template="hype", broadcast_hud=True,
                          victim_takes={1: ("victim", 96)})
        attacker, victim = hud.timeline.call_args_list
        self.assertEqual(attacker.args[1][0], (0, timeline[0], 0))
        self.assertEqual(victim.args[1][0], (0, {"score": (4, 1), "round": 1}, 0))
        self.assertEqual(victim.args[2], "victim")
        self.assertEqual(victim.args[5], [0.5])

    def test_long_montage_passes_a_filter_script_in_a_windows_sized_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            capture = Path("C:/DemoLens Work/recordings/synthetic capture")
            paths = [capture / f"segment-{i:03d}" for i in range(60)]
            takes = [(path / "capture.mp4", path / "audio.wav") for path in paths]
            overlays = [path / "hud.ffconcat" for path in paths]

            def check_command(cmd, **kwargs):
                units = len(subprocess.list2cmdline(cmd).encode("utf-16-le")) // 2 + 1
                self.assertLessEqual(units, WINDOWS_COMMAND_LIMIT)
                self.assertNotIn("-filter_complex", cmd)
                script = Path(cmd[cmd.index("-/filter_complex") + 1])
                graph = script.read_text(encoding="utf-8")
                self.assertGreater(len(graph), WINDOWS_COMMAND_LIMIT)
                self.assertEqual(graph.count("overlay=shortest=1"), 60)
                self.assertEqual(graph.count("zoompan="), 60)
                self.assertIn("concat=n=60:v=1:a=1", graph)
                return subprocess.CompletedProcess(cmd, 0)

            with patch("record_clip.sys.platform", "win32"), patch("record_clip.find_ffmpeg", return_value="ffmpeg.exe"), \
                 patch("record_clip.ffprobe_duration", return_value=12.0), patch("record_clip.filter_script_option", return_value="-/filter_complex"), \
                 patch("record_clip.subprocess.run", side_effect=check_command) as run:
                join_takes(takes, root / "long montage.mp4", vertical=True, template="hype", shake=True, freeze=True,
                           overlays=overlays, accents=[[1., 2., 3., 4., 5., 6.]] * len(takes))
            run.assert_called_once()
            self.assertEqual(list(root.iterdir()), [])

    def test_windows_guard_counts_utf16_units_before_launch(self):
        with patch("record_clip.sys.platform", "win32"), patch("record_clip.subprocess.run") as run:
            with self.assertRaisesRegex(RenderError, "exceeds the Windows FFmpeg command limit"):
                run_ffmpeg(["ffmpeg.exe", "🎬" * 16_384], "clip composition")
        run.assert_not_called()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and importlib.util.find_spec("PIL"),
                     "FFmpeg, FFprobe and Pillow are required for the synthetic studio render")
class StudioFFmpegTests(unittest.TestCase):
    def ffmpeg(self, *args):
        result = subprocess.run(["ffmpeg", "-v", "error", *map(str, args)], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout

    def frame(self, video, at):
        from PIL import Image

        data = self.ffmpeg("-ss", at, "-i", video, "-frames:v", 1, "-f", "image2pipe", "-vcodec", "png", "-")
        return Image.open(BytesIO(data)).convert("RGB")

    def test_native_and_stretched_export_from_the_same_4_3_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            capture = root / "capture.mp4"
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x240:r=20:d=0.5", "-c:v", "libx264", capture)
            for fmt, width, dar in (("4:3", 960, "4:3"), ("4:3-stretched", 1280, "16:9")):
                with self.subTest(format=fmt):
                    self.assertEqual(frame_size("720p", fmt), (960, 720))
                    out = root / f"{width}.mp4"
                    join_takes([(capture, None)], out, size=composition_size("720p", fmt), fps=20, encoder="libx264")
                    metadata = json.loads(subprocess.check_output(
                        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", out]))
                    video = metadata["streams"][0]
                    self.assertEqual((video["width"], video["height"]), (width, 720))
                    self.assertEqual((video["sample_aspect_ratio"], video["display_aspect_ratio"]), ("1:1", dar))

    def test_square_retains_wide_frame_hud_and_audio_across_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            audio, capture = root / "take.wav", root / "take.mp4"
            self.ffmpeg("-f", "lavfi", "-i", "color=c=0x49617f:s=320x180:r=20:d=1",
                        "-vf", "drawbox=x=0:y=0:w=18:h=ih:color=red:t=fill,"
                        "drawbox=x=302:y=0:w=18:h=ih:color=lime:t=fill", "-c:v", "libx264", capture)
            self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1", audio)
            first, second, merged = [root / f"{name}.mp4" for name in ("first", "second", "merged")]
            compose_takes([(capture, audio)], first, [64], 64, [], "Example player", [snapshot(64)],
                          size=(720, 720), vertical=False, fps=20, slowmo=False, template="square",
                          broadcast_hud=True, encoder="libx264")
            compose_takes([(capture, audio)], second, [64], 64, [96], "Example player",
                          [snapshot(64), snapshot(96, kills=1)], size=(720, 720), vertical=False, fps=20,
                          slowmo=False, template="classic", broadcast_hud=True, encoder="libx264")
            duration = join_clips([first, second], merged, options={"quality": "720p", "format": "1:1", "fps": 20},
                                  encoder="libx264")
            self.assertAlmostEqual(duration, 2, delta=.06)
            metadata = json.loads(subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", merged]))["streams"]
            video = next(stream for stream in metadata if stream["codec_type"] == "video")
            self.assertEqual((video["width"], video["height"], video["sample_aspect_ratio"], video["display_aspect_ratio"]),
                             (720, 720, "1:1", "1:1"))
            self.assertEqual(video["nb_frames"], "40")
            self.assertIn("aac", {stream["codec_name"] for stream in metadata})
            framed, classic = self.frame(merged, .45), self.frame(merged, 1.45)
            for image, left, right in ((framed, 60, 660), (classic, 12, 708)):
                red, green, _ = image.getpixel((left, 360))
                self.assertGreater(red - green, 160)
                red, green, _ = image.getpixel((right, 360))
                self.assertGreater(green - red, 160)
                self.assertLess(max(image.getpixel((360, 150))), 70)  # Entire gameplay is below the HUD strip.
            self.assertGreater(framed.getpixel((42, 166))[2], 150)  # Painted square corner accent.
            self.assertNotEqual(framed.getpixel((130, 56)), framed.getpixel((80, 56)))  # HUD panel edge.
            early, later = self.frame(merged, .2), self.frame(merged, .7)
            self.assertGreater(early.getpixel((180, 626))[1], later.getpixel((180, 626))[1] + 80)
            self.assertGreater(later.getpixel((430, 626))[1], early.getpixel((430, 626))[1] + 80)
            # A Classic 1:1 impact appears in the lower margin and does not cover the gameplay band.
            impact = self.frame(merged, 1.55)
            self.assertGreater(impact.getpixel((116, 595))[0], classic.getpixel((116, 595))[0] + 100)
            self.assertEqual(impact.getpixel((360, 515)), classic.getpixel((360, 515)))
            for start in (.2, 1.2):
                samples = array("h", self.ffmpeg("-ss", start, "-i", merged, "-t", .5, "-vn", "-ac", 1, "-ar", 24000, "-f", "s16le", "-"))
                sine = sum(amplitude * math.sin(2 * math.pi * 440 * i / 24000) for i, amplitude in enumerate(samples))
                cosine = sum(amplitude * math.cos(2 * math.pi * 440 * i / 24000) for i, amplitude in enumerate(samples))
                self.assertGreater(math.hypot(sine, cosine) / len(samples), 1_000)

    def test_portrait_hud_slow_motion_pulse_landscape_cinema_and_hype(self):
        from PIL import ImageChops

        ffmpeg, frame = self.ffmpeg, self.frame

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, audio = root / "take.mp4", root / "take.wav"
            ffmpeg("-f", "lavfi", "-i", "color=c=0x49617f:s=320x180:r=20:d=2",
                   "-vf", "drawbox=x=173:y=0:w=6:h=ih:color=0x45e252:t=fill", "-c:v", "libx264", video)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2", audio)
            portrait, cinema, classic = (root / name for name in ("pulse.mp4", "cinema.mp4", "classic.mp4"))
            shots = [(video, audio)]
            start, rate = 64, 64
            kill = start + 45
            timeline = [snapshot(start), snapshot(kill, kills=1)]
            options = dict(size=(1280, 720), fps=20, encoder="libx264")
            duration = compose_takes([*shots, (video, None)], portrait, [start, 320], rate, [kill], "Example [POV]' player", timeline,
                                     vertical=True, slowmo=True, template="pulse", broadcast_hud=True, **options)
            for template, path in (("cinema", cinema), ("classic", classic)):
                compose_takes(shots, path, [start], rate, [], "Example player", [], vertical=False,
                              slowmo=False, template=template, broadcast_hud=False, **options)
            self.assertGreater(duration, 5)
            metadata = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", portrait]))
            self.assertEqual({stream["codec_type"] for stream in metadata["streams"]}, {"video", "audio"})
            before = frame(portrait, .75)
            after = frame(portrait, 1.65)
            flash = frame(portrait, 1.35)
            self.assertEqual(after.size, (720, 1280))
            self.assertEqual(frame(portrait, 4).size, after.size)
            self.assertGreater(flash.getpixel((360, 640))[0], before.getpixel((360, 640))[0] + 10)
            kda = (520, 175, 665, 209)
            self.assertIsNotNone(ImageChops.difference(before.crop(kda), after.crop(kda)).getbbox())
            self.assertGreater(frame(classic, .05).getpixel((640, 360))[0], frame(cinema, .05).getpixel((640, 360))[0] + 25)
            self.assertNotEqual(frame(classic, 1).getpixel((640, 360)), frame(cinema, 1).getpixel((640, 360)))

            hype = root / "hype.mp4"
            compose_takes(shots * 2, hype, [start, start], rate, [kill], "Example player", timeline,
                          vertical=True, slowmo=False, template="hype", broadcast_hud=True, beat=True,
                          victim_takes={1: ("Victim player", kill)}, **options)

            def stripe_x(image, y):
                return min(x for x in range(image.width) if (pixel := image.getpixel((x, y)))[1] > pixel[0] + 80)

            normal, punch = frame(hype, .45), frame(hype, .75)
            self.assertAlmostEqual(stripe_x(normal, 650), stripe_x(normal, 1100), delta=2)
            self.assertGreater(stripe_x(punch, 650), stripe_x(normal, 650) + 10)
            self.assertGreater(punch.getpixel((40, 272))[0], normal.getpixel((40, 272))[0] + 80)
            self.assertLess(frame(hype, 2.75).getpixel((40, 272))[0], punch.getpixel((40, 272))[0] - 80)
            audio_mix = array("h", ffmpeg("-i", hype, "-vn", "-ac", 1, "-ar", 24000, "-f", "s16le", "-"))
            self.assertLess(max(map(abs, audio_mix)), 31_000)
            pure_tone = sum(amplitude * math.sin(2 * math.pi * 440 * i / 24000) for i, amplitude in enumerate(audio_mix))
            self.assertGreater(abs(pure_tone) / len(audio_mix), 1_000, "Game audio should remain present in the beat mix")

            shaken = root / "shaken.mp4"
            compose_takes(shots, shaken, [start], rate, [kill], "", [], vertical=False, slowmo=False,
                          template="classic", broadcast_hud=False, shake=True, **options)
            self.assertAlmostEqual(stripe_x(frame(shaken, .45), 360), stripe_x(frame(classic, .45), 360), delta=2)
            self.assertGreater(abs(stripe_x(frame(shaken, .75), 360) - stripe_x(frame(classic, .75), 360)), 8)
            self.assertAlmostEqual(stripe_x(frame(shaken, 1), 360), stripe_x(frame(classic, 1), 360), delta=2)

    def test_freeze_repeats_gameplay_frames_without_shifting_audio(self):
        from PIL import ImageChops, ImageStat

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, audio, classic, frozen = (root / name for name in ("motion.mp4", "tone.wav", "classic.mp4", "freeze.mp4"))
            self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=20:d=2", "-c:v", "libx264", video)
            self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2", audio)
            settings = dict(size=(1280, 720), fps=20, encoder="libx264", vertical=False, slowmo=False,
                            template="classic", broadcast_hud=False)
            durations = [compose_takes([(video, audio)], out, [64], 64, [96], "", [], freeze=freeze, **settings)
                         for out, freeze in ((classic, False), (frozen, True))]
            self.assertAlmostEqual(*durations, delta=.05)

            def variation(before, after):
                return sum(ImageStat.Stat(ImageChops.difference(before, after)).mean)

            self.assertLess(variation(self.frame(frozen, .5), self.frame(frozen, .65)), 1.5)
            self.assertGreater(variation(self.frame(classic, .5), self.frame(classic, .65)), 5)
            self.assertLess(variation(self.frame(frozen, 1), self.frame(classic, 1)), 2)
            audio_pcm = [self.ffmpeg("-i", path, "-vn", "-f", "s16le", "-") for path in (classic, frozen)]
            self.assertEqual(*audio_pcm)
