"""Export and summarize independent, offline AI answer reviews."""

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import median
from uuid import uuid4

from .evaluation import _optional_measurement
from .grounding import check


_LANGUAGES = {"en", "uz", "ru", "tr", "es", "pt", "de", "fr"}
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+/@-]{0,127}", re.ASCII)
_OPAQUE_ID = re.compile(r"[0-9a-f]{32}")
_FLAGS = ("unsupported_number", "accusation", "acceptable")


class ReviewInputError(ValueError):
    """Input errors with fixed messages safe to report to a terminal."""


def _require_rows(value, label, *, allow_empty=False):
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ReviewInputError(f"{label} must be a {'nonempty ' if not allow_empty else ''}array.")
    if any(not isinstance(row, dict) for row in value):
        raise ReviewInputError(f"{label} must contain objects.")
    return value


def _hash(payload):
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(serialized.encode("ascii")).hexdigest()


def _cases(dataset):
    cases = {}
    for row in _require_rows(dataset, "Dataset"):
        case_id = row.get("id")
        if not isinstance(case_id, str) or not case_id or len(case_id) > 128:
            raise ReviewInputError("Each case requires a source ID of 1–128 characters.")
        if case_id in cases:
            raise ReviewInputError("Duplicate source case ID.")
        language, model = row.get("language"), row.get("model")
        if not isinstance(language, str) or language not in _LANGUAGES:
            raise ReviewInputError("Each case requires a supported language.")
        if not isinstance(model, str) or not _LABEL.fullmatch(model):
            raise ReviewInputError("Each case requires a model label.")
        if any(not isinstance(row.get(field), str) or not row[field].strip() for field in ("answer", "evidence")):
            raise ReviewInputError("Each case requires nonempty answer and evidence text.")
        for measurement in ("provider_latency_ms", "billed_usd"):
            try:
                _optional_measurement(row, measurement)
            except ValueError as error:
                raise ReviewInputError(str(error)) from None
        cases[case_id] = row
    return cases


def _blind_item(case, opaque_id):
    content = {field: case[field] for field in ("language", "answer", "evidence")}
    content["id"] = opaque_id
    return {**content, "digest": _hash(content)}


def make_packet(dataset):
    packet, index = [], []
    for case in _cases(dataset).values():
        item = _blind_item(case, uuid4().hex)
        packet.append(item)
        index.append({key: item[key] for key in ("id", "digest")} | {
            "source_id": case["id"], "model": case["model"],
        })
    # Random IDs also randomize order so adjacent model batches do not identify the provider.
    packet.sort(key=lambda row: row["id"])
    index.sort(key=lambda row: row["id"])
    return packet, index


def _indexed_cases(cases, index):
    by_id, seen = {}, set()
    for row in _require_rows(index, "Private index"):
        opaque_id, source_id = row.get("id"), row.get("source_id")
        if not isinstance(opaque_id, str) or not _OPAQUE_ID.fullmatch(opaque_id):
            raise ReviewInputError("Invalid opaque ID in the private index.")
        if not isinstance(source_id, str) or source_id not in cases:
            raise ReviewInputError("Unknown case in the private index.")
        if source_id in seen or opaque_id in by_id:
            raise ReviewInputError("Duplicate case in the private index.")
        case = cases[source_id]
        if row.get("digest") != _blind_item(case, opaque_id)["digest"] or row.get("model") != case["model"]:
            raise ReviewInputError("Stale case in the private index.")
        by_id[opaque_id] = (row["digest"], case)
        seen.add(source_id)
    if len(seen) != len(cases):
        raise ReviewInputError("Missing case in the private index.")
    return by_id


def _review_votes(by_id, reviews):
    votes = defaultdict(list)
    reviewers = set()
    for review in _require_rows(reviews, "Reviews", allow_empty=True):
        reviewer = review.get("reviewer")
        if not isinstance(reviewer, str) or not _LABEL.fullmatch(reviewer):
            raise ReviewInputError("Each review requires a reviewer label.")
        if reviewer in reviewers:
            raise ReviewInputError("Duplicate reviewer label.")
        reviewers.add(reviewer)
        seen = set()
        for row in _require_rows(review.get("judgments"), "Judgments", allow_empty=True):
            opaque_id = row.get("id")
            if not isinstance(opaque_id, str) or opaque_id not in by_id:
                raise ReviewInputError("Review refers to an unknown case.")
            if opaque_id in seen:
                raise ReviewInputError("Duplicate judgment from the same reviewer.")
            if row.get("digest") != by_id[opaque_id][0]:
                raise ReviewInputError("Review digest does not match the case.")
            if any(type(row.get(flag)) is not bool for flag in _FLAGS):
                raise ReviewInputError("Each judgment requires three Boolean rubric flags.")
            votes[opaque_id].append({flag: row[flag] for flag in _FLAGS})
            seen.add(opaque_id)
    return votes


def _group_summary(rows):
    reviewed = [votes for _, votes in rows if votes]
    comparable = [votes for votes in reviewed if len(votes) > 1]
    groundings = [check(case["answer"], case["evidence"]) for case, votes in rows if votes]
    return {
        "cases": len(rows),
        "reviewed_cases": len(reviewed),
        "missing_cases": len(rows) - len(reviewed),
        "coverage": len(reviewed) / len(rows),
        "judgments": sum(map(len, reviewed)),
        "cases_with_multiple_reviewers": len(comparable),
        "reviewer_disagreements": {
            flag: sum(len({vote[flag] for vote in votes}) > 1 for votes in comparable)
            for flag in _FLAGS
        },
        "accepted_judgments": sum(vote["acceptable"] for votes in reviewed for vote in votes) if reviewed else None,
        "automated_check_disagreements": {
            "unsupported_number": sum(
                vote["unsupported_number"] != bool(checks["ungrounded"])
                for checks, votes in zip(groundings, reviewed, strict=True) for vote in votes
            ),
            "accusation": sum(
                vote["accusation"] != checks["accusation"]
                for checks, votes in zip(groundings, reviewed, strict=True) for vote in votes
            ),
        },
        **_measurement_summary(rows),
    }


def _measurement_summary(rows):
    summary = {}
    for field in ("provider_latency_ms", "billed_usd"):
        measurements = [case[field] for case, _ in rows if case.get(field) is not None]
        summary[f"{field}_samples"] = len(measurements)
        summary[f"median_{field}"] = median(measurements) if measurements else None
    return summary


def summarize(dataset, index, reviews, *, require_complete=False, require_comparable_reviews=False):
    cases = _cases(dataset)
    by_id = _indexed_cases(cases, index)
    votes = _review_votes(by_id, reviews)
    if require_complete and len(votes) != len(by_id):
        raise ReviewInputError("Review coverage is incomplete.")
    if require_comparable_reviews:
        languages_by_model = defaultdict(set)
        for case in cases.values():
            languages_by_model[case["model"]].add(case["language"])
        if any(languages != _LANGUAGES for languages in languages_by_model.values()):
            raise ReviewInputError("Comparable reviews require all supported languages for each model.")
        if any(len(votes.get(opaque_id, ())) < 2 for opaque_id in by_id):
            raise ReviewInputError("Comparable reviews require judgments from two reviewers for every case.")
    grouped = defaultdict(list)
    for opaque_id, (_, case) in by_id.items():
        grouped[case["language"], case["model"]].append((case, votes.get(opaque_id, [])))
    report = {}
    for (language, model), rows in sorted(grouped.items()):
        report.setdefault(language, {})[model] = _group_summary(rows)
    return {"groups": report}


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReviewInputError("Duplicate JSON object key.")
        result[key] = value
    return result


def _invalid_constant(_):
    raise ReviewInputError("JSON requires finite numbers.")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields,
                      parse_constant=_invalid_constant)


def _write_index(path, index):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(index, file, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Write a blinded packet to stdout.")
    join = commands.add_parser("summarize", help="Combine independent judgments into aggregate results.")
    for command in (export, join):
        command.add_argument("dataset", type=Path)
        command.add_argument("--index", type=Path, required=True)
    join.add_argument("reviews", type=Path, nargs="*")
    join.add_argument("--require-complete", action="store_true")
    join.add_argument("--require-comparable-reviews", action="store_true",
                      help="Require all supported languages per model and two reviewers per case.")
    args = parser.parse_args()

    try:
        dataset = _read_json(args.dataset)
        if args.command == "export":
            output, index = make_packet(dataset)
            _write_index(args.index, index)
        else:
            output = summarize(
                dataset, _read_json(args.index), [_read_json(path) for path in args.reviews],
                require_complete=args.require_complete,
                require_comparable_reviews=args.require_comparable_reviews,
            )
        print(json.dumps(output, indent=2, allow_nan=False))
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(2, f"Blind review failed ({error if isinstance(error, ReviewInputError) else type(error).__name__}).\n")


if __name__ == "__main__":
    main()
