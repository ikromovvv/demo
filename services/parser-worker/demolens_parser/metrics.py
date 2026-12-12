"""Pure metric computation. Every formula is documented in docs/METRICS.md.

Rule (spec §5.4): a metric that cannot be computed reliably is returned as None
("unavailable"), never silently estimated.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Optional

from .schema import CT, T, Kill, MatchData, Round

TRADE_WINDOW_SECONDS = 5.0
UTILITY_WEAPONS = {"hegrenade", "inferno", "molotov", "incgrenade"}
RATING_FORMULA = "hltv_1_0"  # labeled per spec: formulas must never be mixed silently


@dataclass
class PlayerStats:
    steamid: str
    name: str
    rounds: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    team_kills: int = 0
    headshot_kills: int = 0
    damage: int = 0
    utility_damage: int = 0
    kast_rounds: int = 0
    opening_kills: int = 0
    opening_deaths: int = 0
    multi_kills: dict = field(default_factory=lambda: {"1k": 0, "2k": 0, "3k": 0, "4k": 0, "5k": 0})
    clutch_attempts: int = 0
    clutch_wins: int = 0
    # derived
    kd: Optional[float] = None
    adr: Optional[float] = None
    hs_pct: Optional[float] = None
    kast_pct: Optional[float] = None
    entry_success_pct: Optional[float] = None
    rating: Optional[float] = None
    rating_formula: str = RATING_FORMULA

    def to_dict(self) -> dict:
        return asdict(self)


def _round_of(rounds: list[Round], n: int) -> Optional[Round]:
    return next((r for r in rounds if r.number == n), None)


def _team_in_round(rnd: Round, steamid: str) -> Optional[str]:
    if steamid in rnd.t_players:
        return T
    if steamid in rnd.ct_players:
        return CT
    return None


def capped_damage(match: MatchData) -> dict[tuple[int, str], dict[str, int]]:
    """Per (round, attacker) -> {"total", "utility"} enemy damage, capped at the victim's
    remaining HP (100 at round start) so overkill (e.g. AWP 448) does not inflate ADR."""
    hp: dict[tuple[int, str], int] = defaultdict(lambda: 100)
    out: dict[tuple[int, str], dict[str, int]] = defaultdict(lambda: {"total": 0, "utility": 0})
    for d in sorted(match.damages, key=lambda x: x.tick):
        key = (d.round, d.victim)
        dealt = max(0, min(d.health_damage, hp[key]))
        hp[key] -= dealt
        if d.attacker is None or d.attacker == d.victim or d.attacker_team == d.victim_team:
            continue
        bucket = out[(d.round, d.attacker)]
        bucket["total"] += dealt
        if d.weapon in UTILITY_WEAPONS:
            bucket["utility"] += dealt
    return out


def _was_traded(death: Kill, round_kills: list[Kill], tick_window: float) -> bool:
    """Victim was traded if their killer died to the victim's team within the window."""
    if death.attacker is None or death.attacker == death.victim:
        return False
    return any(
        k.victim == death.attacker
        and k.attacker_team == death.victim_team
        and 0 <= k.tick - death.tick <= tick_window
        for k in round_kills
    )


def _clutches(rnd: Round, round_kills: list[Kill]) -> dict[str, int]:
    """Returns {steamid: X} for each player who was last alive on their team facing X>=1 enemies."""
    alive = {T: set(rnd.t_players), CT: set(rnd.ct_players)}
    found: dict[str, int] = {}
    for k in sorted(round_kills, key=lambda x: x.tick):
        alive.get(k.victim_team, set()).discard(k.victim)
        for team, enemy in ((T, CT), (CT, T)):
            if len(alive[team]) == 1 and alive[enemy]:
                (last,) = tuple(alive[team])
                found.setdefault(last, len(alive[enemy]))
    return found


def compute_player_stats(match: MatchData) -> dict[str, PlayerStats]:
    names = {p.steamid: p.name for p in match.players}
    stats: dict[str, PlayerStats] = {sid: PlayerStats(sid, n) for sid, n in names.items()}

    def get(sid: str) -> PlayerStats:
        if sid not in stats:
            stats[sid] = PlayerStats(sid, names.get(sid, sid))
        return stats[sid]

    dmg = capped_damage(match)
    trade_ticks = TRADE_WINDOW_SECONDS * match.tickrate
    kills_by_round: dict[int, list[Kill]] = defaultdict(list)
    for k in match.kills:
        kills_by_round[k.round].append(k)

    for rnd in match.rounds:
        rk = sorted(kills_by_round.get(rnd.number, []), key=lambda x: x.tick)
        participants = set(rnd.t_players) | set(rnd.ct_players)
        enemy_kills = [k for k in rk if k.is_enemy_kill]
        per_round_kills: dict[str, int] = defaultdict(int)
        for k in rk:
            if k.is_enemy_kill:
                s = get(k.attacker)
                s.kills += 1
                s.headshot_kills += int(k.headshot)
                per_round_kills[k.attacker] += 1
            elif k.attacker and k.attacker != k.victim and k.attacker_team == k.victim_team:
                get(k.attacker).team_kills += 1
            if not k.victim.startswith("unknown:"):  # unresolved victim: a kill for the attacker, no known death
                get(k.victim).deaths += 1
            if k.assister and k.assister != k.victim:
                get(k.assister).assists += 1

        if enemy_kills:
            first = enemy_kills[0]
            get(first.attacker).opening_kills += 1
            if not first.victim.startswith("unknown:"):
                get(first.victim).opening_deaths += 1

        dead = {k.victim for k in rk}
        for sid in participants:
            s = get(sid)
            s.rounds += 1
            d = dmg.get((rnd.number, sid), {"total": 0, "utility": 0})
            s.damage += d["total"]
            s.utility_damage += d["utility"]
            n = per_round_kills.get(sid, 0)
            if n:
                s.multi_kills[f"{min(n, 5)}k"] += 1
            got_kill = n > 0
            got_assist = any(k.assister == sid and k.is_enemy_kill for k in rk)
            survived = sid not in dead
            traded = any(k.victim == sid and _was_traded(k, rk, trade_ticks) for k in rk)
            if got_kill or got_assist or survived or traded:
                s.kast_rounds += 1

        for sid, _x in _clutches(rnd, rk).items():
            s = get(sid)
            s.clutch_attempts += 1
            if rnd.winner is not None and _team_in_round(rnd, sid) == rnd.winner:
                s.clutch_wins += 1

    for s in stats.values():
        _derive(s)
    return stats


def _derive(s: PlayerStats) -> None:
    s.kd = round(s.kills / max(s.deaths, 1), 2)
    s.hs_pct = round(100 * s.headshot_kills / s.kills, 1) if s.kills else None
    if s.rounds:
        s.adr = round(s.damage / s.rounds, 1)
        s.kast_pct = round(100 * s.kast_rounds / s.rounds, 1)
        s.rating = hltv_rating_1(s)
    duels = s.opening_kills + s.opening_deaths
    s.entry_success_pct = round(100 * s.opening_kills / duels, 1) if duels else None


def hltv_rating_1(s: PlayerStats) -> Optional[float]:
    """HLTV Rating 1.0 (publicly documented formula). Labeled via rating_formula."""
    if not s.rounds:
        return None
    r = s.rounds
    kill_rating = s.kills / r / 0.679
    survival_rating = (r - s.deaths) / r / 0.317
    mk = s.multi_kills
    rmk = (mk["1k"] + 4 * mk["2k"] + 9 * mk["3k"] + 16 * mk["4k"] + 25 * mk["5k"]) / r / 1.277
    return round((kill_rating + 0.7 * survival_rating + rmk) / 2.7, 2)


def team_scores(match: MatchData) -> dict[str, int]:
    """Rounds won by the side that *started* as T vs CT is not tracked here; this returns
    per-side round wins. Team identity across halves comes from the core API roster."""
    out = {T: 0, CT: 0}
    for r in match.rounds:
        if r.winner in out:
            out[r.winner] += 1
    return out
