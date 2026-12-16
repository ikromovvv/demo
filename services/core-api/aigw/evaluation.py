"""Offline replay of independently labeled AI answers. Reads local JSON only."""

import argparse
import json
from math import isfinite
from pathlib import Path
from statistics import median
from time import perf_counter

from .grounding import check


def _optional_measurement(case, field):
    value = case.get(field)
    if value is None:
        return None
    if type(value) in (int, float) and value >= 0:
        try:
            if isfinite(value):
                return value
        except OverflowError:
            pass
    raise ValueError(f"{field} must be a finite nonnegative number or null.")


def evaluate(cases, *, clock=perf_counter):
    rows = []
    for case in cases:
        ungrounded = case.get("expected_ungrounded")
        if not isinstance(ungrounded, list) or any(not isinstance(number, str) for number in ungrounded):
            raise ValueError("expected_ungrounded must be an ordered list of strings.")
        accusation = case.get("expected_accusation")
        if type(accusation) is not bool:
            raise ValueError("expected_accusation must be true or false.")
        acceptable = case.get("expert_acceptable")
        if acceptable is not None and type(acceptable) is not bool:
            raise ValueError("expert_acceptable must be true, false or null.")
        provider_latency_ms = _optional_measurement(case, "provider_latency_ms")
        billed_usd = _optional_measurement(case, "billed_usd")

        start = clock()
        verdict = check(case["answer"], case["evidence"])
        latency_ms = (clock() - start) * 1000
        expected = {"ungrounded": ungrounded, "accusation": accusation}
        rows.append({
            "id": case["id"],
            "language": case["language"],
            "model": case["model"],
            "checks_agree": verdict == expected,
            "grounding_ms": round(latency_ms, 3),
            "provider_latency_ms": provider_latency_ms,
            "billed_usd": billed_usd,
            "expert_acceptable": acceptable,
        })
    groups = {}
    for key in sorted({(row["language"], row["model"]) for row in rows}):
        group = [row for row in rows if (row["language"], row["model"]) == key]
        latency = [row["provider_latency_ms"] for row in group if row["provider_latency_ms"] is not None]
        cost = [row["billed_usd"] for row in group if row["billed_usd"] is not None]
        acceptability = [row["expert_acceptable"] for row in group if row["expert_acceptable"] is not None]
        groups.setdefault(key[0], {})[key[1]] = {
            "cases": len(group),
            "grounding_agreements": sum(row["checks_agree"] for row in group),
            "median_grounding_ms": median(row["grounding_ms"] for row in group),
            "provider_latency_samples": len(latency),
            "median_provider_latency_ms": median(latency) if latency else None,
            "price_samples": len(cost),
            "median_billed_usd": median(cost) if cost else None,
            "expert_reviews": len(acceptability),
            "expert_accepted": sum(acceptability) if acceptability else None,
        }
    return {"groups": groups, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.dataset.read_text(encoding="utf-8"))), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
