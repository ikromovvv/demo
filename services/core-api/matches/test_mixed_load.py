"""Run this PostgreSQL test with DEMOLENS_MIXED_LOAD_ROUNDS=40 for more samples."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
from math import ceil
import os
import sys
from threading import Barrier
from time import perf_counter, process_time

from django.db import connection, connections
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from .models import Demo, DemoUpload, Match, MatchPositions, Round


def peak_rss_mib():
    """Process high-water mark for this test invocation, including setup."""
    if sys.platform not in {"darwin", "linux"}:
        return None
    from resource import RUSAGE_SELF, getrusage

    units_per_mib = 1024 * 1024 if sys.platform == "darwin" else 1024
    return round(getrusage(RUSAGE_SELF).ru_maxrss / units_per_mib, 2)


class MixedWorkload:
    benchmark_name = "mixed_api_in_process"

    def create_account(self, index):
        owner = User.objects.create_user(f"mixed-load-{index}", email=f"mixed-{index}@example.test", credits=index)
        demo = Demo.objects.create(
            sha256=f"{index:064x}", original_name="synthetic.dem", size_bytes=100,
            status=Demo.Status.READY,
        )
        DemoUpload.objects.create(user=owner, demo=demo)
        match = Match.objects.create(demo=demo, map_name="de_test", rounds_played=1, rating_formula="fixture")
        Round.objects.create(match=match, number=1, start_tick=1, end_tick=97, t_players=["sample"])
        MatchPositions.objects.create(
            match=match,
            data={
                "step": 32,
                "bounds": [index, 10, index + 1, 11],
                "rounds": {"1": {
                    "t": [1, 33, 65, 97],
                    "p": {"sample": [[index, 10, 0, 100], [index + 1, 11, 0, 100], None, None]},
                }},
            },
        )
        return owner.pk, demo.pk, match.pk

    @staticmethod
    def routes(account):
        _, demo, match = account
        return {
            "demo_progress": f"/api/v1/demos/progress?ids={demo}",
            "entitlements": "/api/v1/auth/entitlements",
            "replay": f"/api/v1/matches/{match}/positions?round=1",
            "heatmap": f"/api/v1/matches/{match}/heatmap?side=T",
        }

    @contextmanager
    def workload_client(self, account):
        yield self.client_for(account)

    def prepare_measurement_thread(self):
        """Optional setup for each client thread before synchronizing the load."""

    @staticmethod
    def probe(client, routes):
        for name, path in routes.items():
            start = perf_counter()
            response = client.get(path)
            elapsed_ms = (perf_counter() - start) * 1000
            yield name, response.status_code, sha256(response.content).hexdigest(), elapsed_ms

    def measure(self, accounts, baseline, workers, rounds):
        gate = Barrier(workers, timeout=15)

        def run(account):
            try:
                self.prepare_measurement_thread()
                routes = self.routes(account)
                with self.workload_client(account) as client:
                    gate.wait()
                    return [sample for _ in range(rounds) for sample in self.probe(client, routes)]
            finally:
                connections.close_all()

        begin, cpu_begin = perf_counter(), process_time()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            groups = list(pool.map(run, accounts))
        elapsed = perf_counter() - begin
        cpu = process_time() - cpu_begin
        durations = defaultdict(list)
        http_errors = transport_errors = mismatches = 0
        for account, samples in zip(accounts, groups, strict=True):
            for name, status, digest, duration in samples:
                durations[name].append(duration)
                http_errors += status not in (0, 200)
                transport_errors += status == 0
                mismatches += digest != baseline[account[0]][name]
        count = sum(map(len, durations.values()))
        p95 = {name: round(sorted(values)[ceil(len(values) * 0.95) - 1], 3)
               for name, values in durations.items()}
        return {
            "workers": workers,
            "requests": count,
            "samples_per_route": rounds * len(accounts),
            "http_errors": http_errors,
            "transport_errors": transport_errors,
            "hash_mismatches": mismatches,
            "p95_ms": p95,
            "requests_per_second": round(count / elapsed, 2),
            "python_cpu_ms_per_request": round(cpu * 1000 / count, 3),
            "python_peak_rss_mib": peak_rss_mib(),
        }

    def test_mixed_read_workload_preserves_results_and_owner_boundaries(self):
        # The upper bound leaves room for warm-up, both runs and privacy probes
        # within the default 600 requests per hour for each account.
        rounds = int(os.getenv("DEMOLENS_MIXED_LOAD_ROUNDS", "2"))
        self.assertTrue(1 <= rounds <= 40)
        accounts = [self.create_account(i) for i in range(1, 5)]
        baseline = {}
        for account in accounts:
            baseline[account[0]] = {}
            with self.workload_client(account) as client:
                for name, status, digest, _ in self.probe(client, self.routes(account)):
                    self.assertEqual(status, 200, name)
                    baseline[account[0]][name] = digest

        self.assertEqual(len({values["entitlements"] for values in baseline.values()}), len(accounts))
        runs = [self.measure(accounts, baseline, workers, rounds) for workers in (1, 4)]
        for run in runs:
            self.assertEqual(run["http_errors"], 0, run)
            self.assertEqual(run["transport_errors"], 0, run)
            self.assertEqual(run["hash_mismatches"], 0, run)

        # Check permission and the next serial read after concurrent cache use.
        owner, neighbor = accounts[:2]
        with self.workload_client(owner) as client:
            foreign = self.routes(neighbor)
            for name in ("replay", "heatmap"):
                self.assertEqual(client.get(foreign[name]).status_code, 404, name)
            foreign_progress = client.get(foreign["demo_progress"])
            self.assertEqual(foreign_progress.status_code, 200)
            self.assertEqual(foreign_progress.json()["results"], [])
            for name, status, digest, _ in self.probe(client, self.routes(owner)):
                self.assertEqual(status, 200, name)
                self.assertEqual(digest, baseline[owner[0]][name], name)

        self.check_recovery(owner, baseline[owner[0]])
        response_sha256 = sha256(json.dumps(
            [baseline[account[0]] for account in accounts], sort_keys=True,
        ).encode()).hexdigest()
        print(json.dumps({
            "benchmark": self.benchmark_name,
            "response_sha256": response_sha256,
            "runs": runs,
        }, sort_keys=True), flush=True)

    def check_recovery(self, owner, baseline):
        """Optional transport-specific recovery after the shared workload."""


class MixedLoadTests(MixedWorkload, TransactionTestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("The concurrent API sample uses committed PostgreSQL fixtures.")
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": self.id(),
        }}))

    @staticmethod
    def client_for(account):
        client = APIClient(raise_request_exception=False)
        client.force_authenticate(User.objects.get(pk=account[0]))
        return client

    def prepare_measurement_thread(self):
        with connection.cursor() as cursor:
            cursor.execute("SET statement_timeout = '10s'")
