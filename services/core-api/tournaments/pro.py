"""Read-only pro series results. Cito API (CC BY 4.0), selected fields grouped by event."""
import csv
from datetime import datetime, timezone
import io
import json
import os
import re
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from rest_framework.response import Response
from rest_framework.views import APIView

SOURCES = {
    "recent": "https://api.citoapi.com/api/v1/exports/sample/cs2/matches",
    "archive": "https://raw.githubusercontent.com/Cito-GG/cs2-dataset/main/cs2_matches_30d.csv",
}


# The provider publishes this demo key in its quickstart. Production uses its own key.
DEMO_KEY = "pk_demo_cito_live_a06c129e0a9ce1c39c3035bd187541c4"
SCHEDULE = {"live": "live", "upcoming": "matches/upcoming?limit=50"}
WIRE_FIELDS = {
    "id": "id", "event_id": "eventId", "event_name": "eventName", "stage_name": "stageName",
    "starts_at": "startsAt", "best_of": "bestOf", "status": "status",
    "team1_name": "team1Name", "team2_name": "team2Name",
    "team1_score": "team1Score", "team2_score": "team2Score",
}


def _read_schedule(endpoint, key):
    request = Request("https://api.citoapi.com/api/v1/cs2/" + endpoint, headers={"x-api-key": key})
    with urlopen(request, timeout=5) as response:
        body = json.loads(response.read(2_000_000))
    data = body.get("data") if isinstance(body, dict) and body.get("success") is True else None
    if not isinstance(data, list):
        raise ValueError("Invalid schedule response")
    rows = []
    for item in data[:100]:
        if not isinstance(item, dict):
            continue
        row = {}
        for local, remote in WIRE_FIELDS.items():
            value = item.get(remote)
            if isinstance(value, str) or type(value) is int:
                row[local] = str(value)
        score = item.get("score")
        if isinstance(score, dict):
            for side in ("1", "2"):
                number = score.get("team" + side)
                if type(number) is int and number >= 0:
                    row.setdefault("team" + side + "_score", str(number))
        rows.append(row)
    return rows


def _schedule_feed(kind, key):
    name = "pro:schedule:v1:" + kind
    cached = cache.get(name)
    if cached is not None:
        return cached, False
    if not cache.add(name + ":lock", 1, 10):
        return cache.get(name + ":old", ([], None)), True
    try:
        rows = _read_schedule(SCHEDULE[kind], key)
        result = (rows, datetime.now(timezone.utc).isoformat())
        cache.set(name, result, 120 if kind == "live" else 300)
        cache.set(name + ":old", result, 300)
        return result, False
    except (OSError, ValueError):
        return cache.get(name + ":old", ([], None)), True
    finally:
        cache.delete(name + ":lock")


def _read(url):
    request = Request(url, headers={"Accept": "text/csv", "User-Agent": "DemoLens/1.1"})
    with urlopen(request, timeout=7) as response:
        raw = response.read(3_000_001)
    if len(raw) > 3_000_000:
        raise ValueError()
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def _feed(key):
    name = "pro:series:v3:" + key
    value = cache.get(name)
    if value:
        return value, False
    if not cache.add(name + ":lock", 1, 20):
        return cache.get(name + ":old", ([], None)), True
    try:
        rows = _read(SOURCES[key])
        if not rows or not all(rows[0].get(k) for k in ("event_id", "event_name", "starts_at")):
            raise ValueError()
        value = (rows, datetime.now(timezone.utc).isoformat())
        cache.set(name, value, 900 if key == "recent" else 21600)
        cache.set(name + ":old", value, 86400)
        return value, False
    except (OSError, ValueError, csv.Error):
        return cache.get(name + ":old", ([], None)), True
    finally:
        cache.delete(name + ":lock")


def _score(raw):
    return int(raw) if raw and raw.isascii() and raw.isdigit() and len(raw) <= 2 else None


def series(rows):
    events = {}
    seen = set()
    priority = {"completed": 3, "finished": 3, "canceled": 3, "cancelled": 3,
                "live": 2, "ongoing": 2, "in_progress": 2, "upcoming": 1, "scheduled": 1}
    for row in sorted(rows, key=lambda item: priority.get(item.get("status"), 0), reverse=True):
        key = (row.get("event_id") or "").removeprefix("cs2-event-").removeprefix("event-")
        match_id = (row.get("match_id") or row.get("id") or "").removeprefix("cs2-match-").removeprefix("match-")
        if not re.fullmatch(r"[0-9]{1,12}", key) or not match_id or match_id in seen:
            continue
        name = row.get("event_name")
        team1, team2 = row.get("team1_name"), row.get("team2_name")
        if not name or not team1 or not team2:
            continue
        try:
            start = datetime.fromisoformat(row["starts_at"].replace("Z", "+00:00"))
            if not start.tzinfo:
                continue
            when = start.astimezone(timezone.utc).isoformat()
        except (KeyError, ValueError, AttributeError):
            continue
        seen.add(match_id)
        event = events.setdefault(key, {"id": key, "name": name, "tier": row.get("event_tier") or "",
                                        "first": when, "last": when, "teams": set(), "matches": []})
        event["teams"].update([team1, team2])
        event["first"], event["last"] = min(when, event["first"]), max(when, event["last"])
        event["matches"].append({"id": match_id, "stage": row.get("stage_name") or "CS2", "at": when,
                                 "a": team1, "b": team2, "sa": _score(row.get("team1_score")),
                                 "sb": _score(row.get("team2_score")), "bo": _score(row.get("best_of")),
                                 "state": row.get("status")})
    for event in events.values():
        event["teams"] = sorted(event["teams"], key=str.casefold)
        event["matches"].sort(key=lambda m: m["at"])
        states = {m["state"] for m in event["matches"]}
        event["state"] = ("live" if states & {"live", "ongoing", "in_progress"} else
                          "upcoming" if states & {"upcoming", "scheduled"} else "results")
    return sorted(events.values(), key=lambda e: e["last"], reverse=True)


class ProEventsView(APIView):
    def get(self, request, event_id=None):
        rows, stale, fetched = [], False, []
        key = os.environ.get("CITO_API_KEY") or (DEMO_KEY if settings.DEBUG or os.environ.get("CITO_PUBLIC_DEMO") == "1" else "")
        schedule_at = None
        if key:
            for kind in SCHEDULE:
                (part, updated), failed = _schedule_feed(kind, key)
                # Stale active scores must not appear live. The completed history remains available.
                if not failed:
                    rows.extend(part)
                if updated and not failed:
                    schedule_at = max(schedule_at or updated, updated)
                stale |= failed
        for source in SOURCES:
            (part, updated), failed = _feed(source)
            if updated:
                fetched.append(updated)
            rows.extend(part)
            stale |= failed
        events = series(rows)
        if not events:
            return Response({"detail": "Results unavailable"}, status=503)
        if event_id is not None:
            selected = next((e for e in events if e["id"] == str(event_id)), None)
            if not selected:
                return Response(status=503 if stale else 404)
            return Response({"partial": stale, "schedule_at": schedule_at, "fetched": min(fetched) if fetched else schedule_at, "event": selected})
        for event in events:
            event["count"] = len(event.pop("matches"))
            event["teams"] = len(event["teams"])
        return Response({"partial": stale, "schedule_at": schedule_at, "fetched": min(fetched) if fetched else schedule_at, "events": events})
