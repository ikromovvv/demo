"""Pure bracket maths, no database: seeding order and round count for a single-elimination bracket."""
from __future__ import annotations

import math
import random


def size_for(n: int) -> int:
    """Smallest power of two that holds n players."""
    return 1 << max(1, math.ceil(math.log2(max(n, 2))))


def seed_order(size: int) -> list[int]:
    """Standard seeding: seed 1 meets the lowest seed first and the top seeds can only meet in the final. [1,8,4,5,2,7,3,6] for 8."""
    order = [1]
    while len(order) < size:
        total = len(order) * 2 + 1
        order = [x for s in order for x in (s, total - s)]
    return order


def first_round(players: list, rng: random.Random | None = None) -> list[tuple]:
    """Shuffle players into seeds, then pair them by the standard order. Seeds beyond the player count are byes (None).
    Returns [(seed_a, seed_b, player_a, player_b)] for round 1; with more than half of the bracket filled no two byes ever meet."""
    rng = rng or random.Random()
    seeded = list(players)
    rng.shuffle(seeded)  # no rating to seed by yet: a random draw
    return pairs_by_seed(seeded)


def pairs_by_seed(seeded: list) -> list[tuple]:
    """Round 1 for players already listed in seed order (seed 1 first): the same shape as first_round, with no draw."""
    size = size_for(len(seeded))
    order = seed_order(size)
    pick = lambda seed: seeded[seed - 1] if seed <= len(seeded) else None
    return [(order[i], order[i + 1], pick(order[i]), pick(order[i + 1])) for i in range(0, size, 2)]


# ---- Double elimination routing. `k` = number of winners-bracket rounds (bracket size 2**k, at least 4).
# Losers rounds come in pairs: 2j-1 (survivors meet each other) and 2j (they meet the players dropping from winners round j+1).
# Every target is (stage, round, slot, side) with side 0 = player a, 1 = player b.

def lb_rounds(k: int) -> int:
    return 2 * (k - 1)


def lb_slots(k: int, rnd: int) -> int:
    return (2 ** k) >> ((rnd + 1) // 2 + 1)


def winner_target(stage: str, rnd: int, slot: int, k: int) -> tuple[str, int, int, int]:
    if stage == "winners":
        return ("winners", rnd + 1, slot // 2, slot % 2) if rnd < k else ("final", 1, 0, 0)
    if rnd % 2 == 1:
        return "losers", rnd + 1, slot, 0
    return ("losers", rnd + 1, slot // 2, slot % 2) if rnd < lb_rounds(k) else ("final", 1, 0, 1)


def loser_target(rnd: int, slot: int, k: int) -> tuple[str, int, int, int]:
    """Where the loser of a winners-bracket match drops. The drop order flips every other round to put off rematches."""
    if rnd == 1:
        return "losers", 1, slot // 2, slot % 2
    j = rnd - 1
    n = lb_slots(k, 2 * j)
    return "losers", 2 * j, (n - 1 - slot if j % 2 else slot), 1


# ---- Group stage

def group_count(n: int) -> int:
    return 2 if n < 12 else 4 if n < 24 else 8


def split_groups(players: list, rng: random.Random) -> list[list]:
    order = players[:]
    rng.shuffle(order)
    g = group_count(len(order))
    return [order[i::g] for i in range(g)]


def round_robin(players: list) -> list[list[tuple]]:
    """Circle method: every pair once, nobody twice in a round. With an odd count one player rests each round."""
    ring = players + ([None] if len(players) % 2 else [])
    rounds = []
    for _ in range(len(ring) - 1):
        half = len(ring) // 2
        rounds.append([(a, b) for a, b in zip(ring[:half], reversed(ring[half:])) if a is not None and b is not None])
        ring = [ring[0], ring[-1], *ring[1:-1]]
    return rounds


def standings(players: list, results: list[tuple], seed: dict) -> list[tuple]:
    """[(player, wins, losses)], best first. results = [(winner, loser)]. Ties: wins among the tied players, then the draw."""
    wins = {p: sum(w == p for w, _ in results) for p in players}
    losses = {p: sum(l == p for _, l in results) for p in players}

    def key(p):
        tied = {q for q in players if wins[q] == wins[p]}
        return -wins[p], -sum(w == p and l in tied for w, l in results), seed.get(p, 999)

    return [(p, wins[p], losses[p]) for p in sorted(players, key=key)]


def playoff_pairs(tables: list[list]) -> list[tuple]:
    """Winner of one group against the runner-up of its neighbour; the two from one group land in opposite halves."""
    g = len(tables)
    return ([(tables[i][0], tables[i + 1][1]) for i in range(0, g, 2)]
            + [(tables[i + 1][0], tables[i][1]) for i in range(0, g, 2)])
