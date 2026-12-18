import json
import os
import stat
import subprocess
import sys

import pytest

from demolens_parser import cli, pipeline


def test_local_summary_keeps_only_explicit_fields_and_private_mode(monkeypatch, tmp_path, capsys):
    demo = tmp_path / "private-match.dem"
    demo.write_bytes(b"PBDEMS2\0fake demo payload")
    output = tmp_path / "summary.json"
    output.write_text("previous summary", encoding="utf-8")
    expected = {
        "schema_version": "1",
        "sha256": pipeline.sha256_file(demo),
        "file_size": demo.stat().st_size,
        "parser_version": "0.1.1",
        "rounds": 2,
        "highlights": 1,
    }

    def parse(path):
        assert path == demo
        return {
            "schema_version": "1",
            "provenance": {
                "sha256": expected["sha256"],
                "file_size": expected["file_size"],
                "parser_version": expected["parser_version"],
                "file_name": demo.name,
                "source": "manual_upload",
            },
            "rounds": [{"number": 1, "players": ["secret-player"]}, {"number": 2}],
            "highlights": [{"steamid": "76561198000000000"}],
            "positions": {"private": [1, 2, 3]},
        }

    monkeypatch.setattr(pipeline, "run", parse)
    assert cli.main(["parse-local", str(demo), "--out", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == expected
    assert capsys.readouterr() == ("", "")
    if os.name != "nt":
        assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_failed_output_replace_preserves_existing_summary(monkeypatch, tmp_path, capsys):
    demo = tmp_path / "private-match.dem"
    demo.touch()
    output = tmp_path / "summary.json"
    output.write_text("previous summary", encoding="utf-8")
    monkeypatch.setattr(pipeline, "run", lambda _path: {
        "schema_version": "1",
        "provenance": {"sha256": "a" * 64, "file_size": 0, "parser_version": "0.1.1"},
        "rounds": [],
        "highlights": [],
    })

    def fail_replace(source, destination):
        assert destination == output
        raise OSError(f"{source} could not replace {destination}")

    monkeypatch.setattr(cli.os, "replace", fail_replace)
    assert cli.main(["parse-local", str(demo), "--out", str(output)]) == 1
    assert output.read_text(encoding="utf-8") == "previous summary"
    assert set(tmp_path.iterdir()) == {demo, output}
    assert capsys.readouterr() == ("", "Local parsing failed.\n")


def test_local_parser_refuses_to_overwrite_input(tmp_path, capsys):
    demo = tmp_path / "private-match.dem"
    contents = b"PBDEMS2\0fake demo payload"
    demo.write_bytes(contents)
    assert cli.main(["parse-local", str(demo), "--out", str(demo)]) == 1
    assert demo.read_bytes() == contents
    assert capsys.readouterr() == ("", "Local parsing failed.\n")


@pytest.mark.parametrize("command", ["parse-local", "parse-local-check"])
def test_local_argument_errors_omit_paths(command, capsys):
    with pytest.raises(SystemExit, match="2"):
        cli.main([command, "--unknown", "private-match.dem"])
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert "private-match.dem" not in stderr


def test_runtime_check_redacts_dependency_errors(monkeypatch, tmp_path, capsys):
    def missing():
        raise ImportError("path to a private dependency")

    monkeypatch.setattr(cli, "_local_parser_check", missing)
    marker = tmp_path / "private-readiness.txt"
    assert cli.main(["parse-local-check", "--out", str(marker)]) == 1
    assert not marker.exists()
    assert capsys.readouterr() == ("", "Local parser unavailable.\n")


def test_runtime_check_must_create_a_new_marker(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "_local_parser_check", lambda: None)
    marker = tmp_path / "private-readiness.txt"
    assert cli.main(["parse-local-check", "--out", str(marker)]) == 0
    assert marker.read_bytes() == b"demolens-local-v1"
    marker.write_bytes(b"existing file")
    assert cli.main(["parse-local-check", "--out", str(marker)]) == 1
    assert marker.read_bytes() == b"existing file"
    assert capsys.readouterr() == ("", "Local parser unavailable.\n")


def test_runtime_check_rejects_a_native_parser_without_required_methods(monkeypatch, tmp_path, capsys):
    import demoparser2

    monkeypatch.setattr(demoparser2, "DemoParser", object)
    marker = tmp_path / "ready.txt"
    assert cli.main(["parse-local-check", "--out", str(marker)]) == 1
    assert not marker.exists()
    assert capsys.readouterr() == ("", "Local parser unavailable.\n")


def test_isolated_runtime_ready_and_rejects_invalid_demo(tmp_path):
    command = [sys.executable, "-I", "-m", "demolens_parser"]
    ready = subprocess.run([*command, "parse-local-check"], capture_output=True, check=False, timeout=30)
    assert (ready.returncode, ready.stdout, ready.stderr) == (0, b"", b"")
    marker = tmp_path / "ready.txt"
    marked = subprocess.run(
        [*command, "parse-local-check", "--out", str(marker)],
        capture_output=True, check=False, timeout=30,
    )
    assert (marked.returncode, marked.stdout, marked.stderr) == (0, b"", b"")
    assert marker.read_bytes() == b"demolens-local-v1"

    demo = tmp_path / "private-match.dem"
    demo.write_bytes(b"PBDEMS2\0fake demo payload")
    output = tmp_path / "summary.json"
    invalid = subprocess.run(
        [*command, "parse-local", str(demo), "--out", str(output)],
        capture_output=True, check=False, timeout=30,
    )
    expected_error = b"Local parsing failed." + os.linesep.encode("ascii")
    assert (invalid.returncode, invalid.stdout, invalid.stderr) == (1, b"", expected_error)
    assert not output.exists()
