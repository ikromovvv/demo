"""Event snapshots for the video overlay. Team order follows the initial rosters."""
from collections import defaultdict


def _side(player, reported, t_players, ct_players):
    if not isinstance(player, str) or not player or player.startswith("unknown:"):
        return None
    on_t, on_ct = player in t_players, player in ct_players
    if on_t and on_ct:
        return None
    roster_side = "T" if on_t else "CT" if on_ct else None
    if not reported:
        return roster_side
    if reported in ("T", "CT") and (roster_side is None or reported == roster_side):
        return reported
    return None


def timeline(match, steamid):
    teams = [set(team.get("players", [])) for team in match.teams]
    score = [0, 0] if len(teams) == 2 and all(teams) and not teams[0] & teams[1] else None
    events = defaultdict(list)
    for event in sorted(match.kills, key=lambda item: item["tick"]):
        events[event["round"]].append(event)
    snapshots = []
    totals = {"k": 0, "d": 0, "a": 0}
    # The renderer displays missing counters as dashes. A doubtful event makes
    # its running total unknown for the rest of the match.
    uncertain = set()
    participated = False

    def record(tick, rnd):
        snapshots.append({"tick": tick, "round": rnd.number, "start_tick": rnd.start_tick,
                          "score": score.copy() if score is not None else None,
                          **{stat: total for stat, total in totals.items()
                             if participated and stat not in uncertain}})

    for rnd in match.rounds.order_by("number"):
        t_players, ct_players = set(rnd.t_players), set(rnd.ct_players)
        player_team = _side(steamid, None, t_players, ct_players)
        participated |= player_team is not None
        record(rnd.start_tick, rnd)
        for event in events[rnd.number]:
            attacker, victim = event.get("attacker"), event.get("victim")
            if victim == steamid:
                participated = True
                totals["d"] += 1
            elif attacker != victim and steamid in (attacker, event.get("assister")):
                attacker_team = _side(attacker, event.get("attacker_team"), t_players, ct_players)
                victim_team = _side(victim, event.get("victim_team"), t_players, ct_players)
                is_kill = attacker == steamid
                stat = "k" if is_kill else "a"
                participated |= is_kill and attacker_team is not None
                if not attacker_team or not victim_team:
                    uncertain.add(stat)
                elif attacker_team != victim_team:
                    if is_kill or player_team == attacker_team:
                        totals[stat] += 1
                    elif player_team is None:
                        uncertain.add(stat)
            record(event["tick"], rnd)

        if score is not None:
            winners = {"T": rnd.t_players, "CT": rnd.ct_players}.get(rnd.winner, [])
            owners = [i for i, team in enumerate(teams) if team.intersection(winners)]
            if len(owners) == 1:
                score[owners[0]] += 1
            else:
                score = None
        record(max([rnd.end_tick, *(e["tick"] for e in events[rnd.number])]), rnd)
    return sorted(snapshots, key=lambda snapshot: snapshot["tick"])
