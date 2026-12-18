"""Save explicitly supplied local provider credentials with Windows DPAPI."""
import argparse
from getpass import GetPassWarning, getpass
import json
import os
from pathlib import Path
import re
import sys
import warnings
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "out" / "native"
FILES = {"telegram": "telegram.dpapi", "steam": "steam.dpapi", "smtp": "smtp.dpapi"}


def _protect(value, encrypt):
    if sys.platform != "win32":
        raise ValueError("Native provider credentials require Windows DPAPI.")
    path = str(ROOT / "services" / "render-agent")
    if path not in sys.path:
        sys.path.insert(0, path)
    import secure_store
    previous = secure_store.ENTROPY
    try:
        secure_store.ENTROPY = b"demolens-native-providers-v1"
        return secure_store._crypt(value, encrypt)
    finally:
        secure_store.ENTROPY = previous


def load(data, provider):
    source = data / FILES[provider]
    if not source.exists():
        return {}
    with source.open("rb") as stream:
        ciphertext = stream.read(32769)
    if len(ciphertext) > 32768:
        raise ValueError("Invalid native provider credential file.")
    decoded = json.loads(_protect(ciphertext, False))
    if not isinstance(decoded, dict) or not all(isinstance(key, str) and isinstance(value, str)
                                                 for key, value in decoded.items()):
        raise ValueError("Invalid native provider credential file.")
    return decoded


def save(data, provider, values):
    destination = data / FILES[provider]
    ciphertext = _protect(json.dumps(values).encode("utf8"), True)
    data.mkdir(parents=True, exist_ok=True)
    scratch = None
    try:
        with NamedTemporaryFile(dir=data, prefix=".provider-", delete=False) as stream:
            scratch = Path(stream.name)
            stream.write(ciphertext)
            stream.flush()
            os.fsync(stream.fileno())
        scratch.replace(destination)
    finally:
        if scratch:
            scratch.unlink(missing_ok=True)


def telegram(token, expected):
    if not re.fullmatch(r"[0-9]{5,16}:[A-Za-z0-9_-]{25,100}", token):
        raise ValueError("Invalid Telegram bot token format.")
    try:
        # Do not print transport errors or tracebacks containing the bot URL.
        request = Request("https://api.telegram.org/bot" + token + "/getMe", data=b"")
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read(16384))
        profile = result["result"]
        if not result["ok"] or not profile["is_bot"] or profile["username"].casefold() != expected.casefold():
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Telegram could not verify the requested bot.") from None
    return {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_BOT_USERNAME": profile["username"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=FILES)
    parser.add_argument("--bot", default="demolensbot")
    args = parser.parse_args()
    def hidden(prompt):
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            return getpass(prompt).strip()
    try:
        if args.provider == "telegram":
            token = hidden("Bot token: ") if sys.stdin.isatty() else sys.stdin.readline(256).strip()
            values = telegram(token, args.bot.lstrip("@"))
        elif args.provider == "steam":
            key = hidden("Steam Web API key: ")
            if not re.fullmatch(r"[0-9a-fA-F]{32}", key):
                raise ValueError("Expected the 32-character Steam Web API key.")
            values = {"STEAM_WEB_API_KEY": key, "STEAM_HISTORY_AUTO_DISCOVERY_ENABLED": "1"}
        else:
            host = input("SMTP host: ").strip()
            port = input("SMTP port [587]: ").strip() or "587"
            sender = input("From email: ").strip()
            if not re.fullmatch(r"[A-Za-z0-9.-]+", host) or not port.isdecimal() or not 1 <= int(port) <= 65535 or "@" not in sender:
                raise ValueError("Check SMTP host, port and sender.")
            values = {"EMAIL_HOST":host, "EMAIL_PORT":port, "DEFAULT_FROM_EMAIL":sender,
                      "EMAIL_HOST_USER":input("SMTP username: ").strip(),
                      "EMAIL_HOST_PASSWORD":hidden("SMTP password: "), "EMAIL_USE_TLS":"1"}
        save(DATA, args.provider, values)
        print("Verified Telegram bot and stored its credential locally." if args.provider == "telegram"
              else "Provider credential stored locally with Windows DPAPI.")
        return 0
    except (GetPassWarning, EOFError):
        print("Use an interactive terminal to enter credentials.", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
