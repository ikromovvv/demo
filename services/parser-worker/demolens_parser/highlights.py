"""Rule-based highlight detection (spec §5.5). Deterministic and evidence-referenced:
every highlight lists the kill ticks that justify it. Thresholds are configurable."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field

from .metrics import _clutches, _team_in_round
from .schema import Kill, MatchData

DEFAULT_RULES = {
    "multi_kill_window_seconds": 10.0,  # "Multi Kill": >=2 kills inside this window
    "clutch_min_enemies": 1,  # 1vX with X >= this
    "highlight_padding_seconds": 3.0,  # clip padding before first / after last evidence tick
}


@dataclass
class Highlight:
    type: str  # ace | 4k | 3k | clutch | wallbang | noscope | entry_frag | multi_kill | round_winner
    round: int
    player: str
    start_tick: int
    end_tick: int
    label: str
    evidence_ticks: list[int] = field(default_factory=list)
    detector: str = "rules-v2"

    def to_dict(self) -> dict:
        return asdict(self)


def _hl(type_, rnd, player, kills: list[Kill], label, pad) -> Highlight:
    ticks = [k.tick for k in kills]
    return Highlight(type_, rnd, player, max(0, min(ticks) - pad), max(ticks) + pad, label, ticks)


def detect_highlights(match: MatchData, rules: dict | None = None) -> list[Highlight]:
    cfg = {**DEFAULT_RULES, **(rules or {})}
    pad = int(cfg["highlight_padding_seconds"] * match.tickrate)
    window = cfg["multi_kill_window_seconds"] * match.tickrate
    out: list[Highlight] = []
    by_round: dict[int, list[Kill]] = defaultdict(list)
    for k in match.kills:
        by_round[k.round].append(k)

    for rnd in match.rounds:
        # Stats may count exit frags. Highlight classification uses the active round only.
        rk = sorted((k for k in by_round.get(rnd.number, []) if rnd.start_tick <= k.tick <= rnd.end_tick),
                    key=lambda k: k.tick)
        enemy = [k for k in rk if k.is_enemy_kill]
        per_player: dict[str, list[Kill]] = defaultdict(list)
        for k in enemy:
            per_player[k.attacker].append(k)

        for sid, ks in per_player.items():
            n = len(ks)
            opponents = rnd.ct_players if _team_in_round(rnd, sid) == "T" else rnd.t_players
            if len({k.victim for k in ks} & set(opponents)) >= 5:
                out.append(_hl("ace", rnd.number, sid, ks, "ACE", pad))
            elif n == 4:
                out.append(_hl("4k", rnd.number, sid, ks, "4K", pad))
            elif n == 3:
                out.append(_hl("3k", rnd.number, sid, ks, "3K", pad))
            # quick multi-kill: densest burst of >=2 kills inside the window
            best: list[Kill] = []
            for i in range(n):
                burst = [k for k in ks[i:] if k.tick - ks[i].tick <= window]
                if len(burst) > len(best):
                    best = burst
            if len(best) >= 2 and n < 3:
                out.append(_hl("multi_kill", rnd.number, sid, best, f"{len(best)} kills in {cfg['multi_kill_window_seconds']:.0f}s", pad))

        for k in enemy:
            if k.penetrated > 0:
                out.append(_hl("wallbang", rnd.number, k.attacker, [k], f"Wallbang ({k.weapon})", pad))
            if k.noscope:
                out.append(_hl("noscope", rnd.number, k.attacker, [k], f"No-scope ({k.weapon})", pad))

        if enemy:
            out.append(_hl("entry_frag", rnd.number, enemy[0].attacker, [enemy[0]], "Entry frag", pad))
            if rnd.winner:
                alive = set(rnd.ct_players if rnd.winner == "T" else rnd.t_players)
                for k in rk:
                    if k.victim not in alive:
                        continue
                    alive.remove(k.victim)
                    if not alive:
                        if k.is_enemy_kill and k.attacker_team == rnd.winner:
                            out.append(_hl("round_winner", rnd.number, k.attacker, [k], "Round-winning kill", pad))
                        break

        for sid, x in _clutches(rnd, rk).items():
            if x < cfg["clutch_min_enemies"] or rnd.winner is None:
                continue
            if _team_in_round(rnd, sid) != rnd.winner:
                continue
            ks = per_player.get(sid)
            if ks:
                out.append(_hl("clutch", rnd.number, sid, ks, f"Clutch 1v{x}", pad))

    out.sort(key=lambda h: (h.round, h.start_tick))
    return out
