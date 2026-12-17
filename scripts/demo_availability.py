"""Summarize permitted demo availability observations from private JSON Lines on stdin."""
from collections import Counter
from datetime import datetime
import json
import re
import sys

FIELDS = {"source", "method", "match", "finished_at", "observed_at", "outcome"}
OUTCOMES = {"downloaded", "unavailable", "metadata", "denied", "rate_limited", "temporary_error", "link_expired"}
MAX_ROWS = 10000
MAX_LINE = 1024


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return row


def _utc(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        raise ValueError("Expected UTC seconds")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _summary(source, method, observations):
    last = first = None
    recovered = False
    for seconds, outcome in sorted(observations.items()):
        if outcome == "downloaded":
            recovered |= first is not None
            last, first = seconds, None
        elif outcome == "unavailable" and first is None:
            first = seconds
    return dict(source=source, method=method, last_download_s=last, first_unavailable_s=first,
                recovered=recovered, counts=dict(Counter(observations.values())))


def report(binary_stream):
    groups = {}
    for index in range(MAX_ROWS + 1):
        line = binary_stream.readline(MAX_LINE + 1)
        if not line:
            break
        if index == MAX_ROWS or len(line) > MAX_LINE:
            raise ValueError("Input limit exceeded")
        try:
            row = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
        except RecursionError:
            raise ValueError("Invalid nesting") from None
        if not isinstance(row, dict) or row.keys() != FIELDS or not all(isinstance(v, str) for v in row.values()):
            raise ValueError("Invalid fields")
        if (row["source"] not in {"faceit", "steam", "other"} or row["method"] not in {"user", "api"}
                or not re.fullmatch("[a-zA-Z0-9_-]{1,64}", row["match"]) or row["outcome"] not in OUTCOMES):
            raise ValueError("Invalid observation")
        key = row["source"], row["method"], row["match"]
        finish = _utc(row["finished_at"])
        seconds = int((_utc(row["observed_at"]) - finish).total_seconds())
        original, observations = groups.setdefault(key, (finish, {}))
        if original != finish or seconds < 0 or seconds in observations:
            raise ValueError("Inconsistent observation times")
        observations[seconds] = row["outcome"]
    if not groups:
        raise ValueError("No observations")
    results = [_summary(source, method, observations)
               for (source, method, _), (_, observations) in groups.items()]
    # Ordering must not reflect private match aliases or input order.
    return sorted(results, key=lambda result: json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    try:
        print(json.dumps(report(sys.stdin.buffer), sort_keys=True))
    except (OSError, ValueError):
        print("Invalid availability input. Check format, limits and observation times.", file=sys.stderr)
        raise SystemExit(2)
