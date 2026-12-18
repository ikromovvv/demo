from contextlib import redirect_stderr
from io import StringIO
from types import SimpleNamespace
from importlib.util import find_spec
import json
import os
import unittest
from unittest.mock import Mock, patch

from scripts import limited_http as bench


def sample(*, cpu_ids, address_space, digest="a" * 64):
    return {
        "process_limits": {
            "benchmark": "process_limits",
            "cpu_ids": cpu_ids,
            "virtual_address_space_soft_bytes": address_space,
            "virtual_address_space_hard_bytes": address_space,
        },
        bench.WORKLOAD: {
            "benchmark": bench.WORKLOAD,
            "response_sha256": digest,
            "runs": [{
                "workers": workers, "samples_per_route": 8, "requests": 32,
                "hash_mismatches": 0, "http_errors": 0, "transport_errors": 0,
                "p95_ms": dict.fromkeys(bench.ROUTES, 0.2),
                "requests_per_second": 100, "python_cpu_ms_per_request": 0.2,
                "python_peak_rss_mib": 64,
            } for workers in (1, 4)],
        },
        bench.RECOVERY: {"benchmark": bench.RECOVERY, "interruption_to_ready_ms": 15, "restart_to_ready_ms": 12},
    }


class LimitedHttpTests(unittest.TestCase):
    def test_postgres_url_requires_explicit_loopback_without_connection_overrides(self):
        url = "postgres://test:secret@127.0.0.1:55432/demolens"
        self.assertEqual(bench.database_url({"DATABASE_URL": url}), url)
        for invalid in ("", "postgres://test@localhost:5432/db", "postgres://test@127.0.0.1/db",
                        "postgres://test@remote:5432/db", f"{url}?host=remote", "sqlite:///test.db"):
            with self.subTest(url=invalid), self.assertRaisesRegex(ValueError, "loopback"):
                bench.database_url({"DATABASE_URL": invalid})

    def test_unsupported_system_reports_failure_before_spawning(self):
        stderr = StringIO()
        with patch.object(bench.sys, "platform", "darwin"), patch.object(bench.sys, "argv", ["limited_http.py"]):
            with patch.object(bench, "measure") as measure, redirect_stderr(stderr):
                self.assertEqual(bench.main(), 2)
            measure.assert_not_called()
        self.assertIn("requires Linux", stderr.getvalue())

    def test_direct_sample_argument_cannot_bypass_isolated_child_environment(self):
        stderr = StringIO()
        with (
            patch.object(bench.sys, "argv", ["limited_http.py", "--sample", "limited"]),
            patch.object(bench, "_run_sample") as sample,
            redirect_stderr(stderr),
        ):
            with self.assertRaises(SystemExit) as caught:
                bench.main()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("unrecognized arguments", stderr.getvalue())
        sample.assert_not_called()

    def test_child_receives_only_explicit_fixture_environment(self):
        reports = sample(cpu_ids=[1], address_space=2048 * bench.MIB)
        output = "\n".join(map(json.dumps, reports.values()))
        args = SimpleNamespace(rounds=2, address_space_mib=2048)
        url = "postgres://test@127.0.0.1:55432/test"
        with (
            patch.dict(os.environ, {"PGHOSTADDR": "192.0.2.2", "DJANGO_SECRET_KEY": "private",
                                    "S3_BUCKET": "private", "DJANGO_LOAD_DOTENV": "1"}),
            patch.object(bench.subprocess, "run", return_value=Mock(stdout=output)) as run,
        ):
            self.assertEqual(bench.measure("limited", args, url), reports)
        env = run.call_args.kwargs["env"]
        self.assertEqual(set(env), {"PATH", "DJANGO_LOAD_DOTENV", "DATABASE_URL", "MEDIA_ROOT",
                                    "DEMOLENS_MIXED_HTTP_REDIS_URL", "DEMOLENS_MIXED_LOAD_ROUNDS"})
        self.assertEqual(env["DJANGO_LOAD_DOTENV"], "0")
        self.assertEqual(env["DATABASE_URL"], url)
        self.assertEqual(run.call_args.args[0][1:4], ["-I", "-c", bench.CHILD_ENTRY])

    @unittest.skipUnless(find_spec("resource"), "resource is unavailable on Windows")
    def test_reports_measured_limits_for_a_single_allowed_cpu(self):
        import resource

        cap = 2048 * bench.MIB
        with (
            patch.object(os, "sched_getaffinity", create=True, side_effect=[{3, 8}, {3}]),
            patch.object(os, "sched_setaffinity", create=True) as affinity,
            patch.object(resource, "getrlimit", side_effect=[(resource.RLIM_INFINITY, resource.RLIM_INFINITY), (cap, cap)]),
            patch.object(resource, "setrlimit") as limit,
        ):
            report = bench.apply_limits(2048)
        affinity.assert_called_once_with(0, {3})
        limit.assert_called_once_with(resource.RLIMIT_AS, (cap, cap))
        self.assertEqual(report["cpu_ids"], [3])
        self.assertEqual(report["virtual_address_space_soft_bytes"], cap)
        self.assertEqual(report["virtual_address_space_hard_bytes"], cap)

    @unittest.skipUnless(find_spec("resource"), "resource is unavailable on Windows")
    def test_rejects_a_limit_above_the_inherited_soft_bound(self):
        import resource

        with (
            patch.object(os, "sched_getaffinity", create=True, return_value={3}),
            patch.object(os, "sched_setaffinity", create=True) as affinity,
            patch.object(resource, "getrlimit", return_value=(1024 * bench.MIB, resource.RLIM_INFINITY)),
            patch.object(resource, "setrlimit") as limit,
        ):
            with self.assertRaisesRegex(RuntimeError, "Inherited"):
                bench.apply_limits(2048)
        affinity.assert_not_called()
        limit.assert_not_called()

    def test_parse_requires_successful_full_workload_and_recovery(self):
        result = sample(cpu_ids=[1, 2], address_space=None)
        output = "\n".join(map(json.dumps, result.values()))
        self.assertEqual(bench.parse_sample(output, 2), result)
        with self.assertRaisesRegex(RuntimeError, "Check for skipped tests"):
            bench.parse_sample("Ran 1 test\nOK (skipped=1)", 2)
        with self.assertRaisesRegex(RuntimeError, "Duplicate"):
            bench.parse_sample(output + "\n" + json.dumps(result[bench.WORKLOAD]), 2)
        with self.assertRaisesRegex(RuntimeError, "workload size"):
            bench.parse_sample(output, 3)
        result[bench.WORKLOAD]["runs"][1]["hash_mismatches"] = 1
        with self.assertRaisesRegex(RuntimeError, "response mismatches"):
            bench.parse_sample("\n".join(map(json.dumps, result.values())), 2)

    def test_parse_requires_real_metrics(self):
        result = sample(cpu_ids=[1, 2], address_space=None)
        run = result[bench.WORKLOAD]["runs"][0]
        for key in ("p95_ms", "requests_per_second", "python_cpu_ms_per_request", "python_peak_rss_mib"):
            with self.subTest(key=key):
                original = run.pop(key)
                with self.assertRaisesRegex(RuntimeError, "Missing"):
                    bench.parse_sample("\n".join(map(json.dumps, result.values())), 2)
                run[key] = original
        result[bench.RECOVERY]["restart_to_ready_ms"] = float("nan")
        with self.assertRaisesRegex(RuntimeError, "invalid benchmark metric"):
            bench.parse_sample("\n".join(map(json.dumps, result.values())), 2)

    def test_compare_requires_expected_limits_and_matching_content(self):
        baseline = sample(cpu_ids=[3, 5], address_space=None)
        limited = sample(cpu_ids=[3], address_space=2048 * bench.MIB)
        bench.compare(baseline, limited, 2048)
        with self.assertRaisesRegex(RuntimeError, "incorrect limits"):
            bench.compare(baseline, limited, 1024)
        limited[bench.WORKLOAD]["response_sha256"] = "b" * 64
        with self.assertRaisesRegex(RuntimeError, "fingerprints differ"):
            bench.compare(baseline, limited, 2048)
