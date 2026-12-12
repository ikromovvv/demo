"""Turn downloaded FACEIT demos + their scoreboards into a benchmark folder.

Usage:
  python scripts/prepare_faceit_benchmark.py <downloads_dir> <truth.json> <out_dir>

truth.json: [{"id": "1-…", "map": "de_mirage", "score": "13 / 8", "rounds": "21",
              "players": [{"n": nick, "k", "d", "a", "hs", "adr", "k3", "k4", "k5"}]}]
Ground truth = FACEIT's own match scoreboard (independent of our parser).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import zstandard


def decompress(src: Path, dst: Path) -> None:
    if dst.exists() and dst.stat().st_size > 0:
        return
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        zstandard.ZstdDecompressor().copy_stream(fi, fo)


def main(downloads: str, truth_file: str, out: str) -> int:
    dl, out_dir = Path(downloads), Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    matches = json.loads(Path(truth_file).read_text(encoding="utf-8"))
    ready = missing = 0
    for m in matches:
        src = next(iter(sorted(dl.glob(f"{m['id']}*.dem.zst"))), None)
        if src is None:
            print(f"missing demo: {m['id']} ({m['map']})")
            missing += 1
            continue
        dem = out_dir / f"{m['id']}.dem"
        decompress(src, dem)
        truth = {
            "demo": dem.name,
            "source": f"FACEIT scoreboard {m['id']} {m['map']} {m['score']}",
            "players": {
                p["n"]: {"kills": p["k"], "deaths": p["d"], "assists": p["a"], "headshot_kills": p["hs"],
                         "adr": p["adr"], "multi_3k": p["k3"], "multi_4k": p["k4"], "multi_5k": p["k5"]}
                for p in m["players"]
            },
        }
        (out_dir / f"{dem.name}.truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False), encoding="utf-8")
        ready += 1
    print(f"ready={ready} missing={missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
