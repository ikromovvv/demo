"""Phase 0 accuracy benchmark (spec §5.4, §5.5, §13).

Ground-truth file format (one per demo, human-reviewed, e.g. from the in-game scoreboard):
{
  "demo": "match1.dem",
  "players": {"7656119...": {"kills": 21, "deaths": 15, "assists": 4, "adr": 88.2}},
  "reviewed_highlight_types": ["ace", "wallbang"],
  "highlights": [{"type": "ace", "round": 7, "player": "7656119..."}],
  "utility": {"7656119...": {"team_blinded": 1, "team_blind_s": 0.8, "self_blinded": 2}}
}
"""
from __future__ import annotations

import json
from pathlib import Path

FLOAT_METRICS = {"adr": 2.0, "hs_pct": 1.0, "kast_pct": 2.0}  # tolerance


def _ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def _highlight_scores(tp, fp, fn):
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn)}


def compare(result: dict, truth: dict, *, reject_duplicate_labels: bool = False) -> dict:
    by_sid = {p["steamid"]: p for p in result["players"]}
    by_name = {}
    for player in result["players"]:
        by_name.setdefault(player["name"].casefold(), []).append(player)

    def lookup(identity):
        if identity in by_sid:
            return by_sid[identity]
        candidates = by_name.get(identity.casefold(), [])
        return candidates[0] if len(candidates) == 1 else None

    def check_unique(group, seen, identity, player, metric):
        if not reject_duplicate_labels:
            return
        key = ("steamid", player["steamid"], metric) if player else ("unresolved", identity.casefold(), metric)
        if key in seen:
            raise ValueError(f"Duplicate {group} label for the same player and metric.")
        seen.add(key)

    checks, mismatches = 0, []
    seen = set()
    for sid, expected in truth.get("players", {}).items():
        got = lookup(sid)
        for metric, want in expected.items():
            check_unique("player", seen, sid, got, metric)
            if metric.startswith("multi_"):  # e.g. multi_3k -> multi_kills["3k"]
                checks += 1
                have = None if got is None else got.get("multi_kills", {}).get(metric[6:])
                if have != want:
                    mismatches.append({"player": sid, "metric": metric, "expected": want, "got": have})
                continue
            checks += 1
            have = None if got is None else got.get(metric)
            tol = FLOAT_METRICS.get(metric, 0)
            ok = have is not None and abs(float(have) - float(want)) <= tol
            if not ok:
                mismatches.append({"player": sid, "metric": metric, "expected": want, "got": have})

    utility = result.get("positions", {}).get("utility", {})
    utility_checks, utility_mismatches = 0, []
    seen.clear()
    for sid, expected in truth.get("utility", {}).items():
        player = lookup(sid)
        got = utility.get(player["steamid"], {}) if player else {}
        for metric, want in expected.items():
            check_unique("utility", seen, sid, player, metric)
            utility_checks += 1
            have = got.get(metric)
            tolerance = 0.05 if metric.endswith("_blind_s") else 0
            if have is None or abs(have - want) > tolerance:
                utility_mismatches.append({"player": sid, "metric": metric, "expected": want, "got": have})

    want_hl = set()
    for h in truth.get("highlights", []):
        player = lookup(h["player"])
        if player is None:
            raise ValueError("Unknown or ambiguous highlight player. Supply a roster Steam ID.")
        key = (h["type"], h["round"], player["steamid"])
        if reject_duplicate_labels and key in want_hl:
            raise ValueError("Duplicate highlight label for the same player, round and type.")
        want_hl.add(key)
    positive_types = {t for t, _, _ in want_hl}
    types = set(truth.get("reviewed_highlight_types", positive_types))
    if not positive_types <= types:
        raise ValueError("All labeled highlights must be in reviewed_highlight_types")
    got_hl = {(h["type"], h["round"], h["player"]) for h in result["highlights"] if h["type"] in types}
    true_pos, false_pos, false_neg = want_hl & got_hl, got_hl - want_hl, want_hl - got_hl
    scores = _highlight_scores(len(true_pos), len(false_pos), len(false_neg))
    by_type = {
        kind: _highlight_scores(*(sum(key[0] == kind for key in group)
                                  for group in (true_pos, false_pos, false_neg)))
        for kind in sorted(types)
    }
    return {
        "demo": truth.get("demo"),
        "metric_checks": checks,
        "metric_accuracy": round(1 - len(mismatches) / checks, 4) if checks else None,
        "mismatches": mismatches,
        "utility_checks": utility_checks,
        "utility_accuracy": _ratio(utility_checks - len(utility_mismatches), utility_checks),
        "utility_mismatches": utility_mismatches,
        "highlight_precision": scores["precision"],
        "highlight_recall": scores["recall"],
        "highlight_by_type": by_type,
        "missed_highlights": sorted(false_neg),
        "extra_highlights": sorted(false_pos),
    }


def run_dir(directory: str | Path) -> dict:
    """Every <name>.truth.json in `directory` is compared against <name> (a .dem)."""
    from .pipeline import run

    directory = Path(directory)
    reports = []
    for truth_file in sorted(directory.glob("*.truth.json")):
        truth = json.loads(truth_file.read_text(encoding="utf-8"))
        demo = directory / truth.get("demo", truth_file.name.replace(".truth.json", ""))
        result = run(demo)
        report = compare(result, truth)
        report["demo"] = demo.name
        report["provenance"] = {key: result["provenance"][key]
                                for key in ("sha256", "parser_version", "demoparser2_version")}
        reports.append(report)
    accs = [r["metric_accuracy"] for r in reports if r["metric_accuracy"] is not None]
    return {
        "demos": len(reports),
        "mean_metric_accuracy": round(sum(accs) / len(accs), 4) if accs else None,
        "highlight_micro": _highlight_scores(*(
            sum(scores[key] for report in reports for scores in report["highlight_by_type"].values())
            for key in ("tp", "fp", "fn")
        )),
        "reports": reports,
    }
