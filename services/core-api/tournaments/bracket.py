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
    size = size_for(len(seeded))
    order = seed_order(size)
    pick = lambda seed: seeded[seed - 1] if seed <= len(seeded) else None
    return [(order[i], order[i + 1], pick(order[i]), pick(order[i + 1])) for i in range(0, size, 2)]
