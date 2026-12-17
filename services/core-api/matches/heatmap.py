"""Build a 2D count grid over the full sample bounds."""

import hashlib
import itertools
import json
import logging
import os
import subprocess
from threading import BoundedSemaphore

from django.core.cache import cache
from django.db import connection
from django.db.models import TextField
from django.db.models.expressions import RawSQL
from django.db.models.functions import Cast

from .models import MatchPositions

GRID = 48
CACHE_SECONDS = 120
GO_MIN_BYTES = 2 << 20
GO_MAX_BYTES = 16 << 20
GO_SLOT = BoundedSemaphore(1)
logger = logging.getLogger(__name__)


def build_heatmap(round_positions, round_teams, steamid, side):
    """Use the full bounds, then count only live samples for the selection."""
    tracks = [samples for r in round_positions.values() for samples in r["p"].values()]
    points = filter(None, itertools.chain.from_iterable(tracks))
    first = next(points, None)
    if first is None:
        return None

    x0 = x1 = first[0]
    y0 = y1 = first[1]
    for sample in points:
        x, y = sample[0], sample[1]
        if x < x0:
            x0 = x
        elif x > x1:
            x1 = x
        if y < y0:
            y0 = y
        elif y > y1:
            y1 = y

    width, height = max(x1 - x0, 1), max(y1 - y0, 1)
    grid = [[0] * GRID for _ in range(GRID)]
    last = GRID - 1
    count = 0
    for n, positions in round_positions.items():
        teams = round_teams.get(int(n))
        if teams is None:
            continue
        for who, samples in positions["p"].items():
            if steamid and who != steamid:
                continue
            if side != "all" and ("T" if who in teams else "CT") != side:
                continue
            for sample in samples:
                if sample and sample[3] > 0:
                    x, y = sample[0], sample[1]
                    gx = last if x == x1 and x1 != x0 else int((x - x0) / width * GRID)
                    gy = last if y == y1 and y1 != y0 else int((y - y0) / height * GRID)
                    grid[gy][gx] += 1
                    count += 1
    return {"grid": grid, "bounds": [x0, y0, x1, y1], "samples": count}


def _cache_key(match_id, version, rosters, steamid, side):
    # Do not give arbitrary query strings their own cache entry.
    if steamid and not any(steamid in t or steamid in ct for _, t, ct in rosters):
        return None
    selection = json.dumps((version, rosters, steamid, side), separators=(",", ":")).encode()
    return f"heatmap:v1:{match_id}:{hashlib.sha256(selection).hexdigest()}"


def _valid_output(decoded):
    if not isinstance(decoded, dict) or set(decoded) != {"grid", "bounds", "samples"}:
        return False
    grid, bounds, samples = decoded["grid"], decoded["bounds"], decoded["samples"]
    if not isinstance(bounds, list) or len(bounds) != 4 or any(type(v) is not int for v in bounds):
        return False
    if bounds[0] > bounds[2] or bounds[1] > bounds[3]:
        return False
    if not isinstance(grid, list) or len(grid) != GRID or type(samples) is not int:
        return False
    total = 0
    for row in grid:
        if not isinstance(row, list) or len(row) != GRID:
            return False
        if any(type(n) is not int or n < 0 for n in row):
            return False
        total += sum(row)
    return total == samples


def _go_heatmap(binary, raw, rosters, steamid, side):
    body = raw.encode()
    header = json.dumps({
        "teams": {n: t for n, t, _ in rosters}, "steamid": steamid, "side": side,
    }, separators=(",", ":")).encode() + b"\n"
    if len(body) + len(header) > GO_MAX_BYTES or len(header) > 4096 or not GO_SLOT.acquire(blocking=False):
        return None
    try:
        result = subprocess.run(
            [binary], input=header + body, capture_output=True, check=True, timeout=1.5,
            env={"GOMAXPROCS": "1", "GOMEMLIMIT": "64MiB"},
        )
        decoded = json.loads(result.stdout)
        if decoded is not None and not _valid_output(decoded):
            raise ValueError("Unexpected heatmap result")
        return decoded
    except (OSError, subprocess.SubprocessError, ValueError):
        logger.warning("Go heatmap helper failed. Using the Python implementation.")
        return None
    finally:
        GO_SLOT.release()


def get_heatmap(match, steamid, side):
    """Call only after authorization. PostgreSQL reads the row version without loading JSON."""
    side = side if side in ("T", "CT") else "all"
    rosters = list(match.rounds.order_by("number").values_list("number", "t_players", "ct_players"))
    positions = MatchPositions.objects.filter(match=match)
    key = None
    raw = None
    binary = os.getenv("HEATMAP_GO_BINARY", "")
    if connection.vendor == "postgresql":
        positions = positions.annotate(revision=RawSQL("xmin::text || '/' || ctid::text", []))
        version = positions.values_list("pk", "revision").first()
        if version is None:
            return None
        key = _cache_key(match.pk, version, rosters, steamid, side)
        if key:
            try:
                cached = cache.get(key)
                if cached is not None:
                    return cached
            except Exception:
                logger.warning("Could not read the heatmap cache")

        # If reprocessing updated the row during lookup, skip storing under the old key.
        prefer_go = os.path.isabs(binary)
        if prefer_go:
            positions = positions.annotate(raw_data=Cast("data", TextField()))
        row = positions.values_list("raw_data" if prefer_go else "data", "pk", "revision").first()
        if row is None:
            return None
        data, pk, revision = row
        if prefer_go:
            raw = data
        if (pk, revision) != version:
            key = None
    else:
        data = positions.values_list("data", flat=True).first()

    result = None
    if raw is not None and GO_MIN_BYTES <= len(raw) <= GO_MAX_BYTES:
        result = _go_heatmap(binary, raw, rosters, steamid, side)
    if result is None:
        if raw is not None:
            data = json.loads(raw)
        if not data or "rounds" not in data:
            return None
        teams = {n: set(t) for n, t, _ in rosters}
        result = build_heatmap(data["rounds"], teams, steamid, side)
    if result is not None and key:
        try:
            cache.set(key, result, CACHE_SECONDS)
        except Exception:
            logger.warning("Could not write the heatmap cache")
    return result
