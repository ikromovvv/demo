"""Validate a private benchmark corpus and emit aggregate accuracy only."""
from __future__ import annotations

import json
import math
import re
import stat
from pathlib import Path

from .benchmark import _event_labels, _highlight_scope, _highlight_scope_counts, _highlight_scores, _ratio, compare
from .metrics import PlayerStats

SOURCES = ("faceit", "premier", "competitive", "other")
VERSION = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}")
DIGEST = re.compile(r"[a-fA-F0-9]{64}")
HIGHLIGHT_TYPES = {"ace", "4k", "3k", "clutch", "wallbang", "noscope", "entry_frag", "multi_kill", "round_winner"}
PLAYER_METRICS = (set(PlayerStats.__dataclass_fields__) - {"name", "steamid", "rating_formula", "multi_kills"}
                  | {f"multi_{n}k" for n in range(1, 6)})
DECIMAL_METRICS = {"kd", "adr", "hs_pct", "kast_pct", "entry_success_pct", "rating",
                   "enemy_blind_s", "team_blind_s", "self_blind_s"}
UTILITY_METRICS = {"enemies_blinded", "team_blinded", "self_blinded", "enemy_blind_s", "team_blind_s", "self_blind_s"}
MAX_TRUTH_BYTES = 1 << 20


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Truth contains duplicate JSON keys.")
    return result


def _values_are_valid(labels, accepted):
    return isinstance(labels, dict) and all(
        identity.strip() and isinstance(metrics, dict) and all(
            key in accepted and type(value) in (int, float) and 0 <= value <= 2**53 - 1
            and math.isfinite(value) and (key in DECIMAL_METRICS or type(value) is int)
            for key, value in metrics.items()
        )
        for identity, metrics in labels.items()
    )


def _demo_identity(path):
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or not metadata.st_size:
        raise ValueError("Expected a nonempty regular .dem file in the benchmark folder.")
    return metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns


def _load_truth(path, directory):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular truth file in the benchmark folder.")
    with path.open("rb") as file:
        payload = file.read(MAX_TRUTH_BYTES + 1)
    if len(payload) > MAX_TRUTH_BYTES:
        raise ValueError("A truth file exceeds the 1 MiB limit.")
    truth = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(truth, dict):
        raise ValueError("Truth must be a JSON object.")
    name = truth.get("demo")
    if not isinstance(name, str) or not re.fullmatch(r'[^/\\:\x00-\x1f<>|"*?]+\.[dD][eE][mM]', name):
        raise ValueError("Expected a local .dem filename.")
    demo = directory / name
    identity = _demo_identity(demo)
    expected = truth.get("expected_sha256")
    if not isinstance(expected, str) or not DIGEST.fullmatch(expected):
        raise ValueError("Expected a SHA-256 digest in every truth file.")
    if truth.get("source") not in SOURCES:
        raise ValueError("Unexpected source label.")
    for field, accepted in (("players", PLAYER_METRICS), ("utility", UTILITY_METRICS)):
        if not _values_are_valid(truth.get(field, {}), accepted):
            raise ValueError("Invalid player or utility labels.")
    reviewed = truth.get("reviewed_highlight_types", [])
    if not isinstance(reviewed, list) or any(type(kind) is not str or kind not in HIGHLIGHT_TYPES for kind in reviewed):
        raise ValueError("Invalid reviewed highlight types.")
    if len(set(reviewed)) != len(reviewed):
        raise ValueError("Duplicate reviewed highlight type.")
    highlights = truth.get("highlights", [])
    if not isinstance(highlights, list) or any(
        not isinstance(label, dict) or set(label) != {"type", "round", "player"}
        or type(label["round"]) is not int or label["round"] < 1
        or type(label["player"]) is not str or not label["player"].strip()
        or label["type"] not in reviewed
        for label in highlights
    ):
        raise ValueError("Invalid highlight label.")
    if len({(label["type"], label["round"], label["player"]) for label in highlights}) != len(highlights):
        raise ValueError("Duplicate highlight label.")
    _highlight_scope(truth)
    reviewed_events, _ = _event_labels(truth)
    if not (reviewed or reviewed_events
            or any(truth.get("players", {}).values()) or any(truth.get("utility", {}).values())):
        raise ValueError("A truth file has no reviewed metrics or highlight types.")
    return demo, expected.lower(), truth, identity


def _summarize(reports):
    metrics = sum(row["metric_checks"] for row in reports)
    utility = sum(row["utility_checks"] for row in reports)
    metric_matches = metrics - sum(len(row["mismatches"]) for row in reports)
    utility_matches = utility - sum(len(row["utility_mismatches"]) for row in reports)
    scores = [score for row in reports for score in row["highlight_by_type"].values()]
    event_scores = {}
    for row in reports:
        for kind, score in row.get("highlight_event_by_type", {}).items():
            event_scores.setdefault(kind, []).append(score)
    summary = {
        "demos": len(reports),
        "metric_checks": metrics,
        "metric_matches": metric_matches,
        "metric_accuracy": _ratio(metric_matches, metrics),
        "utility_checks": utility,
        "utility_matches": utility_matches,
        "utility_accuracy": _ratio(utility_matches, utility),
        "highlight_micro": _highlight_scores(*(sum(score[key] for score in scores) for key in ("tp", "fp", "fn"))),
        "highlight_reviewed_demos": sum(bool(row["highlight_by_type"]) for row in reports),
        **_highlight_scope_counts(reports),
    }
    if event_scores:
        summary["highlight_event_by_type"] = {
            kind: {
                **_highlight_scores(*(sum(score[key] for score in rows) for key in ("tp", "fp", "fn"))),
                "reviewed_demos": len(rows),
            }
            for kind, rows in sorted(event_scores.items())
        }
    return summary


def run_summary(directory: str | Path) -> dict:
    from .pipeline import run, sha256_file

    directory = Path(directory)
    paths = sorted(directory.glob("*.truth.json"))
    if not paths:
        raise ValueError("No truth files found.")
    inputs = []
    seen = set()
    for path in paths:
        demo, expected, truth, identity = _load_truth(path, directory)
        if expected in seen:
            raise ValueError("Duplicate demo digest.")
        if sha256_file(demo) != expected or _demo_identity(demo) != identity:
            raise ValueError("A demo does not match its expected digest.")
        seen.add(expected)
        inputs.append((demo, expected, truth, identity))

    reports = []
    by_source = {}
    versions = set()
    for demo, expected, truth, identity in inputs:
        if _demo_identity(demo) != identity:
            raise ValueError("A demo changed before parsing.")
        parsed = run(demo)
        if _demo_identity(demo) != identity:
            raise ValueError("A demo changed during parsing.")
        provenance = parsed["provenance"]
        if provenance["sha256"] != expected:
            raise ValueError("A demo changed before parsing.")
        parser, demoparser2 = (provenance[key] for key in ("parser_version", "demoparser2_version"))
        if not all(isinstance(label, str) and (label == "unknown" or VERSION.fullmatch(label))
                   for label in (parser, demoparser2)):
            raise ValueError("Unexpected parser version label.")
        versions.add((parser, demoparser2))
        report = compare(parsed, truth, reject_duplicate_labels=True)
        reports.append(report)
        by_source.setdefault(truth["source"], []).append(report)

    return {
        "schema_version": 1,
        **_summarize(reports),
        "by_source": {source: _summarize(by_source[source]) for source in sorted(by_source)},
        "parser_versions": [{"parser": parser, "demoparser2": demoparser2} for parser, demoparser2 in sorted(versions)],
    }
