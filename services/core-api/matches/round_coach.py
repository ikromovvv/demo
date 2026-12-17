"""Evidence for one player's rounds from the stored parser events."""
from collections import defaultdict
from math import isfinite

EARLY_DEATH_S = 25


def _player_kills(match, steamid, rounds):
    """Yield validated death events that involve this player, with round-relative time."""
    if not steamid or not isinstance(match.kills, list):
        return

    rate = match.tickrate
    timed = isinstance(rate, (int, float)) and not isinstance(rate, bool) and isfinite(rate) and rate > 0
    for event in match.kills:
        if not isinstance(event, dict):
            continue
        if steamid not in (event.get("victim"), event.get("attacker"), event.get("assister")):
            continue
        number, tick = event.get("round"), event.get("tick")
        if type(number) is not int or type(tick) is not int or tick < 0:
            continue
        played = rounds.get(number)
        if played is None or not played.start_tick <= tick <= played.end_tick:
            continue
        seconds = (tick - played.start_tick) / rate if timed else None
        yield event, number, tick, seconds if seconds is not None and isfinite(seconds) else None


def early_death_rounds(match, steamid, rounds):
    return {
        number for event, number, _, seconds in _player_kills(match, steamid, {r.number: r for r in rounds})
        if event.get("victim") == steamid and seconds is not None and seconds <= EARLY_DEATH_S
    }


def _roster_side(played, steamid):
    on_t = isinstance(played.t_players, list) and steamid in played.t_players
    on_ct = isinstance(played.ct_players, list) and steamid in played.ct_players
    if on_t == on_ct:
        return None
    return "T" if on_t else "CT"


def _event_kind(event, steamid, played):
    attacker, victim = event.get("attacker"), event.get("victim")
    if victim == steamid:
        # Even a world death or a team kill is evidence of the player's death.
        return "death"
    if not (isinstance(attacker, str) and attacker and isinstance(victim, str) and victim):
        return None
    if victim == attacker or victim.startswith("unknown:"):
        return None
    attacker_team = event.get("attacker_team") or _roster_side(played, attacker)
    victim_team = event.get("victim_team") or _roster_side(played, victim)
    if (attacker_team, victim_team) not in (("T", "CT"), ("CT", "T")):
        return None
    if attacker == steamid:
        return "kill"
    if event.get("assister") == steamid:
        # Reject assists contradicted by the stored round roster. Older rounds have empty rosters.
        if _roster_side(played, steamid) == victim_team:
            return None
        return "assist"
    return None


def round_evidence(match, steamid, rounds_list):
    rounds = {played.number: played for played in rounds_list}
    events = defaultdict(list)
    counts = defaultdict(int)
    early = set()
    seen = set()
    for event, number, tick, seconds in _player_kills(match, steamid, rounds):
        kind = _event_kind(event, steamid, rounds[number])
        if kind is None:
            continue
        # Different victims can be eliminated on the same tick.
        event_key = (number, tick, event["victim"], kind)
        if event_key in seen:
            continue
        seen.add(event_key)
        events[number].append({"kind": kind, "tick": tick, "seconds": round(seconds, 3) if seconds is not None else None})
        if kind == "kill":
            counts[number] += 1
        if kind == "death" and seconds is not None and seconds <= EARLY_DEATH_S:
            early.add(number)

    analysis = []
    for number in sorted(rounds):
        observed = sorted(events[number], key=lambda event: (event["tick"], event["kind"]))
        review = "insufficient"
        if number in early:
            review = "early_death"
        elif counts[number] >= 2:
            review = "multi_kill"
        elif observed:
            review = "review"
        analysis.append({"round": number, "events": observed, "review": review})
    return analysis, early
