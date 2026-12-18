"""Synthetic local parser used exclusively by the Rust subprocess tests."""
import hashlib
import json
from pathlib import Path
import sys
import time

assert sys.flags.isolated
if sys.argv[1:] == ["parse-local-check", "--out", "ready.txt"]:
    probe_log = Path(__file__).with_name("probes")
    with probe_log.open("a", encoding="utf-8") as stream:
        stream.write("probe\n")
    if Path(__file__).with_name("delay").exists():
        Path("probing").touch()
        time.sleep(2)
    if not Path(__file__).with_name("missing").exists():
        Path("ready.txt").write_bytes(b"demolens-local-v1")
    sys.exit(0)
assert sys.argv[1:] == ["parse-local", "input.dem", "--out", "summary.json"]
data = Path("input.dem").read_bytes()
mode = data[8:].decode()
if mode == "crash":
    sys.exit(1)
if mode == "timeout":
    Path("started").touch()
    time.sleep(60)
result = dict(schema_version="1", sha256=hashlib.sha256(data).hexdigest(),
              file_size=len(data), parser_version="0.1.1", rounds=9, highlights=2)
if mode == "mismatch":
    result["sha256"] = "0" * 64
if mode == "extra":
    result["player"] = "unexpected"
text = json.dumps(result)
if mode == "large":
    text += " " * 4096
if mode == "bad":
    text = "{"
Path("summary.json").write_text(text)
