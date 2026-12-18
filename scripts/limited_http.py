"""Compare the synthetic loopback HTTP workload with and without Linux process limits."""

import argparse
import json
from math import isfinite
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4


API_ROOT = Path(__file__).resolve().parents[1] / "services" / "core-api"
WORKLOAD = "mixed_api_loopback_http"
RECOVERY = "isolated_redis_recovery"
MIB = 1024 * 1024
ROUTES = {"demo_progress", "entitlements", "replay", "heatmap"}
CHILD_ENTRY = (
    "import runpy, sys; "
    "runpy.run_path(sys.argv[1])['_run_sample'](sys.argv[2], int(sys.argv[3]))"
)


def database_url(env):
    """Require an explicit loopback PostgreSQL endpoint without libpq overrides."""
    url = env.get("DATABASE_URL", "")
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"postgres", "postgresql"}
        or parsed.hostname not in {"127.0.0.1", "::1"}
        or not parsed.port
        or not parsed.username
        or not parsed.path.strip("/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Set DATABASE_URL to a disposable loopback PostgreSQL endpoint and explicit port.")
    return url


def apply_limits(address_space_mib):
    import resource

    cpus = sorted(os.sched_getaffinity(0))
    previous_soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    if address_space_mib is not None:
        limit = address_space_mib * MIB
        for inherited in (previous_soft, hard):
            if inherited != resource.RLIM_INFINITY and inherited < limit:
                raise RuntimeError("Inherited address space limit is below the requested limit.")
        os.sched_setaffinity(0, {cpus[0]})
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    applied_cpus = sorted(os.sched_getaffinity(0))
    applied_soft, applied_hard = resource.getrlimit(resource.RLIMIT_AS)
    if address_space_mib is not None and (applied_cpus != cpus[:1] or (applied_soft, applied_hard) != (limit, limit)):
        raise RuntimeError("The process limits could not be verified.")
    return {
        "cpu_ids": applied_cpus,
        "virtual_address_space_soft_bytes": None if applied_soft == resource.RLIM_INFINITY else applied_soft,
        "virtual_address_space_hard_bytes": None if applied_hard == resource.RLIM_INFINITY else applied_hard,
    }


def _run_sample(mode, address_space_mib):
    limits = apply_limits(address_space_mib if mode == "limited" else None)
    database_url(os.environ)
    print(json.dumps({"benchmark": "process_limits", **limits}), flush=True)
    sys.path.insert(0, str(API_ROOT))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    from django.conf import settings
    from django.core.management import execute_from_command_line

    # A fresh database gives both executions independent, reproducible fixtures.
    settings.DATABASES["default"].setdefault("TEST", {})["NAME"] = f"test_dl_http_{uuid4().hex}"
    execute_from_command_line([
        "manage.py", "test", "matches.test_mixed_http", "--noinput", "--parallel=1",
    ])


def validate_metrics(values, keys):
    for key in keys:
        value = values.get(key)
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            raise RuntimeError(f"Missing or invalid benchmark metric: {key}")


def parse_sample(output, rounds):
    wanted = {"process_limits", WORKLOAD, RECOVERY}
    records = {}
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict) or record.get("benchmark") not in wanted:
            continue
        name = record["benchmark"]
        if name in records:
            raise RuntimeError(f"Duplicate benchmark record: {name}")
        records[name] = record
    if set(records) != wanted:
        raise RuntimeError("The HTTP benchmark did not complete. Check for skipped tests and missing measurements.")
    workload = records[WORKLOAD]
    runs = workload.get("runs", [])
    if [(run["workers"], run["samples_per_route"], run["requests"]) for run in runs] != [
        (workers, rounds * 4, rounds * 16) for workers in (1, 4)
    ]:
        raise RuntimeError("Unexpected HTTP workload size.")
    if any(run[key] != 0 for run in runs for key in ("http_errors", "transport_errors", "hash_mismatches")):
        raise RuntimeError("The HTTP workload reported errors or response mismatches.")
    for run in runs:
        p95 = run.get("p95_ms")
        if not isinstance(p95, dict) or set(p95) != ROUTES:
            raise RuntimeError("Missing per-route p95 results.")
        validate_metrics(p95, ROUTES)
        validate_metrics(run, ("requests_per_second", "python_cpu_ms_per_request", "python_peak_rss_mib"))
    validate_metrics(records[RECOVERY], ("interruption_to_ready_ms", "restart_to_ready_ms"))
    digest = workload.get("response_sha256", "")
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise RuntimeError("Missing response fingerprint from the HTTP workload.")
    return records


def compare(baseline, limited, address_space_mib):
    cap = address_space_mib * MIB
    initial = baseline["process_limits"]
    applied = limited["process_limits"]
    if (
        not initial["cpu_ids"]
        or applied["cpu_ids"] != initial["cpu_ids"][:1]
        or applied["virtual_address_space_soft_bytes"] != cap
        or applied["virtual_address_space_hard_bytes"] != cap
    ):
        raise RuntimeError("Missing or incorrect limits in the constrained subprocess.")
    if baseline[WORKLOAD]["response_sha256"] != limited[WORKLOAD]["response_sha256"]:
        raise RuntimeError("Response fingerprints differ between baseline and constrained samples.")


def measure(mode, args, url):
    with TemporaryDirectory(prefix="demolens-limited-http-") as directory:
        # Keep provider configuration, existing media, and dotenv out of this fixture.
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "DJANGO_LOAD_DOTENV": "0",
            "DATABASE_URL": url,
            "MEDIA_ROOT": directory,
            "DEMOLENS_MIXED_HTTP_REDIS_URL": "1",
            "DEMOLENS_MIXED_LOAD_ROUNDS": str(args.rounds),
        }
        completed = subprocess.run(
            [sys.executable, "-I", "-c", CHILD_ENTRY, str(Path(__file__).resolve()),
             mode, str(args.address_space_mib)],
            cwd=API_ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            text=True, check=True,
        )
        return parse_sample(completed.stdout, args.rounds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=2, choices=range(1, 41), metavar="1..40")
    parser.add_argument("--address-space-mib", type=int, default=2048, help="Virtual address space limit in MiB")
    args = parser.parse_args()
    if args.address_space_mib <= 0:
        parser.error("--address-space-mib must be positive")
    if sys.platform != "linux" or not hasattr(os, "sched_getaffinity"):
        print("The HTTP resource comparison requires Linux CPU affinity and RLIMIT_AS.", file=sys.stderr)
        return 2

    try:
        url = database_url(os.environ)
        baseline = measure("baseline", args, url)
        limited = measure("limited", args, url)
        compare(baseline, limited, args.address_space_mib)
        print(json.dumps({
            "benchmark": "linux_http_resource_comparison",
            "scope": "Django and HTTP clients share one process. Redis inherits limits. PostgreSQL runs outside.",
            "rounds": args.rounds,
            "baseline": baseline,
            "limited": limited,
        }, sort_keys=True))
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"HTTP resource comparison failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
