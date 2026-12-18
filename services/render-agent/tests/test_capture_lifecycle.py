import ctypes
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import agent
import agent_locale
import record_clip


OTHER = '"System Idle Process","0","Services","0","8 K"\n'
CS2 = '"CS2.EXE","1234","Console","1","110 K"\n'


def listing(*rows):
    return subprocess.CompletedProcess(["tasklist"], 0, stdout="".join(rows), stderr="")


@unittest.skipUnless(shutil.which("node"), "Node is required to execute the HLAE script")
class FrameCallbackTests(unittest.TestCase):
    def test_legacy_and_current_frame_callbacks_record_the_same_ticks(self):
        config = {"rate": 64, "completion": "fresh-marker",
                  "segments": [{"player": "Example", "setup": 100, "start": 228, "end": 548}],
                  "setupCmds": ["spec_mode 1"], "slow": []}
        expression = 'Object.assign({botSlot: mode === "name" ? null : 3}, ' + json.dumps(config) + ')'
        script = record_clip.SCRIPT.replace("__CFG__", expression)
        harness = """
const assert = require("node:assert/strict");
for (const legacy of [true, false]) for (const mode of ["name", "bot", "human", "spectator", "before", "during"]) {
  let tick, handler;
  const calls = [], messages = [];
  const mirv = {
    events: legacy ? undefined : {clientFrameStageNotify: {on: (_, fn) => {handler = fn;}}},
    isPlayingDemo: () => true, getDemoTick: () => tick,
    getEntityFromIndex: i => i === 3 ? {
      isPlayerController: () => true, getSanitizedPlayerName: () => "Example",
      getSteamId: () => mode === "human" || (mode === "before" && tick >= 150) ||
        (mode === "during" && tick >= 300) ? 123n : 0n, getTeam: () => mode === "spectator" ? 1 : 3
    } : null,
    message: msg => messages.push(msg), exec: cmd => calls.push(cmd)
  };
  __SCRIPT__
  if (legacy) handler = mirv.onClientFrameStageNotify;
  for (tick of [undefined, NaN, -1, 0, 63]) handler({isBefore: false});
  tick = 64;
  handler({isBefore: true});
  assert.deepEqual(calls, []);
  for (tick of [64, 100, 227, 228, 228, 547, 548, 611, 612, 613]) handler({isBefore: false});
  assert.equal(messages.some(msg => msg.includes("fresh-marker")), mode === "bot");
  if (mode === "during") {
    assert.deepEqual(calls.slice(-2), ["mirv_streams record end", "quit"]);
    continue;
  }
  if (mode === "human" || mode === "spectator" || mode === "before") {
    assert.deepEqual(calls, ["demo_gototick 100", "spec_mode 1",
      ...(mode === "before" ? ["spec_player 3"] : []), "quit"]);
    continue;
  }
  assert.ok(calls.includes("spec_player 3"));
  assert.deepEqual(calls.filter(cmd => !cmd.startsWith("spec_player ")), [
    "demo_gototick 100", "spec_mode 1", "mirv_streams record start",
    "mirv_streams record end", "cl_demo_predict 1", "quit"
  ]);
}
"""
        subprocess.run(["node", "-"], input=harness.replace("__SCRIPT__", script),
                       text=True, check=True, timeout=15)


class CaptureLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(record_clip.sys, "platform", "linux"))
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
            self.assertTrue(call.kwargs["check"])
            self.assertEqual(call.kwargs["timeout"], 5)
            self.assertEqual(call.kwargs["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))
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

    def test_fallback_probe_uses_no_console_flag(self):
        self.run_command.return_value = listing(OTHER)
        with patch.object(record_clip.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True):
            self.assertFalse(record_clip.cs2_running())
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
        with self.assertRaisesRegex(record_clip.RenderError, "timed out after 7s.*close it in CS2") as error:
            self.render()
        self.assertNotIn(str(self.root), str(error.exception))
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

    def test_game_exit_without_takes_reports_capture_dependencies(self):
        self.run_command.side_effect = [listing(OTHER), listing(OTHER, CS2), listing(OTHER)]
        with patch.object(record_clip, "compose_takes") as compositor:
            with self.assertRaisesRegex(record_clip.RenderError, "got 0.*HLAE compatibility.*CS2.*FFmpeg") as error:
                self.render()
            self.assertNotIn(str(self.root), str(error.exception))
            compositor.assert_not_called()
        self.assert_only_process_checks()

    def test_only_a_fresh_bot_completion_marker_allows_partial_files_to_be_used(self):
        log = self.root / "console.log"
        self.assertFalse(record_clip._bot_completed(log, "new"))
        log.write_bytes(b"[demolens] old\n")
        self.assertFalse(record_clip._bot_completed(log, "new"))
        log.write_bytes(b"[demolens] new\r\n")
        self.assertTrue(record_clip._bot_completed(log, "new"))

    def test_normal_exit_composes_recorded_take(self):
        self.run_command.side_effect = [listing(OTHER), listing(OTHER, CS2), listing(OTHER)]

        def produce_recording(_command):
            flags = _command[_command.index("-cmdLine") + 1].split()
            self.assertIn("-insecure", flags)
            self.assertIn("-afxDisableSteamStorage", flags)
            self.assertNotIn("-afxDisableSteamStorage", _command)
            self.assertEqual(flags[flags.index("+sv_lan") + 1], "1")
            profile = next(self.root.glob("job-*")) / "profile"
            self.assertEqual(_command[_command.index("-addEnv") + 1], f"USRLOCALCSGO={profile.absolute()}")
            self.assertTrue((profile / "cfg").is_dir())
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
            self.assertNotIn("Player", str(self.log.call_args_list))
            self.assertNotIn(str(self.root), str(self.log.call_args_list))
            compositor.assert_called_once()
        self.assert_only_process_checks()


class WindowsGameProbeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(record_clip.sys, "platform", "win32"))
        self.kernel = Mock()
        self.loader = self.enterContext(patch.object(ctypes, "WinDLL", return_value=self.kernel, create=True))
        self.last_error = self.enterContext(patch.object(ctypes, "get_last_error", return_value=18, create=True))
        self.run_command = self.enterContext(patch.object(record_clip.subprocess, "run"))
        self.handle = 0x100000001 if ctypes.sizeof(ctypes.c_void_p) == 8 else 123
        self.kernel.CreateToolhelp32Snapshot.return_value = self.handle
        self.kernel.CloseHandle.return_value = True
        self.addCleanup(self.run_command.assert_not_called)

    def process_names(self, *names):
        entries = iter(names)

        def item(handle, pointer):
            self.assertEqual(handle, self.handle)
            entry = ctypes.cast(pointer, ctypes.POINTER(record_clip._ProcessEntry)).contents
            self.assertEqual(entry.dwSize, ctypes.sizeof(entry))
            name = next(entries, None)
            if name is None:
                return False
            entry.szExeFile = name
            return True

        self.kernel.Process32FirstW.side_effect = item
        self.kernel.Process32NextW.side_effect = item

    def test_snapshot_matches_exact_case_insensitive_name_without_a_subprocess(self):
        self.process_names("System", "my-cs2.exe", "CS2.EXE")
        self.assertTrue(record_clip.cs2_running())
        self.loader.assert_called_once_with("kernel32", use_last_error=True)
        self.kernel.CreateToolhelp32Snapshot.assert_called_once_with(2, 0)
        self.assertEqual(self.kernel.CreateToolhelp32Snapshot.restype, ctypes.c_void_p)
        self.kernel.CloseHandle.assert_called_once_with(self.handle)

    def test_complete_snapshot_without_cs2_is_the_only_negative(self):
        self.process_names("System", "cs2.exe.tmp", "my-cs2.exe")
        self.assertFalse(record_clip.cs2_running())
        self.last_error.assert_called_once_with()
        self.kernel.CloseHandle.assert_called_once_with(self.handle)

    def test_invalid_snapshot_fails_closed_before_reading_or_closing(self):
        self.kernel.CreateToolhelp32Snapshot.return_value = ctypes.c_void_p(-1).value
        with self.assertRaisesRegex(record_clip.RenderError, "Cannot verify whether CS2 is running"):
            record_clip.cs2_running()
        self.kernel.Process32FirstW.assert_not_called()
        self.kernel.CloseHandle.assert_not_called()

    def test_initial_or_midwalk_failure_fails_closed_and_closes_the_handle(self):
        for names in ((), ("System",)):
            with self.subTest(names=names):
                self.kernel.CloseHandle.reset_mock()
                self.process_names(*names)
                self.last_error.return_value = 5
                with self.assertRaisesRegex(record_clip.RenderError, "Cannot verify whether CS2 is running"):
                    record_clip.cs2_running()
                self.kernel.CloseHandle.assert_called_once_with(self.handle)

    def test_close_failure_does_not_release_capture_gate(self):
        self.process_names("System")
        self.kernel.CloseHandle.return_value = False
        with self.assertRaisesRegex(record_clip.RenderError, "Cannot verify whether CS2 is running"):
            record_clip.cs2_running()


class ClaimCaptureSafetyTests(unittest.TestCase):
    def mock_main(self, *args):
        self.enterContext(patch.object(sys, "argv", ["agent.py", "--lang", "en", *args]))
        self.enterContext(patch.object(sys, "platform", "win32"))
        self.api = Mock(agent="pc", base="http://api", token="")
        self.enterContext(patch.object(agent, "Api", return_value=self.api))
        self.enterContext(patch.object(agent, "single_instance", return_value=object()))
        self.import_downloads = self.enterContext(patch.object(agent, "import_downloads"))
        self.run_job = self.enterContext(patch.object(agent, "run_job"))
        self.log = self.enterContext(patch.object(agent, "log"))
        self.disk = self.enterContext(patch.object(agent.worker, "free_disk_bytes", return_value=agent.worker.MIN_FREE_BYTES))
        return self.enterContext(patch.object(agent, "cs2_running"))

    def test_once_leaves_queue_alone_but_imports_downloads_if_game_is_open(self):
        probe = self.mock_main("--once")
        probe.return_value = True
        agent.main()
        self.api.heartbeat.assert_called_once_with("idle")
        self.api.claim.assert_not_called()
        self.disk.assert_not_called()
        self.run_job.assert_not_called()
        self.import_downloads.assert_called_once_with(self.api)
        self.assertIn(agent_locale.message("en", "capture_busy"), [call.args[0] for call in self.log.call_args_list])

    def test_worker_once_skips_claim_if_game_state_is_unknown(self):
        probe = self.mock_main("--worker", "--once")
        probe.side_effect = record_clip.RenderError("probe failure")
        stop = Mock(flag=False)
        with patch.object(agent.worker, "Stop", return_value=stop):
            agent.main()
        stop.install.assert_called_once()
        self.api.heartbeat.assert_called_once_with("idle")
        self.api.claim.assert_not_called()
        self.run_job.assert_not_called()
        self.import_downloads.assert_not_called()
        self.assertIn(agent_locale.message("en", "capture_unknown"), [call.args[0] for call in self.log.call_args_list])

    def test_idle_heartbeat_stops_on_relink_even_while_game_is_open(self):
        probe = self.mock_main("--once")
        probe.return_value = True
        self.api.heartbeat.side_effect = agent.DeviceRelinkRequired("Link the agent again")
        agent.main()
        self.api.heartbeat.assert_called_once_with("idle")
        probe.assert_not_called()
        self.api.claim.assert_not_called()
        self.run_job.assert_not_called()
        self.import_downloads.assert_not_called()
        messages = [call.args[0] for call in self.log.call_args_list]
        self.assertEqual(messages.count("Link the agent again"), 1)

    def test_worker_waits_with_heartbeats_then_claims_once_after_recovery(self):
        probe = self.mock_main("--worker")
        probe.side_effect = [True, True, record_clip.RenderError("probe failure"), False]
        clock = 100
        stop = Mock(flag=False)
        job = {"id": "ready"}

        def sleep(seconds):
            nonlocal clock
            clock += seconds * 31

        def claim():
            self.assertEqual(probe.call_count, 4)
            return job

        def run_job(_api, _job):
            stop.flag = True

        self.api.claim.side_effect = claim
        self.run_job.side_effect = run_job
        with (
            patch.object(agent.worker, "Stop", return_value=stop),
            patch.object(agent.worker, "trim_cache") as trim,
            patch.object(agent, "POLL_SECONDS", 1),
            patch.object(agent.time, "time", side_effect=lambda: clock),
            patch.object(agent.time, "sleep", side_effect=sleep),
        ):
            agent.main()
        stop.install.assert_called_once()
        self.assertEqual([call.args[0] for call in self.api.heartbeat.call_args_list], ["idle"] * 4 + ["rendering"])
        self.api.claim.assert_called_once()
        self.run_job.assert_called_once_with(self.api, job)
        self.import_downloads.assert_not_called()
        trim.assert_called_once()
        messages = [call.args[0] for call in self.log.call_args_list]
        for key in ("capture_busy", "capture_unknown", "capture_ready"):
            self.assertEqual(messages.count(agent_locale.message("en", key)), 1)

    def test_once_skips_claim_below_disk_threshold_and_still_imports(self):
        probe = self.mock_main("--once")
        probe.return_value = False
        self.disk.return_value = agent.worker.MIN_FREE_BYTES - 1
        agent.main()
        self.disk.assert_called_once_with(agent.WORK_ROOT)
        self.api.heartbeat.assert_called_once_with("idle")
        self.api.claim.assert_not_called()
        self.run_job.assert_not_called()
        self.import_downloads.assert_called_once_with(self.api)
        messages = [call.args[0] for call in self.log.call_args_list]
        self.assertIn(agent_locale.message("en", "disk_low", minimum=str(agent.worker.MIN_FREE_GB)), messages)

    def test_worker_resumes_claiming_at_disk_threshold_after_low_and_unreadable_space(self):
        probe = self.mock_main("--worker")
        probe.return_value = False
        minimum = agent.worker.MIN_FREE_BYTES
        self.disk.side_effect = [minimum - 1, minimum - 1, OSError("disk probe failed"), minimum]
        stop = Mock(flag=False)
        clock = 100
        job = {"id": "ready"}

        def sleep(_seconds):
            nonlocal clock
            clock += 31

        def claim():
            self.assertEqual(self.disk.call_count, 4)
            return job

        def run_job(_api, _job):
            stop.flag = True

        self.api.claim.side_effect = claim
        self.run_job.side_effect = run_job
        with (
            patch.object(agent.worker, "Stop", return_value=stop),
            patch.object(agent.worker, "trim_cache") as trim,
            patch.object(agent, "POLL_SECONDS", 1),
            patch.object(agent.time, "time", side_effect=lambda: clock),
            patch.object(agent.time, "sleep", side_effect=sleep),
        ):
            agent.main()
        self.assertEqual([call.args[0] for call in self.api.heartbeat.call_args_list], ["idle"] * 4 + ["rendering"])
        self.api.claim.assert_called_once()
        self.run_job.assert_called_once_with(self.api, job)
        self.import_downloads.assert_not_called()
        trim.assert_called_once()
        messages = [call.args[0] for call in self.log.call_args_list]
        for key in ("disk_low", "disk_unknown", "disk_ready"):
            self.assertEqual(messages.count(agent_locale.message("en", key, minimum=str(agent.worker.MIN_FREE_GB))), 1)

    def test_preflight_reports_windows_capture_state(self):
        probe = self.mock_main("--preflight")
        for result, exit_code, message in (
            (False, 0, "capture_ready"),
            (True, 1, "capture_busy"),
            (record_clip.RenderError("probe failure"), 1, "capture_unknown"),
        ):
            with (
                self.subTest(message=message),
                patch.object(agent.worker, "preflight", return_value=[]),
                patch.object(agent, "resolve_tool", return_value=None),
                patch.dict(agent.os.environ, {"RENDER_UHD_ENABLED": "0"}),
                patch("builtins.print") as print_line,
            ):
                probe.side_effect = [result]
                with self.assertRaises(SystemExit) as exit_result:
                    agent.main()
                self.assertEqual(exit_result.exception.code, exit_code)
                label = agent_locale.message("en", "capture_check")
                detail = agent_locale.message("en", message)
                print_line.assert_called_once_with(f"[{'FAIL' if exit_code else 'ok'}] {label}: {detail}")
        self.api.claim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
