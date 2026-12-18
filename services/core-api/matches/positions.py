"""Precompute replay bounds and read only the JSON needed by a round."""

from __future__ import annotations

import json

from django.db import connections, router

from .models import Match, MatchPositions


def position_bounds(rounds: dict) -> list | None:
    bounds = None
    for round_data in rounds.values():
        for samples in round_data["p"].values():
            for sample in samples:
                if not sample:
                    continue
                x, y = sample[0], sample[1]
                if bounds is None:
                    bounds = [x, y, x, y]
                else:
                    if x < bounds[0]:
                        bounds[0] = x
                    if y < bounds[1]:
                        bounds[1] = y
                    if x > bounds[2]:
                        bounds[2] = x
                    if y > bounds[3]:
                        bounds[3] = y
    return bounds


def with_bounds(data: dict) -> dict:
    return {**data, "bounds": position_bounds(data["rounds"])}


def utility_projection(match: Match) -> tuple[dict, dict] | None:
    """Read utility totals and events from the same version of a replay."""
    alias = router.db_for_read(MatchPositions, instance=match)
    db = connections[alias]
    table = db.ops.quote_name(MatchPositions._meta.db_table)
    if db.vendor == "postgresql":
        # Detoast once for both fields without transferring position samples.
        with db.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT jsonb_build_array(data -> 'utility', data -> 'events')::text
                FROM (
                    SELECT data || '{{}}'::jsonb AS data
                    FROM {table} WHERE match_id = %s
                    OFFSET 0
                ) payload
                """,
                [match.pk],
            )
            row = cursor.fetchone()
    elif db.vendor == "sqlite":
        with db.cursor() as cursor:
            cursor.execute(
                f"SELECT json_extract(data, '$.utility', '$.events') FROM {table} WHERE match_id = %s",
                [match.pk],
            )
            row = cursor.fetchone()
    else:
        data = (MatchPositions.objects.using(alias).filter(match_id=match.pk)
                .values_list("data", flat=True).first())
        return (data["utility"], data.get("events") or {}) if data and "utility" in data else None

    if not row:
        return None
    utility, events = json.loads(row[0])
    if utility is None:
        return None
    return utility, events or {}


def round_projection(match: Match, number: int | None) -> dict | None:
    """Read a round after the caller has verified access to the match."""
    alias = router.db_for_read(MatchPositions, instance=match)
    db = connections[alias]
    key = str(number) if number is not None else None
    if db.vendor == "postgresql":
        table = db.ops.quote_name(MatchPositions._meta.db_table)
        # Legacy rows are returned in full for a Python bounds scan. Keep both
        # paths in one statement so a concurrent re-parse cannot mix versions.
        # Positions are JSON objects. Concatenating an empty object lets
        # PostgreSQL detoast once before the field reads. OFFSET 0 prevents
        # the planner from flattening this subquery into repeated reads.
        with db.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT CASE
                    WHEN %s::text IS NULL THEN
                        CASE WHEN data = '{{}}'::jsonb THEN NULL ELSE '{{}}' END
                    WHEN data ? 'bounds' THEN jsonb_build_object(
                        'step', data -> 'step',
                        'round', data #> ARRAY['rounds', %s::text],
                        'events', COALESCE(data #> ARRAY['events', %s::text], '[]'::jsonb),
                        'bounds', data -> 'bounds'
                    )::text
                    ELSE data::text
                END
                FROM (
                    SELECT data || '{{}}'::jsonb AS data
                    FROM {table} WHERE match_id = %s
                    OFFSET 0
                ) payload
                """,
                [key, key, key, match.pk],
            )
            row = cursor.fetchone()
        if not row or row[0] is None:
            return None
        data = json.loads(row[0])
        if number is None or "round" in data:
            return data
    else:
        data = MatchPositions.objects.using(alias).filter(
            match_id=match.pk,
        ).values_list("data", flat=True).first()

    if not data:
        return None
    if number is None:
        return {}
    rounds = data["rounds"]
    round_data = rounds.get(key)
    if round_data is None:
        return {"round": None}
    return {
        "step": data["step"],
        "round": round_data,
        "events": data.get("events", {}).get(key, []),
        "bounds": data["bounds"] if "bounds" in data else position_bounds(rounds),
    }
