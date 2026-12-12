"""Phase 0 accuracy benchmark (spec §5.4, §5.5, §13).

Ground-truth file format (one per demo, human-reviewed, e.g. from the in-game scoreboard):
{
  "demo": "match1.dem",
  "players": {"7656119...": {"kills": 21, "deaths": 15, "assists": 4, "adr": 88.2}},
  "highlights": [{"type": "ace", "round": 7, "player": "7656119..."}]
}
"""
from __future__ import annotations

import json
from pathlib import Path

COUNT_METRICS = ("kills", "deaths", "assists", "headshot_kills")
FLOAT_METRICS = {"adr": 2.0, "hs_pct": 1.0, "kast_pct": 2.0}  # tolerance


def compare(result: dict, truth: dict) -> dict:
    by_sid = {p["steamid"]: p for p in result["players"]}
    by_name = {p["name"].lower(): p for p in result["players"]}  # FACEIT scoreboards list nicknames
    checks, mismatches = 0, []
    for sid, expected in truth.get("players", {}).items():
        got = by_sid.get(sid) or by_name.get(sid.lower())
        for metric, want in expected.items():
            if metric.startswith("multi_"):  # e.g. multi_3k -> multi_kills["3k"]
                checks += 1
                have = None if got is None else got["multi_kills"].get(metric[6:])
                if have != want:
                    mismatches.append({"player": sid, "metric": metric, "expected": want, "got": have})
                continue
            checks += 1
            have = None if got is None else got.get(metric)
            tol = FLOAT_METRICS.get(metric, 0)
            ok = have is not None and abs(float(have) - float(want)) <= tol
            if not ok:
                mismatches.append({"player": sid, "metric": metric, "expected": want, "got": have})

    want_hl = {(h["type"], h["round"], h["player"]) for h in truth.get("highlights", [])}
    types = {t for t, _, _ in want_hl}
    got_hl = {(h["type"], h["round"], h["player"]) for h in result["highlights"] if h["type"] in types}
    tp = len(want_hl & got_hl)
    precision = tp / len(got_hl) if got_hl else None
    recall = tp / len(want_hl) if want_hl else None
    return {
        "demo": truth.get("demo"),
        "metric_checks": checks,
        "metric_accuracy": round(1 - len(mismatches) / checks, 4) if checks else None,
        "mismatches": mismatches,
        "highlight_precision": None if precision is None else round(precision, 4),
        "highlight_recall": None if recall is None else round(recall, 4),
        "missed_highlights": sorted(want_hl - got_hl),
        "extra_highlights": sorted(got_hl - want_hl),
    }


def run_dir(directory: str | Path) -> dict:
    """Every <name>.truth.json in `directory` is compared against <name> (a .dem)."""
    from .pipeline import run

    directory = Path(directory)
    reports = []
    for truth_file in sorted(directory.glob("*.truth.json")):
        truth = json.loads(truth_file.read_text(encoding="utf-8"))
        demo = directory / truth.get("demo", truth_file.name.replace(".truth.json", ""))
        reports.append(compare(run(demo), truth))
    accs = [r["metric_accuracy"] for r in reports if r["metric_accuracy"] is not None]
    return {
        "demos": len(reports),
        "mean_metric_accuracy": round(sum(accs) / len(accs), 4) if accs else None,
        "reports": reports,
    }
