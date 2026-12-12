"""Demo file -> the JSON contract consumed by core-api (docs/PARSER_OUTPUT.md)."""
from __future__ import annotations

import hashlib
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import OUTPUT_SCHEMA_VERSION, PARSER_VERSION
from .highlights import detect_highlights
from .metrics import RATING_FORMULA, compute_player_stats, team_scores
from .schema import CT, T, MatchData


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def _dp_version() -> str:
    try:
        return version("demoparser2")
    except PackageNotFoundError:
        return "unknown"


def teams(match: MatchData) -> list[dict]:
    """Two teams identified by their round-1 roster, so the score survives the half-time side swap."""
    if not match.rounds:
        return []
    first = match.rounds[0]
    out = []
    for side, roster, name in ((T, first.t_players, first.t_name), (CT, first.ct_players, first.ct_name)):
        members = set(roster)
        score = 0
        for r in match.rounds:
            team_side = T if members & set(r.t_players) else CT if members & set(r.ct_players) else None
            score += int(team_side is not None and r.winner == team_side)
        out.append({"name": name or f"Team {'A' if side == T else 'B'}", "start_side": side,
                    "players": sorted(members), "score": score})
    return out


def duration_seconds(match: MatchData) -> int | None:
    if not match.rounds or not match.tickrate:
        return None
    return round((match.rounds[-1].end_tick - match.rounds[0].start_tick) / match.tickrate)


def analyze(match: MatchData) -> dict:
    stats = compute_player_stats(match)
    return {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "match": {
            "map": match.map_name,
            "tickrate": match.tickrate,
            "server_name": match.server_name,
            "rounds_played": len(match.rounds),
            "side_round_wins": team_scores(match),
            "teams": teams(match),
            "duration_seconds": duration_seconds(match),
        },
        "rounds": [
            {k: getattr(r, k) for k in ("number", "start_tick", "end_tick", "winner", "reason", "t_players", "ct_players", "t_name", "ct_name")}
            for r in match.rounds
        ],
        "players": [s.to_dict() for s in sorted(stats.values(), key=lambda s: (-s.kills, s.name))],
        "kills": [k.__dict__ for k in match.kills],
        "highlights": [h.to_dict() for h in detect_highlights(match)],
        "rating_formula": RATING_FORMULA,
        "warnings": list(match.warnings),
        "positions": match.positions,
    }


def run(path: str | Path) -> dict:
    from .extract import extract

    path = Path(path)
    t0 = time.perf_counter()
    digest = sha256_file(path)
    match = extract(str(path))
    result = analyze(match)
    result["provenance"] = {
        "file_name": path.name,
        "file_size": path.stat().st_size,
        "sha256": digest,
        "parser": "demolens-parser",
        "parser_version": PARSER_VERSION,
        "demoparser2_version": _dp_version(),
        "duration_ms": round((time.perf_counter() - t0) * 1000),
        "source": "manual_upload",  # integrity != provenance (spec §8.1)
    }
    return result
