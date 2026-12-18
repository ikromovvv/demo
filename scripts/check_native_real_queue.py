"""Exercise the desktop queue on a hash-pinned public CS2 replay."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen


FIXTURE = (
    "https://raw.githubusercontent.com/LaihoE/demoparser/"
    "2e83bd2b0308d7e04e45067b476441b2026ad3c4/src/parser/test_demo.dem"
)
FIXTURE_SIZE = 60_601_900
FIXTURE_SHA256 = "84a1a4191302bdd2a3bbb5a727842093744b1fb1a228aeec630369e44b622cb2"
CORE = Path(__file__).resolve().parents[1] / "agent" / "rust-core"
TEST = "tests::native_real_replay_acceptance"


def fetch(path: Path) -> None:
    size = 0
    with urlopen(FIXTURE, timeout=60) as response, path.open("xb") as output:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > FIXTURE_SIZE:
                raise ValueError("Public replay exceeded its expected size.")
            output.write(chunk)


def check(demo: Path) -> None:
    with demo.open("rb") as file:
        if demo.stat().st_size != FIXTURE_SIZE or hashlib.file_digest(file, "sha256").hexdigest() != FIXTURE_SHA256:
            raise ValueError("Replay did not match the pinned public fixture.")
    cargo = shutil.which("cargo")
    if not cargo:
        raise ValueError("Cargo is required to run the native queue acceptance test.")
    env = {
        **os.environ,
        "DEMOLENS_NATIVE_REAL_DEMO": str(demo.resolve()),
        "DEMOLENS_NATIVE_REAL_PYTHON": sys.executable,
    }
    result = subprocess.run(
        [cargo, "+stable", "test", "--locked", "--bin", "demolens-local", TEST, "--", "--ignored", "--exact"],
        cwd=CORE,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    )
    print(result.stdout, end="")
    if result.returncode or f"test {TEST} ... ok" not in result.stdout:
        raise ValueError("The native queue acceptance test did not pass.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, help="Already downloaded copy of the pinned public replay")
    args = parser.parse_args()
    try:
        if args.demo is not None:
            check(args.demo)
        else:
            with TemporaryDirectory(prefix="demolens-native-replay-") as directory:
                demo = Path(directory) / "sample.dem"
                fetch(demo)
                check(demo)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
