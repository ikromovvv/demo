"""Run on macOS or Linux in services/core-api with a disposable, migrated local PostgreSQL DB and isolated cache.

DEMOLENS_BENCH_TEST=1 python manage.py shell < ../../scripts/bench-replay.py

The transaction rolls back test rows. Sequences can advance. RSS includes fixture creation.
"""

import gc
import hashlib
import json
import logging
import math
import os
import random
import resource
import statistics
import subprocess
import sys
import time

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from matches.models import Demo, DemoUpload, Match, MatchPositions, PlayerMatchStat, Round


def backend_cpu_seconds(pid):
    if sys.platform != "darwin":
        return None
    try:
        value = subprocess.check_output(["ps", "-p", str(pid), "-o", "time="], text=True).strip()
        total = 0.0
        for part in value.split(":"):
            total = total * 60 + float(part)
        return total
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None


@override_settings(ALLOWED_HOSTS=["testserver"])
def benchmark_positions():
    if os.environ.get("DEMOLENS_BENCH_TEST") != "1":
        raise RuntimeError("Set DEMOLENS_BENCH_TEST=1 for an isolated migrated database")
    if connection.vendor != "postgresql" or str(connection.settings_dict["HOST"]) not in {
        "127.0.0.1", "::1", "localhost",
    }:
        raise RuntimeError("The benchmark requires a local PostgreSQL database")

    logging.disable(logging.CRITICAL)
    with transaction.atomic():
        user_model = get_user_model()
        if user_model.objects.exists() or Demo.objects.exists():
            raise RuntimeError("The benchmark requires an empty database")

        rng = random.Random(440)
        players = [str(76561197960265729 + i) for i in range(10)]
        owner = user_model.objects.create_user("positions-benchmark", email="positions@example.test")
        other = user_model.objects.create_user("positions-other", email="positions-other@example.test")
        demo = Demo.objects.create(sha256="a" * 64, original_name="synthetic-positions.dem", size_bytes=0)
        DemoUpload.objects.create(user=owner, demo=demo)
        match = Match.objects.create(
            demo=demo, map_name="benchmark", rounds_played=30, tickrate=64,
            rating_formula="synthetic",
        )

        round_data, events, kills, rounds = {}, {}, [], []
        bounds = [math.inf, math.inf, -math.inf, -math.inf]
        for number in range(1, 31):
            start = number * 8000
            ticks = [start + i * 32 for i in range(240)]
            positions = {}
            for index, player in enumerate(players):
                start_x, start_y = rng.randrange(-2500, 2500), rng.randrange(-2500, 2500)
                samples = []
                death = 140 + index * 9 if index % 2 else 240
                for sample in range(240):
                    if sample > death:
                        samples.append(None)
                        continue
                    x = start_x + rng.randrange(-30, 31) + sample * (3 - index)
                    y = start_y + rng.randrange(-30, 31) - sample * (2 + index)
                    samples.append([x, y, (sample + index * 37) % 360, 100 if sample < death else 0, 64 * (index % 3)])
                    bounds = [min(bounds[0], x), min(bounds[1], y), max(bounds[2], x), max(bounds[3], y)]
                positions[player] = samples
                if death < len(ticks):
                    kills.append({"round": number, "tick": ticks[death], "attacker": players[index - 1],
                                  "victim": player, "weapon": "ak47", "headshot": index % 3 == 0})
            key = str(number)
            round_data[key] = {"t": ticks, "p": positions}
            events[key] = [
                {"tick": start + 640, "end": start + 1792, "kind": "smoke", "x": -171, "y": 425, "steamid": players[0]},
                {"tick": start + 701, "end": None, "kind": "flash", "x": -250, "y": 420, "steamid": players[2]},
                {"tick": start + 3800, "end": None, "kind": "plant", "x": 234, "y": -348, "steamid": players[4]},
                {"tick": start + 5900, "end": None, "kind": "defuse", "x": 234, "y": -348, "steamid": players[7]},
            ]
            rounds.append(Round(match=match, number=number, winner="CT", start_tick=start, end_tick=ticks[-1],
                                t_players=players[:5], ct_players=players[5:]))

        Round.objects.bulk_create(rounds)
        PlayerMatchStat.objects.bulk_create([
            PlayerMatchStat(match=match, steamid=player, name=f"Player {i}", rounds=30, kills=i, deaths=0, assists=0,
                            headshot_kills=0, damage=0, utility_damage=0, opening_kills=0, opening_deaths=0,
                            clutch_attempts=0, clutch_wins=0, rating_formula="synthetic")
            for i, player in enumerate(players)
        ])
        match.kills = kills
        match.save(update_fields=["kills"])
        fixture = {"step": 32, "rounds": round_data, "events": events, "bounds": bounds}
        try:
            from matches.positions import with_bounds
        except ImportError:
            pass
        else:
            fixture = with_bounds(fixture)
        MatchPositions.objects.create(match=match, data=fixture)
        del round_data, fixture, events, positions, samples, kills, rounds
        del match.kills
        gc.collect()

        url = f"/api/v1/matches/{match.pk}/positions"
        client = APIClient()
        client.force_authenticate(other)
        assert client.get(url, {"round": 21}).status_code == 404
        client.force_authenticate(owner)

        def request(round_number):
            result = client.get(url, {"round": round_number})
            if result.status_code != 200:
                raise RuntimeError(f"Round {round_number}: {result.status_code} {result.content[:512]!r}")
            return result.content

        def canonical(content):
            return json.dumps(json.loads(content), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

        for number in (1, 30, 17):
            request(number)

        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid()")
            pid = cursor.fetchone()[0]
        backend_cpu_before = backend_cpu_seconds(pid)
        latencies, responses = [], []
        cpu_start, wall_start = time.process_time(), time.perf_counter()
        for number in range(11, 31):
            start = time.perf_counter()
            responses.append(request(number))
            latencies.append(time.perf_counter() - start)
        wall_elapsed = time.perf_counter() - wall_start
        cpu_elapsed = time.process_time() - cpu_start
        backend_cpu_after = backend_cpu_seconds(pid)
        backend_cpu_ms = None
        if backend_cpu_before is not None and backend_cpu_after is not None:
            backend_cpu_ms = round(1000 * (backend_cpu_after - backend_cpu_before) / len(latencies), 3)

        queries = []

        def count_query(execute, sql, params, many, context):
            queries.append(sql)
            return execute(sql, params, many, context)

        with connection.execute_wrapper(count_query):
            reference = request(21)
        assert json.loads(reference)["bounds"] == bounds
        assert canonical(reference) == canonical(responses[10])
        modulus = 1 << (20 if sys.platform == "darwin" else 10)
        print(json.dumps({
            "schema": "positions-benchmark-v1",
            "requests": len(latencies),
            "response_digest_sha256": hashlib.sha256(b"\n".join(map(canonical, responses))).hexdigest(),
            "response_total_bytes": sum(map(len, responses)),
            "client_cpu_ms_per_request": round(1000 * cpu_elapsed / len(latencies), 3),
            "pg_backend_cpu_ms_per_request_ps": backend_cpu_ms,
            "median_ms": round(1000 * statistics.median(latencies), 3),
            "p95_ms": round(1000 * sorted(latencies)[math.ceil(.95 * len(latencies)) - 1], 3),
            "requests_per_s": round(len(latencies) / wall_elapsed, 3),
            "process_peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / modulus, 3),
            "sql_statements_per_request": len(queries),
        }, sort_keys=True))
        transaction.set_rollback(True)


benchmark_positions()
