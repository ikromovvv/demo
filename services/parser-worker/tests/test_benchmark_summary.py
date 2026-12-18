import hashlib
import json

import pytest

from demolens_parser import pipeline
from demolens_parser.benchmark import compare
from demolens_parser.benchmark_summary import run_summary
from demolens_parser.cli import main

PLAYER = "76561198000000001"
SECRET_LABEL = "local-private-name"


def fixture(directory, name, **overrides):
    demo = directory / f"{name}.dem"
    demo.write_bytes(name.encode())
    truth = {
        "demo": demo.name,
        "expected_sha256": hashlib.sha256(demo.read_bytes()).hexdigest(),
        "source": "faceit",
        "players": {PLAYER: {"kills": 3}},
        **overrides,
    }
    path = directory / f"{name}.truth.json"
    path.write_text(json.dumps(truth), encoding="utf-8")
    return demo, path


def parsed(path):
    return {
        "players": [{"steamid": PLAYER, "name": SECRET_LABEL, "kills": 3, "deaths": 2, "assists": 1, "adr": 70}],
        "highlights": [{"type": "ace", "round": 1, "player": PLAYER}],
        "provenance": {
            "sha256": pipeline.sha256_file(path),
            "parser_version": "0.1.1",
            "demoparser2_version": "0.42.2",
        },
    }


def test_summary_pools_counts_and_preserves_legacy_command(tmp_path, monkeypatch, capsys):
    fixture(tmp_path, SECRET_LABEL, reviewed_highlight_types=["ace"])
    fixture(
        tmp_path, "second", source="premier",
        players={PLAYER: {"kills": 3, "deaths": 2, "assists": 1, "adr": 90}},
        reviewed_highlight_types=["ace"],
        highlights=[{"type": "ace", "round": 1, "player": PLAYER}],
    )
    monkeypatch.setattr(pipeline, "run", parsed)
    assert main(["benchmark", str(tmp_path), "--summary"]) == 0
    public = capsys.readouterr()
    assert not public.err
    assert all(value not in public.out for value in (SECRET_LABEL, PLAYER, str(tmp_path), ".dem"))
    result = json.loads(public.out)
    assert (result["demos"], result["metric_checks"], result["metric_matches"], result["metric_accuracy"]) == (2, 5, 4, .8)
    assert result["utility_accuracy"] is None
    assert "highlight_event_by_type" not in result
    assert "highlight_scoped_demos" not in result
    assert "highlight_scoped_player_rounds" not in result
    assert result["highlight_micro"] == {"tp": 1, "fp": 1, "fn": 0, "precision": .5, "recall": 1.0}
    assert result["by_source"]["premier"]["metric_accuracy"] == .75
    assert result["by_source"]["faceit"]["highlight_micro"]["recall"] is None
    assert result["parser_versions"] == [{"parser": "0.1.1", "demoparser2": "0.42.2"}]

    assert main(["benchmark", str(tmp_path)]) == 0
    legacy = json.loads(capsys.readouterr().out)
    assert legacy["mean_metric_accuracy"] == .875
    assert PLAYER in json.dumps(legacy)
    assert legacy["reports"]
    assert all("highlight_event_by_type" not in row for row in legacy["reports"])
    assert "highlight_scoped_demos" not in legacy


def test_round_scope_reports_only_the_reviewed_player_round_pairs(tmp_path, monkeypatch, capsys):
    teammate = "76561198000000002"
    other = "76561198000000003"
    scoped, _ = fixture(
        tmp_path, SECRET_LABEL, reviewed_highlight_types=["ace"],
        highlight_scope={"players": [SECRET_LABEL.upper(), teammate], "rounds": [1, 3]},
        highlights=[{"type": "ace", "round": 1, "player": sid} for sid in (PLAYER, teammate)],
        reviewed_highlight_event_types=["wallbang"],
        highlight_events=[{"type": "wallbang", "round": 2, "player": other, "tick": 12345}],
    )
    fixture(tmp_path, "other", source="premier", reviewed_highlight_types=["ace"])

    def highlights(path):
        result = parsed(path)
        if path == scoped:
            result["players"] += [{"steamid": teammate, "name": "teammate"}, {"steamid": other, "name": "other"}]
            result["highlights"] += [
                {"type": "ace", "round": 3, "player": teammate},
                {"type": "ace", "round": 2, "player": PLAYER},
                {"type": "ace", "round": 3, "player": other},
                {"type": "wallbang", "round": 2, "player": other, "evidence_ticks": [12345]},
            ]
        return result

    monkeypatch.setattr(pipeline, "run", highlights)
    assert main(["benchmark", str(tmp_path), "--summary"]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert all(value not in output.out for value in (SECRET_LABEL, PLAYER, teammate, other, str(tmp_path), "12345"))
    summary = json.loads(output.out)
    assert summary["highlight_scoped_demos"] == 1
    assert summary["highlight_scoped_player_rounds"] == 4
    assert summary["highlight_micro"] == {"tp": 1, "fp": 2, "fn": 1, "precision": .3333, "recall": .5}
    assert summary["by_source"]["faceit"]["highlight_scoped_player_rounds"] == 4
    assert "highlight_scoped_demos" not in summary["by_source"]["premier"]
    assert summary["highlight_event_by_type"]["wallbang"]["tp"] == 1

    assert main(["benchmark", str(tmp_path)]) == 0
    legacy = json.loads(capsys.readouterr().out)
    report = next(r for r in legacy["reports"] if r["demo"] == scoped.name)
    assert legacy["highlight_scoped_demos"] == 1
    assert report["highlight_scoped_player_rounds"] == 4
    assert report["missed_highlights"] == [["ace", 1, teammate]]
    assert report["extra_highlights"] == [["ace", 3, teammate]]


@pytest.mark.parametrize("scope", [
    None, [], {}, {"players": [PLAYER]}, {"players": [PLAYER], "rounds": [1], "unknown": True},
    {"players": [], "rounds": [1]}, {"players": PLAYER, "rounds": [1]},
    {"players": [" "], "rounds": [1]}, {"players": [1], "rounds": [1]},
    {"players": [PLAYER, PLAYER], "rounds": [1]},
    {"players": [PLAYER], "rounds": []}, {"players": [PLAYER], "rounds": 1},
    {"players": [PLAYER], "rounds": [0]}, {"players": [PLAYER], "rounds": [True]},
    {"players": [PLAYER], "rounds": [1.0]}, {"players": [PLAYER], "rounds": [1, 1]},
])
def test_summary_rejects_malformed_scope_before_parsing(tmp_path, monkeypatch, scope):
    fixture(tmp_path, "review", highlight_scope=scope, reviewed_highlight_types=["ace"])
    monkeypatch.setattr(pipeline, "run", lambda _: pytest.fail("Invalid scope reached parser"))
    with pytest.raises(ValueError, match="highlight scope"):
        run_summary(tmp_path)


@pytest.mark.parametrize("identities,message", [
    (["unknown"], "Unknown or ambiguous highlight scope player"),
    ([SECRET_LABEL], "Unknown or ambiguous highlight scope player"),
    ([PLAYER, "unique"], "Duplicate highlight scope player"),
])
def test_comparator_rejects_unknown_ambiguous_and_aliased_scope_players(identities, message):
    result = {
        "players": [
            {"steamid": PLAYER, "name": "unique"},
            {"steamid": "second", "name": SECRET_LABEL},
            {"steamid": "third", "name": SECRET_LABEL.upper()},
        ],
        "highlights": [],
    }
    with pytest.raises(ValueError, match=message):
        compare(result, {"highlight_scope": {"players": identities, "rounds": [1]}})


@pytest.mark.parametrize("identity,round_number", [(PLAYER, 2), (PLAYER, True), ("second", 1)])
def test_comparator_rejects_round_labels_outside_scope(identity, round_number):
    result = {"players": [{"steamid": PLAYER, "name": "first"}, {"steamid": "second", "name": "second"}],
              "highlights": []}
    truth = {
        "highlight_scope": {"players": [PLAYER], "rounds": [1]},
        "highlights": [{"type": "ace", "round": round_number, "player": identity}],
    }
    with pytest.raises(ValueError, match="Highlight label is outside"):
        compare(result, truth)


@pytest.mark.parametrize("invalid", [
    {"demo": "../outside.dem"},
    {"demo": r"C:\outside.dem"},
    {"demo": r"..\outside.dem"},
    {"demo": "a.dem:ads.dem"},
    {"expected_sha256": "0" * 64},
    {"expected_sha256": False},
    {"source": SECRET_LABEL},
    {"players": {}},
    {"players": {PLAYER: {"kills": float("nan")}}},
    {"players": {PLAYER: {"kills": True}}},
    {"players": {PLAYER: {"kills": 3.5}}},
    {"players": {PLAYER: {"kilss": 3}}},
    {"reviewed_highlight_types": ["ace", "ace"]},
    {"reviewed_highlight_types": ["ace"], "highlights": [{"type": "ace", "round": False, "player": PLAYER}]},
])
def test_invalid_truth_never_reaches_parser(tmp_path, monkeypatch, capsys, invalid):
    fixture(tmp_path, SECRET_LABEL, **invalid)
    monkeypatch.setattr(pipeline, "run", lambda _: pytest.fail("Invalid corpus reached parser"))
    assert main(["benchmark", str(tmp_path), "--summary"]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert SECRET_LABEL not in output.err
    assert str(tmp_path) not in output.err


def test_duplicate_and_empty_dataset_are_rejected_before_parse(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "run", lambda _: pytest.fail("Invalid corpus reached parser"))
    with pytest.raises(ValueError, match="No truth files"):
        run_summary(tmp_path)
    _, truth = fixture(tmp_path, "original")
    (tmp_path / "copy.truth.json").write_bytes(truth.read_bytes())
    with pytest.raises(ValueError, match="Duplicate demo digest"):
        run_summary(tmp_path)


@pytest.mark.parametrize("use_truth_symlink", [True, False])
def test_symlinks_are_rejected(tmp_path, monkeypatch, use_truth_symlink):
    demo, truth = fixture(tmp_path, "input")
    path = truth if use_truth_symlink else demo
    target = path.with_suffix(".bin")
    path.rename(target)
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("Symbolic links are unavailable")
    monkeypatch.setattr(pipeline, "run", lambda _: pytest.fail("Invalid corpus reached parser"))
    with pytest.raises(ValueError, match="Expected a"):
        run_summary(tmp_path)


@pytest.mark.parametrize("key,value", [("sha256", "0" * 64), ("parser_version", SECRET_LABEL)])
def test_parser_provenance_mismatch_and_private_version_label(tmp_path, monkeypatch, key, value):
    fixture(tmp_path, "demo")

    def invalid_provenance(path):
        result = parsed(path)
        result["provenance"][key] = value
        return result

    monkeypatch.setattr(pipeline, "run", invalid_provenance)
    with pytest.raises(ValueError, match="changed|version label"):
        run_summary(tmp_path)


def test_replaced_demo_is_detected_between_validation_and_parse(tmp_path, monkeypatch):
    first, _ = fixture(tmp_path, "first")
    second, _ = fixture(tmp_path, "second")

    def replace_second(path):
        assert path == first
        replacement = tmp_path / "replacement.dem"

        # Identical bytes still represent a different file.
        replacement.write_bytes(second.read_bytes())
        replacement.replace(second)
        return parsed(path)

    monkeypatch.setattr(pipeline, "run", replace_second)
    with pytest.raises(ValueError, match="changed before parsing"):
        run_summary(tmp_path)


def test_changed_demo_is_detected_during_parse(tmp_path, monkeypatch):
    fixture(tmp_path, "sample")

    def mutate(path):
        result = parsed(path)
        path.write_bytes(path.read_bytes() + b"changed")
        return result

    monkeypatch.setattr(pipeline, "run", mutate)
    with pytest.raises(ValueError, match="changed during parsing"):
        run_summary(tmp_path)


def test_missing_parser_metric_is_not_counted_as_a_match(tmp_path, monkeypatch):
    fixture(tmp_path, "sample", players={PLAYER: {"kills": 3, "deaths": 2}})

    def missing_stat(path):
        result = parsed(path)
        result["players"][0].pop("kills")
        return result

    monkeypatch.setattr(pipeline, "run", missing_stat)
    result = run_summary(tmp_path)
    assert (result["metric_checks"], result["metric_matches"], result["metric_accuracy"]) == (2, 1, .5)


@pytest.mark.parametrize("labels,group", [
    ({"players": {PLAYER: {"kills": 3}, SECRET_LABEL.upper(): {"kills": 3}}}, "player"),
    ({"utility": {PLAYER: {"enemies_blinded": 1}, SECRET_LABEL: {"enemies_blinded": 2}}}, "utility"),
    ({
        "reviewed_highlight_types": ["ace"],
        "highlights": [{"type": "ace", "round": 1, "player": alias}
                       for alias in (PLAYER, SECRET_LABEL)],
    }, "highlight"),
])
def test_summary_rejects_duplicate_labels_across_player_aliases(tmp_path, monkeypatch, labels, group):
    fixture(tmp_path, "demo", **labels)
    monkeypatch.setattr(pipeline, "run", parsed)
    with pytest.raises(ValueError, match=f"Duplicate {group} label"):
        run_summary(tmp_path)


def test_distinct_metrics_can_use_different_aliases_for_one_player(tmp_path, monkeypatch):
    fixture(tmp_path, "demo", players={PLAYER: {"kills": 3}, SECRET_LABEL: {"deaths": 2}})
    monkeypatch.setattr(pipeline, "run", parsed)
    result = run_summary(tmp_path)
    assert (result["metric_checks"], result["metric_matches"]) == (2, 2)


def test_private_exception_details_do_not_reach_cli_output(tmp_path, monkeypatch, capsys):
    fixture(tmp_path, SECRET_LABEL)

    def error(path):
        raise RuntimeError(f"parser failed at {path} for {PLAYER}")

    monkeypatch.setattr(pipeline, "run", error)
    assert main(["benchmark", str(tmp_path), "--summary"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "Benchmark summary failed. Check the truth files and local demos.\n"


FIRST_TICK = 518042
SECOND_TICK = 518077
NOSCOPE_TICK = 621837


def event_label(tick=FIRST_TICK, **overrides):
    return {"type": "wallbang", "round": 1, "player": PLAYER, "tick": tick, **overrides}


def detection(*ticks, kind="wallbang"):
    return {"type": kind, "round": 1, "player": PLAYER, "evidence_ticks": list(ticks)}


def test_event_summary_pools_reviewed_types_by_source(tmp_path, monkeypatch, capsys):
    first, _ = fixture(
        tmp_path, SECRET_LABEL, players={},
        reviewed_highlight_event_types=["wallbang"], highlight_events=[event_label(), event_label(SECOND_TICK)],
        reviewed_highlight_types=["wallbang"],
        highlights=[{"type": "wallbang", "round": 1, "player": PLAYER}],
    )
    zero, _ = fixture(tmp_path, "zero", players={}, reviewed_highlight_event_types=["wallbang"])
    premier, _ = fixture(
        tmp_path, "premier", source="premier", reviewed_highlight_event_types=["noscope", "wallbang"],
        highlight_events=[event_label(NOSCOPE_TICK, type="noscope", player=SECRET_LABEL)],
    )
    fixture(tmp_path, "unreviewed")

    def with_events(path):
        result = parsed(path)
        result["highlights"] = {
            first: [detection(FIRST_TICK), detection(SECOND_TICK + 1)],
            zero: [detection(FIRST_TICK)],
            premier: [detection(NOSCOPE_TICK, kind="noscope")],
        }.get(path, [detection(FIRST_TICK), detection(FIRST_TICK, kind="noscope")])
        return result

    monkeypatch.setattr(pipeline, "run", with_events)
    assert main(["benchmark", str(tmp_path), "--summary"]) == 0
    output = capsys.readouterr()
    assert not output.err
    for value in (SECRET_LABEL, PLAYER, str(tmp_path), ".dem", str(FIRST_TICK), str(SECOND_TICK), str(NOSCOPE_TICK)):
        assert value not in output.out
    summary = json.loads(output.out)
    assert summary["highlight_event_by_type"] == {
        "wallbang": {"tp": 1, "fp": 2, "fn": 1, "precision": .3333, "recall": .5, "reviewed_demos": 3},
        "noscope": {"tp": 1, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "reviewed_demos": 1},
    }
    assert summary["by_source"]["faceit"]["highlight_event_by_type"]["wallbang"]["reviewed_demos"] == 2
    assert summary["by_source"]["premier"]["highlight_event_by_type"]["wallbang"] == {
        "tp": 0, "fp": 0, "fn": 0, "precision": None, "recall": None, "reviewed_demos": 1,
    }
    assert summary["highlight_micro"] == {"tp": 1, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0}
    assert main(["benchmark", str(tmp_path)]) == 0
    private = next(row for row in json.loads(capsys.readouterr().out)["reports"] if row["demo"] == first.name)
    assert private["missed_highlight_events"] == {"wallbang": [[1, PLAYER, SECOND_TICK, 1]]}
    assert private["extra_highlight_events"] == {"wallbang": [[1, PLAYER, SECOND_TICK + 1, 1]]}


def test_event_matching_counts_same_tick_and_unverifiable_predictions(tmp_path, monkeypatch):
    fixture(tmp_path, "demo", reviewed_highlight_event_types=["wallbang"],
            highlight_events=[event_label(count=2), event_label(SECOND_TICK)])

    def with_events(path):
        result = parsed(path)
        missing = detection()
        del missing["evidence_ticks"]
        result["highlights"] = [
            detection(FIRST_TICK), detection(FIRST_TICK),
            detection(SECOND_TICK, SECOND_TICK), detection(True), detection(), missing,
        ]
        return result

    monkeypatch.setattr(pipeline, "run", with_events)
    assert run_summary(tmp_path)["highlight_event_by_type"]["wallbang"] == {
        "tp": 2, "fp": 4, "fn": 1, "precision": .3333, "recall": .6667, "reviewed_demos": 1,
    }


def test_event_matching_preserves_distinct_kills_and_counts_duplicate_detections(tmp_path, monkeypatch):
    fixture(tmp_path, "demo", reviewed_highlight_event_types=["wallbang"],
            highlight_events=[event_label(), event_label(SECOND_TICK)])

    def with_events(path):
        result = parsed(path)
        result["highlights"] = [detection(FIRST_TICK), detection(FIRST_TICK), detection(SECOND_TICK)]
        return result

    monkeypatch.setattr(pipeline, "run", with_events)
    assert run_summary(tmp_path)["highlight_event_by_type"]["wallbang"] == {
        "tp": 2, "fp": 1, "fn": 0, "precision": .6667, "recall": 1.0, "reviewed_demos": 1,
    }


@pytest.mark.parametrize("overrides", [
    {"reviewed_highlight_event_types": ["ace"]},
    {"reviewed_highlight_event_types": ["wallbang", "wallbang"]},
    {"reviewed_highlight_event_types": []},
    {"highlight_events": [event_label(tick=-1)]},
    {"highlight_events": [event_label(tick=True)]},
    {"highlight_events": [event_label(count=0)]},
    {"highlight_events": [event_label(count=1.0)]},
    {"highlight_events": [event_label(), event_label()]},
])
def test_invalid_event_truth_never_reaches_parser(tmp_path, monkeypatch, overrides):
    truth = {"reviewed_highlight_event_types": ["wallbang"], "highlight_events": [event_label()]}
    fixture(tmp_path, "demo", **(truth | overrides))
    monkeypatch.setattr(pipeline, "run", lambda _: pytest.fail("Invalid event truth reached parser"))
    with pytest.raises(ValueError, match="highlight event"):
        run_summary(tmp_path)


def test_summary_rejects_duplicate_event_labels_across_aliases(tmp_path, monkeypatch):
    fixture(
        tmp_path, "demo", reviewed_highlight_event_types=["wallbang"],
        highlight_events=[event_label(), event_label(player=SECRET_LABEL.upper(), count=2)],
    )
    monkeypatch.setattr(pipeline, "run", parsed)
    with pytest.raises(ValueError, match="Duplicate highlight event label"):
        run_summary(tmp_path)
