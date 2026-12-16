from demolens_parser.benchmark import compare
from demolens_parser.highlights import detect_highlights
from demolens_parser.pipeline import analyze


def kinds(match):
    return {(h.type, h.round, h.player) for h in detect_highlights(match)}


def test_expected_highlights(match):
    got = kinds(match)
    expected = {
        ("ace", 1, "a1"),
        ("entry_frag", 1, "a1"),
        ("round_winner", 1, "a1"),
        ("4k", 2, "b5"),
        ("clutch", 2, "b5"),
        ("wallbang", 2, "b5"),
        ("noscope", 2, "b5"),
        ("entry_frag", 2, "b1"),
        ("round_winner", 2, "b5"),
    }
    assert expected <= got
    assert ("clutch", 1, "b5") not in got  # lost clutch is not a highlight


def test_highlights_carry_evidence(match):
    for h in detect_highlights(match):
        assert h.evidence_ticks, h
        assert h.start_tick <= min(h.evidence_ticks) <= max(h.evidence_ticks) <= h.end_tick


def test_benchmark_compare(match):
    result = analyze(match)
    truth = {
        "demo": "synthetic",
        "players": {"a1": {"kills": 5, "deaths": 1, "adr": 250.0}, "b5": {"kills": 3}},
        "highlights": [{"type": "ace", "round": 1, "player": "a1"}, {"type": "ace", "round": 2, "player": "b5"}],
    }
    next(p for p in result["players"] if p["steamid"] == "a1")["name"] = "Captain"
    truth["highlights"][0]["player"] = "captain"
    r = compare(result, truth)
    assert r["metric_checks"] == 4
    assert r["mismatches"] == [{"player": "b5", "metric": "kills", "expected": 3, "got": 4}]
    assert r["highlight_precision"] == 1.0 and r["highlight_recall"] == 0.5


def test_exit_frags_do_not_change_live_highlight_classification(match):
    from dataclasses import replace

    match.kills[4] = replace(match.kills[4], tick=match.rounds[0].end_tick + 5)
    got = kinds(match)
    assert ("4k", 1, "a1") in got
    assert ("ace", 1, "a1") not in got
    assert ("round_winner", 1, "a1") not in got


def test_ace_requires_five_distinct_roster_opponents(match):
    from dataclasses import replace

    match.kills[4] = replace(match.kills[4], victim="unknown:1500")
    assert ("ace", 1, "a1") not in kinds(match)


def test_benchmark_reports_negative_categories_utility_and_ambiguous_names(match):
    result = analyze(match)
    result["players"][0]["name"] = result["players"][1]["name"] = "Duplicate"
    result["positions"] = {"utility": {"a1": {"team_blinded": 2, "team_blind_s": 1.2}}}
    report = compare(result, {
        "players": {"duplicate": {"kills": 5}, "a1": {"kills": 5}},
        "utility": {"a1": {"team_blinded": 2, "team_blind_s": 1.3}},
        "reviewed_highlight_types": ["ace", "wallbang", "noscope", "multi_kill"],
        "highlights": [{"type": "ace", "round": 1, "player": "a1"}],
    })
    assert report["metric_accuracy"] == 0.5
    assert report["mismatches"][0]["got"] is None
    assert report["utility_accuracy"] == 0.5
    assert report["utility_mismatches"][0]["metric"] == "team_blind_s"
    assert report["highlight_precision"] == 0.3333
    assert report["highlight_recall"] == 1.0
    assert report["highlight_by_type"]["wallbang"] == {"tp": 0, "fp": 1, "fn": 0, "precision": 0.0, "recall": None}
    assert report["highlight_by_type"]["multi_kill"]["precision"] is None


def test_benchmark_empty_directory_cannot_claim_measured_accuracy(tmp_path):
    from demolens_parser.benchmark import run_dir

    report = run_dir(tmp_path)
    assert report["demos"] == 0
    assert report["mean_metric_accuracy"] is None
    assert report["highlight_micro"]["precision"] is None
    assert report["highlight_micro"]["recall"] is None


def test_benchmark_aggregates_labeled_demos_and_records_provenance(tmp_path, monkeypatch, match):
    import json

    from demolens_parser import pipeline
    from demolens_parser.benchmark import run_dir

    result = analyze(match)
    result["provenance"] = {"sha256": "benchmark-fixture", "parser_version": "0.1.1", "demoparser2_version": "fixture"}
    parsed = []

    def parse(demo):
        parsed.append(demo.name)
        return result

    monkeypatch.setattr(pipeline, "run", parse)
    (tmp_path / "first.dem.truth.json").write_text(json.dumps({
        "reviewed_highlight_types": ["ace"],
        "highlights": [{"type": "ace", "round": 1, "player": "a1"}],
    }), encoding="utf-8")
    (tmp_path / "other.truth.json").write_text(json.dumps({
        "demo": "second.dem", "reviewed_highlight_types": ["wallbang"],
    }), encoding="utf-8")

    report = run_dir(tmp_path)
    assert parsed == ["first.dem", "second.dem"]
    assert report["highlight_micro"] == {"tp": 1, "fp": 1, "fn": 0, "precision": 0.5, "recall": 1.0}
    assert report["reports"][0]["provenance"]["sha256"] == "benchmark-fixture"
