import io
import json
import subprocess
import sys
import unittest

from scripts.demo_availability import report


MATCH = "PrivateMatchA123"
FINISHED = "2026-12-17T00:00:00Z"


def event(second, outcome, **overrides):
    return {
        "source": "faceit",
        "method": "user",
        "match": MATCH,
        "finished_at": FINISHED,
        "observed_at": f"2026-12-17T00:00:{second:02d}Z",
        "outcome": outcome,
    } | overrides


def encode(*rows):
    return b"".join(json.dumps(row).encode("utf-8") + b"\n" for row in rows)


class AvailabilityTests(unittest.TestCase):
    def test_out_of_order_rows_use_latest_download_and_first_later_unavailability(self):
        rows = [
            event(42, "unavailable"),
            event(18, "downloaded"),
            event(46, "unavailable"),
            event(29, "downloaded"),
            event(32, "denied"),
        ]
        result = report(io.BytesIO(encode(*rows)))

        self.assertEqual(result, [{
            "source": "faceit",
            "method": "user",
            "last_download_s": 29,
            "first_unavailable_s": 42,
            "recovered": False,
            "counts": {"unavailable": 2, "downloaded": 2, "denied": 1},
        }])
        self.assertEqual(result, report(io.BytesIO(encode(*reversed(rows)))))

    def test_metadata_and_transient_failures_do_not_establish_either_bound(self):
        outcomes = ("metadata", "denied", "rate_limited", "temporary_error", "link_expired")
        result, = report(io.BytesIO(encode(*(event(i, outcome) for i, outcome in enumerate(outcomes)))))

        self.assertIsNone(result["last_download_s"])
        self.assertIsNone(result["first_unavailable_s"])
        self.assertFalse(result["recovered"])
        self.assertEqual(result["counts"], dict.fromkeys(outcomes, 1))

    def test_recovery_clears_earlier_unavailability_bound(self):
        rows = [event(7, "unavailable"), event(12, "downloaded"), event(17, "link_expired")]
        result, = report(io.BytesIO(encode(*rows)))

        self.assertTrue(result["recovered"])
        self.assertEqual(result["last_download_s"], 12)
        self.assertIsNone(result["first_unavailable_s"])

    def test_unavailable_only_has_upper_bound_and_no_success(self):
        result, = report(io.BytesIO(encode(event(44, "unavailable"), event(31, "unavailable"))))

        self.assertIsNone(result["last_download_s"])
        self.assertEqual(result["first_unavailable_s"], 31)
        self.assertFalse(result["recovered"])

    def test_groups_by_source_method_and_match_without_disclosing_alias(self):
        rows = [
            event(1, "downloaded"),
            event(1, "downloaded", method="api"),
            event(1, "downloaded", source="steam"),
            event(2, "unavailable", match="PrivateMatchB456"),
        ]
        result = report(io.BytesIO(encode(*rows)))

        self.assertCountEqual(
            (
                (row["source"], row["method"], row["last_download_s"], row["first_unavailable_s"])
                for row in result
            ),
            [
                ("faceit", "user", 1, None),
                ("faceit", "api", 1, None),
                ("steam", "user", 1, None),
                ("faceit", "user", None, 2),
            ],
        )
        self.assertNotIn("PrivateMatch", json.dumps(result))

    def test_rejects_invalid_or_contradictory_observations(self):
        good = event(11, "downloaded")
        invalid = {
            "empty": b"",
            "invalid utf8": b"\xff\n",
            "malformed JSON": b"{\n",
            "duplicate JSON key": b'{"source":"faceit",' + encode(good)[1:],
            "unknown key": encode(good | {"url": "https://example.invalid/demo"}),
            "unknown source": encode(good | {"source": "unapproved"}),
            "unknown outcome": encode(good | {"outcome": "gone"}),
            "unknown method": encode(good | {"method": "auto"}),
            "invalid match alias": encode(good | {"match": "https://example.invalid"}),
            "non-UTC timestamp": encode(good | {"observed_at": "2026-12-17T01:00:11+01:00"}),
            "impossible date": encode(good | {"finished_at": "2026-02-30T00:00:00Z"}),
            "observation before end": encode(good | {"finished_at": "2026-12-17T00:00:12Z"}),
            "inconsistent finish": encode(good, event(12, "unavailable", finished_at="2026-12-17T00:00:01Z")),
            "exact duplicate": encode(good, good),
            "contradictory outcome": encode(good, event(11, "unavailable")),
        }
        for reason, content in invalid.items():
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                report(io.BytesIO(content))

    def test_cli_prints_elapsed_values_and_rejects_invalid_input_privately(self):
        cmd = [sys.executable, "-m", "scripts.demo_availability"]
        good = event(15, "downloaded")
        success = subprocess.run(cmd, input=encode(good), capture_output=True, timeout=10, check=True)
        self.assertEqual(json.loads(success.stdout), report(io.BytesIO(encode(good))))
        self.assertNotIn(MATCH.encode(), success.stdout)
        self.assertFalse(success.stderr)

        secret = "PrivateFixtureToken123"
        failure = subprocess.run(
            cmd,
            input=encode(good, event(18, "unavailable", credential=secret)),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(failure.returncode, 2)
        self.assertFalse(failure.stdout)
        self.assertTrue(failure.stderr)
        self.assertNotIn(secret.encode(), failure.stderr)
        self.assertNotIn(MATCH.encode(), failure.stderr)
