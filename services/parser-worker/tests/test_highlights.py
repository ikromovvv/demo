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
    r = compare(result, truth)
    assert r["metric_checks"] == 4
    assert r["mismatches"] == [{"player": "b5", "metric": "kills", "expected": 3, "got": 4}]
    assert r["highlight_precision"] == 1.0 and r["highlight_recall"] == 0.5
