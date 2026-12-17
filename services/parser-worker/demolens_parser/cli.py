from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

LOCAL_PARSER_MARKER = b"demolens-local-v1"


def _local_parser_check() -> None:
    from demoparser2 import DemoParser
    from pandas import DataFrame

    from . import OUTPUT_SCHEMA_VERSION, PARSER_VERSION
    from .extract import extract
    from .pipeline import run

    methods = ("parse_header", "parse_event", "parse_ticks", "parse_player_info", "list_game_events")
    if (
        OUTPUT_SCHEMA_VERSION != "1"
        or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", PARSER_VERSION)
        or not all(callable(obj) for obj in (DemoParser, DataFrame, extract, run))
        or not all(callable(getattr(DemoParser, method, None)) for method in methods)
    ):
        raise RuntimeError("Unsupported local parser.")


def _write_local_summary(demo: Path, output: Path) -> None:
    from .pipeline import run

    if output.exists() and output.samefile(demo):
        raise ValueError("Input and output refer to the same file.")
    data = run(demo)
    provenance = data["provenance"]
    summary = {
        "schema_version": data["schema_version"],
        "sha256": provenance["sha256"],
        "file_size": provenance["file_size"],
        "parser_version": provenance["parser_version"],
        "rounds": len(data["rounds"]),
        "highlights": len(data["highlights"]),
    }
    # Create beside the destination so replacing it is atomic. mkstemp
    # restricts access on Unix. On Windows the private directory supplies ACLs.
    fd, filename = tempfile.mkstemp(prefix=".summary-", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(summary, f, separators=(",", ":"))
            f.write("\n")
        os.replace(filename, output)
    finally:
        Path(filename).unlink(missing_ok=True)


def _run_local(args: argparse.Namespace) -> int:
    checking = args.cmd == "parse-local-check"
    failure = "Local parser unavailable.\n" if checking else "Local parsing failed.\n"
    try:
        if checking:
            _local_parser_check()
            if args.out is not None:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
                fd = os.open(args.out, flags, 0o600)
                with os.fdopen(fd, "wb") as marker:
                    marker.write(LOCAL_PARSER_MARKER)
        else:
            _write_local_summary(Path(args.demo), Path(args.out))
    except KeyboardInterrupt:
        sys.stderr.write("Local parsing interrupted.\n")
        return 130
    except (Exception, SystemExit):
        sys.stderr.write(failure)
        return 1
    except BaseException as exc:
        # PyO3 exposes Rust panics as BaseException, bypassing Exception.
        if type(exc).__name__ != "PanicException":
            raise
        sys.stderr.write(failure)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    local_command = argv and argv[0] in {"parse-local", "parse-local-check"}

    class Parser(argparse.ArgumentParser):
        def error(self, message: str) -> None:
            if local_command:
                message = "Use parse-local INPUT --out OUTPUT or parse-local-check [--out OUTPUT]."
            super().error(message)

    ap = Parser(prog="demolens-parser")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="parse one .dem file to the DemoLens JSON contract")
    p.add_argument("demo")
    p.add_argument("--out", help="write JSON here instead of stdout")
    local = sub.add_parser("parse-local", help="parse one .dem file and write an offline summary")
    local.add_argument("demo")
    local.add_argument("--out", required=True)
    readiness = sub.add_parser("parse-local-check", help="verify the local parser can load")
    readiness.add_argument("--out", help="create a readiness marker at this path")
    b = sub.add_parser("benchmark", help="compare against *.truth.json files in a folder")
    b.add_argument("directory")
    b.add_argument("--summary", action="store_true", help="validate expected demo digests and emit aggregate accuracy")
    args = ap.parse_args(argv)

    if args.cmd in {"parse-local", "parse-local-check"}:
        return _run_local(args)
    if args.cmd == "parse":
        from .pipeline import run

        data = run(args.demo)
    elif args.summary:
        from .benchmark_summary import run_summary

        try:
            data = run_summary(args.directory)
        except (Exception, SystemExit):
            sys.stderr.write("Benchmark summary failed. Check the truth files and local demos.\n")
            return 1
        except BaseException as exc:
            if type(exc).__name__ != "PanicException":
                raise
            sys.stderr.write("Benchmark summary failed. Check the truth files and local demos.\n")
            return 1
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
