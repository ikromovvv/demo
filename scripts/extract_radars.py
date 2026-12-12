"""Extract map radar images and calibration from a local CS2 install into apps/web/public/radars.

Usage:  python scripts/extract_radars.py [--cs2 "<path to game/csgo>"] [map ...]
Needs:  pip install vpk lz4 pillow

Valve's radar art stays on this machine (the PNGs are git-ignored); only manifest.json is tracked. Before shipping the
images in a public product, check Valve's terms. Each radar is a square BGRA8888 texture (LZ4 block after the 2048-byte
resource header); pos_x/pos_y/scale come from resource/overviews/<map>.txt."""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

import lz4.block
import vpk
from PIL import Image

DEFAULT = r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo"
MAPS = ["de_mirage", "de_dust2", "de_inferno", "de_anubis", "de_nuke", "de_ancient", "de_overpass", "de_vertigo", "de_train"]
OUT = Path(__file__).resolve().parent.parent / "apps" / "web" / "public" / "radars"
BGRA8888 = 28


def decode(blob: bytes) -> Image.Image:
    header_size, _, _, block_off, block_count = struct.unpack("<IHHII", blob[:16])
    data = None
    for k in range(block_count):
        o = 16 + k * 12
        name = blob[o:o + 4]
        rel, size = struct.unpack("<II", blob[o + 4:o + 12])
        if name == b"DATA":
            data = blob[o + 4 + rel:o + 4 + rel + size]
    if data is None:
        raise ValueError("no DATA block")
    w, h, _depth, fmt, _mips = struct.unpack("<HHHBB", data[20:28])
    if fmt != BGRA8888:
        raise ValueError(f"unsupported texture format {fmt}")
    raw = lz4.block.decompress(blob[header_size:], uncompressed_size=w * h * 4)
    return Image.frombuffer("RGBA", (w, h), raw, "raw", "BGRA", 0, 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cs2", default=DEFAULT)
    ap.add_argument("maps", nargs="*", default=MAPS)
    a = ap.parse_args()
    pak = vpk.open(str(Path(a.cs2) / "pak01_dir.vpk"))
    OUT.mkdir(parents=True, exist_ok=True)
    mf = OUT / "manifest.json"
    manifest = json.loads(mf.read_text("utf-8")) if mf.exists() else {}
    for m in a.maps:
        try:
            txt = pak[f"resource/overviews/{m}.txt"].read().decode("utf-8", "replace")
            cal = {k: float(re.search(rf'"{k}"\s+"(-?[\d.]+)"', txt).group(1)) for k in ("pos_x", "pos_y", "scale")}
            img = decode(pak[f"panorama/images/overheadmaps/{m}_radar_psd.vtex_c"].read())
        except (KeyError, AttributeError, ValueError) as exc:
            print(f"skip {m}: {exc!r}")
            continue
        img.save(OUT / f"{m}.png", optimize=True)
        manifest[m] = {"image": f"{m}.png", **cal, "size": img.width}
        print(f"ok   {m}: {img.width}px {cal}")
    manifest.pop("_example", None)
    mf.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
