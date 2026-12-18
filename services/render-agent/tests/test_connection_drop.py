import http.client
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402


class ConnectionDropTests(unittest.TestCase):
    def test_agent_survives_the_server_dropping_the_connection(self):
        for error in (ConnectionResetError(10054, "reset"), http.client.RemoteDisconnected("closed")):
            api = mock.Mock(agent="pc", base="http://api", token="")
            api.claim.side_effect = error
            with self.subTest(type(error).__name__), mock.patch.object(sys, "argv", ["agent.py", "--once"]), \
                    mock.patch.object(agent, "Api", return_value=api), mock.patch.object(agent, "single_instance", return_value=object()), \
                    mock.patch.object(agent, "capture_blocker", return_value=None), \
                    mock.patch.object(agent, "import_downloads"), mock.patch.object(agent, "log"):
                agent.main()  # must return instead of raising
                api.claim.assert_called_once()


if __name__ == "__main__":
    unittest.main()
