import hashlib
import json
from pathlib import Path
import runpy

import pytest
import zstandard


prepare = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "prepare_faceit_benchmark.py"))
MATCH_ID = "1-12345678-abcd-1234-5678-123456789abc"
DEMO = b"PBDEMS2\x00private-fixture"


def create_inputs(tmp_path, players, *, content=DEMO):
    scoreboards = tmp_path / "scoreboards.json"
    scoreboards.write_text(json.dumps([{"id": MATCH_ID, "players": players}]), encoding="utf-8")
    archive = tmp_path / f"{MATCH_ID}-1-1.dem.zst"
    archive.write_bytes(zstandard.ZstdCompressor().compress(content))
    return scoreboards, tmp_path / "corpus"


def test_preparation_binds_scoreboard_to_unpacked_demo(tmp_path):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": 9, "d": 3, "a": 2}])
    assert prepare["main"](tmp_path, scoreboards, corpus) == 0
    filename = f"{MATCH_ID}.dem"
    assert (corpus / filename).read_bytes() == DEMO
    assert json.loads((corpus / f"{filename}.truth.json").read_text(encoding="utf-8")) == {
        "demo": filename,
        "source": "faceit",
        "expected_sha256": hashlib.sha256(DEMO).hexdigest(),
        "players": {"player": {"kills": 9, "deaths": 3, "assists": 2}},
    }
    with pytest.raises(ValueError, match="new output directory"):
        prepare["main"](tmp_path, scoreboards, corpus)


def test_preparation_rejects_ambiguous_scoreboard_and_archives(tmp_path):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": 1}, {"n": " Player ", "k": 2}])
    with pytest.raises(ValueError, match="ambiguous"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()
    (tmp_path / f"{MATCH_ID}-2-1.dem.zst").write_bytes(b"second archive")
    with pytest.raises(ValueError, match="one downloaded demo"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()


def test_preparation_does_not_publish_an_invalid_archive(tmp_path):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": 1}], content=b"not a demo")
    with pytest.raises(ValueError, match="CS2 demo"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()


@pytest.mark.parametrize("value", [1.5, 2**53, float("nan")])
def test_preparation_rejects_counts_the_benchmark_cannot_read(tmp_path, value):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": value}])
    with pytest.raises(ValueError, match="Invalid player"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()


def test_preparation_publishes_neither_sample_when_two_archives_have_identical_bytes(tmp_path):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": 1}])
    second = "1-fedcba98-abcd-1234-5678-123456789abc"
    (tmp_path / f"{second}-1-1.dem.zst").write_bytes((tmp_path / f"{MATCH_ID}-1-1.dem.zst").read_bytes())
    rows = json.loads(scoreboards.read_text(encoding="utf-8"))
    scoreboards.write_text(json.dumps(rows + [{**rows[0], "id": second}]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate demo"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()


def test_preparation_requires_the_zstd_frame_trailer_even_when_size_is_unknown(tmp_path):
    scoreboards, corpus = create_inputs(tmp_path, [{"n": "player", "k": 1}])
    archive = next(tmp_path.glob("*.dem.zst"))
    data = zstandard.ZstdCompressor(write_content_size=False, write_checksum=True).compress(DEMO + b"a" * 1048576)
    archive.write_bytes(data[:-4])
    with pytest.raises(ValueError, match="complete Zstandard frame"):
        prepare["main"](tmp_path, scoreboards, corpus)
    assert not corpus.exists()
    archive.write_bytes(data)
    assert prepare["main"](tmp_path, scoreboards, corpus) == 0
