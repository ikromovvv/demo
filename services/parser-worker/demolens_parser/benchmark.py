"""Phase 0 accuracy benchmark (spec §5.4, §5.5, §13).

Ground-truth file format (one per demo, human-reviewed, e.g. from the in-game scoreboard):
{
  "demo": "match1.dem",
  "players": {"7656119...": {"kills": 21, "deaths": 15, "assists": 4, "adr": 88.2}},
  "reviewed_highlight_types": ["ace", "wallbang"],
  "highlight_scope": {"players": ["7656119..."], "rounds": [7]},
  "highlights": [{"type": "ace", "round": 7, "player": "7656119..."}],
  "utility": {"7656119...": {"team_blinded": 1, "team_blind_s": 0.8, "self_blinded": 2}}
}
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

FLOAT_METRICS = {"adr": 2.0, "hs_pct": 1.0, "kast_pct": 2.0}  # tolerance
EVENT_TYPES = {"wallbang", "noscope"}


def _ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def _highlight_scores(tp, fp, fn):
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn)}


def _highlight_scope(truth):
    """Validate optional round-review coverage before resolving roster aliases."""
    if "highlight_scope" not in truth:
        return None
    scope = truth["highlight_scope"]
    if not isinstance(scope, dict) or set(scope) != {"players", "rounds"}:
        raise ValueError("Invalid highlight scope. Supply players and rounds.")
    players, rounds = scope["players"], scope["rounds"]
    if (not isinstance(players, list) or not players
            or any(type(identity) is not str or not identity.strip() for identity in players)
            or not isinstance(rounds, list) or not rounds
            or any(type(number) is not int or number < 1 for number in rounds)):
        raise ValueError("Invalid highlight scope players or rounds.")
    if len(set(players)) != len(players) or len(set(rounds)) != len(rounds):
        raise ValueError("Duplicate highlight scope player or round.")
    return players, set(rounds)


def _highlight_scope_counts(reports):
    counts = [row["highlight_scoped_player_rounds"] for row in reports if "highlight_scoped_player_rounds" in row]
    return {"highlight_scoped_demos": len(counts), "highlight_scoped_player_rounds": sum(counts)} if counts else {}


def _valid_tick(tick):
    return type(tick) is int and tick >= 0


def _event_labels(truth):
    reviewed = truth.get("reviewed_highlight_event_types", [])
    if not isinstance(reviewed, list) or any(
        type(kind) is not str or kind not in EVENT_TYPES for kind in reviewed
    ):
        raise ValueError("Invalid reviewed highlight event types.")
    if len(set(reviewed)) != len(reviewed):
        raise ValueError("Duplicate reviewed highlight event type.")
    events = truth.get("highlight_events", [])
    if not isinstance(events, list):
        raise ValueError("Invalid highlight events.")
    seen = set()
    for label in events:
        if not isinstance(label, dict) or set(label) - {"count"} != {"type", "round", "player", "tick"}:
            raise ValueError("Invalid highlight event label.")
        kind, rnd, identity, tick = (label[k] for k in ("type", "round", "player", "tick"))
        count = label.get("count", 1)
        if (kind not in reviewed or type(rnd) is not int or rnd < 1
                or type(identity) is not str or not identity.strip()
                or not _valid_tick(tick) or type(count) is not int or not 1 <= count <= 2**53 - 1):
            raise ValueError("Invalid highlight event label.")
        key = (kind, rnd, identity, tick)
        if key in seen:
            raise ValueError("Duplicate highlight event label. Use count for events sharing one tick.")
        seen.add(key)
    return reviewed, events


def _compare_events(highlights, truth, lookup):
    reviewed, events = _event_labels(truth)
    if not reviewed:
        return {}
    expected = {kind: Counter() for kind in reviewed}
    detected = {kind: Counter() for kind in reviewed}
    unverifiable = Counter()
    for label in events:
        player = lookup(label["player"])
        if player is None:
            raise ValueError("Unknown or ambiguous highlight event player. Supply a roster Steam ID.")
        labels = expected[label["type"]]
        key = (label["round"], player["steamid"], label["tick"])
        if key in labels:
            raise ValueError("Duplicate highlight event label for the same player, round, type and tick.")
        labels[key] = label.get("count", 1)
    for event in highlights:
        kind = event["type"]
        if kind not in detected:
            continue
        evidence = event.get("evidence_ticks")
        if not isinstance(evidence, list) or len(evidence) != 1 or not _valid_tick(evidence[0]):
            unverifiable[kind] += 1
            continue
        detected[kind][(event["round"], event["player"], evidence[0])] += 1

    scores = {}
    missed = {}
    extra = {}
    for kind in sorted(reviewed):
        want, got = expected[kind], detected[kind]
        absent, unexpected = want - got, got - want
        scores[kind] = _highlight_scores(
            sum((got & want).values()),
            sum(unexpected.values()) + unverifiable[kind],
            sum(absent.values()),
        )
        missed[kind] = [(*key, count) for key, count in sorted(absent.items())]
        extra[kind] = [(*key, count) for key, count in sorted(unexpected.items())]
    return {
        "highlight_event_by_type": scores,
        "missed_highlight_events": missed,
        "extra_highlight_events": extra,
        "unverifiable_highlight_events": dict(unverifiable),
    }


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

    scope = _highlight_scope(truth)
    scoped_players, scoped_rounds = set(), set()
    if scope is not None:
        identities, scoped_rounds = scope
        for identity in identities:
            player = lookup(identity)
            if player is None:
                raise ValueError("Unknown or ambiguous highlight scope player. Supply a roster Steam ID.")
            if player["steamid"] in scoped_players:
                raise ValueError("Duplicate highlight scope player across roster aliases.")
            scoped_players.add(player["steamid"])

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
        if scope is not None and (type(key[1]) is not int or key[1] not in scoped_rounds or key[2] not in scoped_players):
            raise ValueError("Highlight label is outside the reviewed player and round scope.")
        if reject_duplicate_labels and key in want_hl:
            raise ValueError("Duplicate highlight label for the same player, round and type.")
        want_hl.add(key)
    positive_types = {t for t, _, _ in want_hl}
    types = set(truth.get("reviewed_highlight_types", positive_types))
    if not positive_types <= types:
        raise ValueError("All labeled highlights must be in reviewed_highlight_types")
    got_hl = {
        (h["type"], h["round"], h["player"]) for h in result["highlights"]
        if h["type"] in types and (scope is None or (h["round"] in scoped_rounds and h["player"] in scoped_players))
    }
    true_pos, false_pos, false_neg = want_hl & got_hl, got_hl - want_hl, want_hl - got_hl
    scores = _highlight_scores(len(true_pos), len(false_pos), len(false_neg))
    by_type = {
        kind: _highlight_scores(*(sum(key[0] == kind for key in group)
                                  for group in (true_pos, false_pos, false_neg)))
        for kind in sorted(types)
    }
    report = {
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
        **_compare_events(result["highlights"], truth, lookup),
    }
    if scope is not None and types:
        report["highlight_scoped_player_rounds"] = len(scoped_rounds) * len(scoped_players)
    return report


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
        **_highlight_scope_counts(reports),
        "reports": reports,
    }
