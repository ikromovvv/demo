"""Cross-platform local stack. Run from any directory with Python 3.11+ and Docker Desktop."""
import argparse
import os
import secrets
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "infra" / "home"
ENV = HOME / ".env"
BASE = "http://127.0.0.1:18080"


def compose(*args):
    subprocess.run(["docker", "compose", "--env-file", str(ENV), "-f", str(HOME / "compose.yaml"), *args],
                   cwd=ROOT, check=True)


def check():
    for path in ("/api/v1/ready", "/", "/dashboard"):
        for attempt in range(30):
            try:
                with urlopen(BASE + path, timeout=5) as response:
                    print(response.status, path)
                    break
            except URLError:
                if attempt == 29:
                    raise
                time.sleep(2)
    compose("exec", "-T", "worker", "celery", "-A", "config", "inspect", "ping", "-t", "5")
    print(BASE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["up", "check", "down", "logs", "config"], nargs="?", default="up")
    action = parser.parse_args().action
    if not ENV.exists():
        if action != "up":
            parser.error("Start with 'up' to initialize infra/home/.env")
        with os.fdopen(os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(f"HOME_SECRET={secrets.token_hex(48)}\nHOME_DB_PASSWORD={secrets.token_hex(24)}\n")
    if action == "up":
        compose("build", "init", "web")
        compose("up", "-d", "--no-build", "--pull", "missing")
        check()
    elif action == "check":
        check()
    elif action == "config":
        compose("config", "--quiet")
    elif action == "logs":
        compose("logs", "--tail", "80")
    else:
        compose("down")
