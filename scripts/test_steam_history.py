import json
import unittest
from unittest.mock import patch

from scripts.steam_history import probe


class HistoryTests(unittest.TestCase):
    args = ("76561198000000000", "a" * 32, "ABCD-EFGH-IJKL", "CSGO" + "-abcde" * 5)

    def setUp(self):
        factory = patch("scripts.steam_history.http.client.HTTPSConnection")
        self.addCleanup(factory.stop)
        self.open = factory.start()
        self.conn = self.open.return_value
        self.response = self.conn.getresponse.return_value

    def test_results_are_redacted(self):
        self.response.status = 200
        for code, expected in (("CSGO" + "-abcdf" * 5, "new_match"), (self.args[-1], "no_change"),
                               ("n/a", "no_change"), (None, "invalid_response")):
            self.response.read.return_value = json.dumps({"result": {"nextcode": code}}).encode()
            self.assertEqual(probe(*self.args), expected)
        self.open.assert_called_with("api.steampowered.com", timeout=10)
        self.assertIn("steamidkey=ABCD-EFGH-IJKL", self.conn.request.call_args.args[1])

    def test_no_redirect_or_retry(self):
        for status, expected in [(302, "unavailable"), (403, "denied"), (412, "check_known_code"),
                                 (429, "rate_limited"), (503, "retry_later")]:
            self.response.status = status
            self.assertEqual(probe(*self.args), expected)
        self.assertEqual(self.conn.request.call_count, 5)
        self.response.read.assert_not_called()

    def test_pending_requires_no_change_response(self):
        self.response.status = 202
        self.response.read.return_value = b'{"result":{"nextcode":"n/a"}}'
        self.assertEqual(probe(*self.args), "no_change")
        self.response.read.return_value = b""
        self.assertEqual(probe(*self.args), "invalid_response")

    def test_no_secret_arguments_or_unmasked_prompt(self):
        from scripts import steam_history as history
        with patch.object(history.getpass, "getpass") as prompt, patch.object(history.sys.stdin, "isatty") as tty:
            for tty.return_value, argv in [(True, ["probe", "bad"]), (False, ["probe"])]:
                with patch.object(history.sys, "argv", argv), self.assertRaises(SystemExit):
                    history.main()
            prompt.assert_not_called()
            tty.return_value = True
            prompt.side_effect = history.getpass.GetPassWarning()
            with patch.object(history.sys, "argv", ["probe"]), self.assertRaises(SystemExit):
                history.main()
        self.open.assert_not_called()

    def test_local_validation_and_failure(self):
        self.assertEqual(probe(*self.args[:-1], "bad"), "invalid_input")
        self.open.assert_not_called()
        self.conn.request.side_effect = TimeoutError("private")
        self.assertEqual(probe(*self.args), "unavailable")
        self.conn.close.assert_called_once()
