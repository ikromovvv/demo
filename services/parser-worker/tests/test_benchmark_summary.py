import hashlib
import json

import pytest

from demolens_parser import pipeline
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
    assert result["highlight_micro"] == {"tp": 1, "fp": 1, "fn": 0, "precision": .5, "recall": 1.0}
    assert result["by_source"]["premier"]["metric_accuracy"] == .75
    assert result["by_source"]["faceit"]["highlight_micro"]["recall"] is None
    assert result["parser_versions"] == [{"parser": "0.1.1", "demoparser2": "0.42.2"}]

    assert main(["benchmark", str(tmp_path)]) == 0
    legacy = json.loads(capsys.readouterr().out)
    assert legacy["mean_metric_accuracy"] == .875
    assert PLAYER in json.dumps(legacy)
    assert legacy["reports"]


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
