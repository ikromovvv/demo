"""Turn downloaded FACEIT demos + their scoreboards into a benchmark folder.

Usage:
  python scripts/prepare_faceit_benchmark.py <downloads_dir> <truth.json> <out_dir>

truth.json: [{"id": "1-…", "map": "de_mirage", "score": "13 / 8", "rounds": "21",
              "players": [{"n": nick, "k": 20, "d": 12, "a": 4}]}]
Ground truth = FACEIT's own match scoreboard (independent of our parser).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import zstandard
from demolens_parser.benchmark_summary import _load_truth, _unique_object

MATCH_ID = re.compile(r"1-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE | re.ASCII)
MAX_DEMO_BYTES = 600 * 1024 * 1024
CS2_MAGIC = b"PBDEMS2\x00"
METRICS = {
    "k": "kills", "d": "deaths", "a": "assists", "hs": "headshot_kills",
    "adr": "adr", "k3": "multi_3k", "k4": "multi_4k", "k5": "multi_5k",
}


def check_zstd_frame(data) -> int:
    # stream_reader can treat truncated input as EOF. Walk RFC 8878 block boundaries first.
    end = data.seek(0, 2)
    data.seek(0)
    header = data.read(18)
    frame = zstandard.get_frame_parameters(header)
    data.seek(zstandard.frame_header_size(header))
    block_end = end - (4 if frame.has_checksum else 0)
    while data.tell() + 3 <= block_end:
        block = int.from_bytes(data.read(3), "little")
        kind = (block >> 1) & 3
        payload = 1 if kind == 1 else block >> 3
        if kind == 3 or data.tell() + payload > block_end:
            break
        data.seek(payload, 1)
        if block & 1:
            if data.tell() == block_end:
                data.seek(0)
                return frame.content_size
            break
    raise ValueError("expected one complete Zstandard frame")


def decompress(src: Path, dst: Path) -> str:
    digest, size = hashlib.sha256(), 0
    with src.open("rb") as fi, dst.open("xb") as fo:
        expected_size = check_zstd_frame(fi)
        with zstandard.ZstdDecompressor().stream_reader(fi) as archive:
            while chunk := archive.read(1024 * 1024):
                if not size and not chunk.startswith(CS2_MAGIC):
                    raise ValueError("archive does not contain a CS2 demo")
                size += len(chunk)
                if size > MAX_DEMO_BYTES:
                    raise ValueError("demo exceeds 600 MiB")
                digest.update(chunk)
                fo.write(chunk)
    if size <= len(CS2_MAGIC) or (expected_size != zstandard.CONTENTSIZE_UNKNOWN and size != expected_size):
        raise ValueError("missing or incomplete CS2 demo")
    return digest.hexdigest()


def scoreboard_players(rows: list[dict]) -> dict:
    players, seen = {}, set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("n"), str):
            raise ValueError("scoreboard player must have a name")
        name = row["n"].strip()
        folded = name.casefold()
        if not folded or folded in seen:
            raise ValueError("empty or ambiguous scoreboard player name")
        seen.add(folded)
        values = {}
        for field, metric in METRICS.items():
            value = row.get(field)
            if value is not None:
                values[metric] = value
        if not values:
            raise ValueError("scoreboard player has no reviewed metrics")
        players[name] = values
    if not players:
        raise ValueError("scoreboard contains no reviewed players")
    return players


def main(downloads: str, truth_file: str, out: str) -> int:
    dl, out_dir = Path(downloads), Path(out)
    matches = json.loads(Path(truth_file).read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(matches, list) or not matches:
        raise ValueError("expected a non-empty list of FACEIT scoreboards")
    jobs, seen = [], set()
    for m in matches:
        if not isinstance(m, dict) or not isinstance(m.get("id"), str):
            raise ValueError("expected a FACEIT match ID")
        match_id = m["id"].lower()
        if not MATCH_ID.fullmatch(match_id) or match_id in seen:
            raise ValueError("invalid or duplicate FACEIT match ID")
        seen.add(match_id)
        archives = list(dl.glob(f"{match_id}-*.dem.zst"))
        single = dl / f"{match_id}.dem.zst"
        if single.is_file():
            archives.append(single)
        if len(archives) != 1 or not archives[0].is_file():
            raise ValueError("expected one downloaded demo archive for each scoreboard")
        jobs.append((match_id, archives[0], scoreboard_players(m["players"])))
    if out_dir.exists():
        raise ValueError("use a new output directory to avoid mixing with earlier reviews")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out_dir.parent) as staging:
        stage = Path(staging) / "corpus"
        stage.mkdir()
        digests = set()
        for match_id, archive, players in jobs:
            demo = f"{match_id}.dem"
            digest = decompress(archive, stage / demo)
            if digest in digests:
                raise ValueError("duplicate demo digest")
            digests.add(digest)
            truth = {"demo": demo, "source": "faceit", "expected_sha256": digest, "players": players}
            label = stage / f"{demo}.truth.json"
            label.write_text(json.dumps(truth, indent=2, ensure_ascii=False), encoding="utf-8")
            _load_truth(label, stage)
        # Serialize publication between invocations targeting the same path.
        lock = out_dir.with_name(f".{out_dir.name}.prepare")
        try:
            lock.mkdir()
        except FileExistsError as exc:
            raise ValueError("another preparation is publishing to this output directory") from exc
        try:
            if out_dir.exists() or out_dir.is_symlink():
                raise ValueError("use a new output directory to avoid mixing with earlier reviews")
            stage.rename(out_dir)
        finally:
            lock.rmdir()
    print(f"ready={len(jobs)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("downloads")
    parser.add_argument("scoreboards")
    parser.add_argument("out")
    args = parser.parse_args()
    try:
        raise SystemExit(main(args.downloads, args.scoreboards, args.out))
    except (KeyError, TypeError, ValueError, zstandard.ZstdError) as exc:
        parser.exit(1, f"Could not prepare benchmark: {exc}\n")
    except OSError:
        parser.exit(1, "Could not read the benchmark inputs or write the new output directory.\n")
