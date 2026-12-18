"""A job that does not finish goes back to the queue: no network and no game."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent  # noqa: E402

JOB = {"id": 7, "player_name": "p", "start_tick": 0, "end_tick": 640, "demo_sha256": "x", "demo_size": 1}


class FakeApi:
    def __init__(self, boom):
        self.boom, self.calls = boom, []

    def download_demo(self, job):
        raise self.boom

    def release(self, job_id):
        self.calls.append(("release", job_id))

    def fail(self, job_id, error):
        self.calls.append(("fail", job_id))
        return "queued"

    def alive(self, job_id):
        self.calls.append(("alive", job_id))


@mock.patch.object(agent, "log", lambda *_: None)
@mock.patch.object(agent.worker, "record", lambda *a, **k: None)
class ReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.object(agent, "OUT_DIR", Path(folder)))

    def test_ctrl_c_releases_the_job_and_stops(self):
        api = FakeApi(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            agent.run_job(api, JOB)
        self.assertEqual(api.calls, [("release", 7)])

    def test_unexpected_bug_releases_the_job(self):
        api = FakeApi(KeyError("surprise"))
        with self.assertRaises(KeyError):
            agent.run_job(api, JOB)
        self.assertEqual(api.calls, [("release", 7)])

    def test_render_failure_is_reported_not_released(self):
        api = FakeApi(agent.RenderError("cs2 crashed"))
        agent.run_job(api, JOB)
        self.assertEqual(api.calls, [("fail", 7)])

    def test_keep_alive_pings_until_stopped(self):
        pinged = threading.Event()

        class Api:
            def alive(self, job_id):
                pinged.set()
                raise OSError("api restarting")  # must not end the pinging thread or the render

        with mock.patch.object(agent, "ALIVE_SECONDS", 0.01):
            done = agent.keep_alive(Api(), 7)
            self.assertTrue(pinged.wait(2))
            pinged.clear()
            self.assertTrue(pinged.wait(2))
            done.set()


if __name__ == "__main__":
    unittest.main()
