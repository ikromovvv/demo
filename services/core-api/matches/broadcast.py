"""Event snapshots for the video overlay. Team order follows the initial rosters."""
from collections import defaultdict


def timeline(match, steamid):
    teams = [set(team.get("players", [])) for team in match.teams]
    score = [0, 0] if len(teams) == 2 and all(teams) else None
    events = defaultdict(list)
    for event in sorted(match.kills, key=lambda item: item["tick"]):
        events[event["round"]].append(event)
    snapshots = []
    kills = deaths = assists = 0

    def record(tick, rnd):
        snapshots.append({"tick": tick, "round": rnd.number, "start_tick": rnd.start_tick,
                          "score": score.copy() if score is not None else None,
                          "k": kills, "d": deaths, "a": assists})

    for rnd in match.rounds.order_by("number"):
        record(rnd.start_tick, rnd)
        for event in events[rnd.number]:
            if (event.get("attacker") == steamid and event.get("victim") != steamid
                    and event.get("attacker_team") and event.get("attacker_team") != event.get("victim_team")):
                kills += 1
            if event.get("victim") == steamid:
                deaths += 1
            elif event.get("assister") == steamid:
                assists += 1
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
