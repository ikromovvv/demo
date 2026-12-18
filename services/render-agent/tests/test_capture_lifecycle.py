import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import record_clip


OTHER = '"System Idle Process","0","Services","0","8 K"\n'
CS2 = '"CS2.EXE","1234","Console","1","110 K"\n'


def listing(*rows):
    return subprocess.CompletedProcess(["tasklist"], 0, stdout="".join(rows), stderr="")


class CaptureLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.run_command = self.enterContext(patch.object(record_clip.subprocess, "run"))
        self.launch = self.enterContext(patch.object(record_clip.subprocess, "Popen"))
        self.log = Mock()
        self.clock = 0
        self.enterContext(patch.object(record_clip.time, "monotonic", side_effect=lambda: self.clock))
        self.enterContext(patch.object(record_clip.time, "sleep", side_effect=self.sleep))

    def sleep(self, seconds):
        self.clock += seconds

    def render(self, timeout=7):
        return record_clip.render_clip(
            self.root / "test.dem", "Player", [[64, 128]], self.root / "clip.mp4",
            timeout=timeout, log=self.log, capture_root=self.root,
        )

    def assert_only_process_checks(self):
        self.assertTrue(self.run_command.call_args_list)
        for call in self.run_command.call_args_list:
            (command,) = call.args
            self.assertEqual(command[1:], ["/FO", "CSV", "/NH"])
            self.assertEqual(Path(command[0]).name, "tasklist.exe")
            if sys.platform == "win32":
                self.assertTrue(Path(command[0]).is_absolute())
            self.assertTrue(call.kwargs["check"])
            self.assertEqual(call.kwargs["timeout"], 5)
        self.launch.return_value.kill.assert_not_called()
        self.launch.return_value.terminate.assert_not_called()

    def test_exact_case_insensitive_image_match(self):
        similar = '"my-cs2.exe","24","Console","1","104 K"\n'
        self.run_command.side_effect = [listing(OTHER, similar), listing(OTHER, CS2)]
        self.assertFalse(record_clip.cs2_running())
        self.assertTrue(record_clip.cs2_running())
        self.assert_only_process_checks()

    def test_preexisting_game_blocks_launch(self):
        self.run_command.return_value = listing(OTHER, CS2)
        with self.assertRaisesRegex(record_clip.RenderError, "CS2 is already running"):
            self.render()
        self.launch.assert_not_called()
        self.assert_only_process_checks()

    def test_probe_failures_block_launch(self):
        for failure in (
            OSError(),
            subprocess.TimeoutExpired("tasklist", 5),
            subprocess.CalledProcessError(1, "tasklist"),
            listing(),
            listing("unrecognized text\n"),
        ):
            with self.subTest(failure=failure):
                self.run_command.side_effect = [failure]
                with self.assertRaisesRegex(record_clip.RenderError, "Cannot verify whether CS2 is running"):
                    self.render()
                self.launch.assert_not_called()
        self.assert_only_process_checks()

    def test_interrupt_before_launch_completes_preserves_processes(self):
        self.run_command.return_value = listing(OTHER)
        self.launch.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.render()
        self.launch.assert_called_once()
        self.log.assert_called_with(
            "Recording interrupted. If the recording session is still open, close it in CS2 before retrying."
        )
        self.assert_only_process_checks()

    def test_capture_timeout_leaves_game_and_unrelated_replacement_alone(self):
        replacement = '"cs2.exe","4321","Console","1","97 K"\n'
        self.run_command.side_effect = [
            listing(OTHER), listing(OTHER, CS2), listing(OTHER, CS2),
            listing(OTHER, replacement), listing(OTHER, replacement), listing(OTHER, replacement),
        ]
        with self.assertRaisesRegex(record_clip.RenderError, "timed out after 7s.*close it in CS2"):
            self.render()
        self.assertEqual(self.clock, 7)
        self.assert_only_process_checks()

    def test_launch_timeout_and_post_launch_probe_error_give_cleanup_guidance(self):
        self.run_command.return_value = listing(OTHER)
        with self.assertRaisesRegex(record_clip.RenderError, "CS2 did not start.*close it in CS2"):
            self.render()
        self.assertEqual(self.clock, 7)
        self.clock = 0
        # Give the second capture its own work directory.
        self.root = self.root / "next"
        self.run_command.side_effect = [listing(OTHER), subprocess.TimeoutExpired("tasklist", 5)]
        with self.assertRaisesRegex(record_clip.RenderError, "Cannot verify.*close it in CS2"):
            self.render()
        self.assert_only_process_checks()

    def test_normal_exit_composes_recorded_take(self):
        self.run_command.side_effect = [listing(OTHER), listing(OTHER, CS2), listing(OTHER)]

        def produce_recording(_command):
            take = next(self.root.glob("job-*")) / "rec" / "take0000"
            take.mkdir()
            (take / "video.mp4").touch()

        def compose(takes, out, *_args, **_kwargs):
            self.assertEqual(takes[0][0].name, "video.mp4")
            out.write_bytes(b"fixture")
            return 1.0

        self.launch.side_effect = produce_recording
        with patch.object(record_clip, "compose_takes", side_effect=compose) as compositor:
            self.assertEqual(self.render(), 1.0)
            compositor.assert_called_once()
        self.assert_only_process_checks()


if __name__ == "__main__":
    unittest.main()
