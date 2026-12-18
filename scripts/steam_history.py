"""One explicit, read-only Valve history probe. No storage, login or demo download."""
import getpass
import http.client
import json
import re
import sys
import warnings
from urllib.parse import urlencode


SHARE = re.compile(r"CSGO(?:-[A-Za-z0-9]{5}){5}")


def probe(steam_id, key, permission, known):
    if not (re.fullmatch(r"7656[0-9]{13}", steam_id) and re.fullmatch(r"[0-9a-fA-F]{32}", key)
            and re.fullmatch(r"[A-Za-z0-9-]{8,64}", permission) and SHARE.fullmatch(known)):
        return "invalid_input"
    query = urlencode(dict(steamid=steam_id, key=key, steamidkey=permission, knowncode=known))
    conn = http.client.HTTPSConnection("api.steampowered.com", timeout=10)
    try:
        conn.request("GET", "/ICSGOPlayers_730/GetNextMatchSharingCode/v1/?" + query)
        response = conn.getresponse()
        if response.status not in {200, 202}:
            return {400: "invalid_request", 401: "denied", 403: "denied", 412: "check_known_code",
                    429: "rate_limited", 503: "retry_later"}.get(response.status, "unavailable")
        body = response.read(4097)
        if len(body) > 4096:
            return "invalid_response"
        code = json.loads(body)["result"]["nextcode"]
        if response.status == 202:
            return "no_change" if code == "n/a" else "invalid_response"
        if code == "n/a" or code == known:
            return "no_change"
        return "new_match" if isinstance(code, str) and SHARE.fullmatch(code) else "invalid_response"
    except (ValueError, KeyError, TypeError, RecursionError):
        return "invalid_response"
    except (OSError, http.client.HTTPException):
        return "unavailable"
    finally:
        conn.close()


def main():
    if not sys.stdin.isatty() or len(sys.argv) != 1:
        sys.exit("Use an interactive terminal without arguments.")
    print("One request to Valve for your own account. Use only with permission. No passwords or cookies.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            result = probe(*(getpass.getpass(label + ": ").strip() for label in (
                "SteamID64", "Steam Web API key", "CS2 game authentication code", "Recent match sharing code")))
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
            sys.exit("Cancelled.")
    print(result)
    return 0 if result in {"no_change", "new_match"} else 1


if __name__ == "__main__":
    sys.exit(main())
