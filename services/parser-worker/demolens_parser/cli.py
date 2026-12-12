from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="demolens-parser")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="parse one .dem file to the DemoLens JSON contract")
    p.add_argument("demo")
    p.add_argument("--out", help="write JSON here instead of stdout")
    b = sub.add_parser("benchmark", help="compare against *.truth.json files in a folder")
    b.add_argument("directory")
    args = ap.parse_args(argv)

    if args.cmd == "parse":
        from .pipeline import run

        data = run(args.demo)
    else:
        from .benchmark import run_dir

        data = run_dir(args.directory)

    text = json.dumps(data, indent=2, ensure_ascii=False)
    if getattr(args, "out", None):
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
