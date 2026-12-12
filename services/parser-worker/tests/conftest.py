"""Synthetic 2-round match with hand-computed expected values.

Round 1 (T win): a1 kills b1..b5 (ACE). First hit on b1 is a 448-damage AWP shot (overkill).
Round 2 (CT win): b1 opens on a1, a2 trades b1 within 100 ticks, T kill b2..b4,
then b5 clutches 1v4 (wallbang + noscope included).
"""
import pytest

from demolens_parser.schema import CT, T, Damage, Kill, MatchData, Player, Round

TS = [f"a{i}" for i in range(1, 6)]
CTS = [f"b{i}" for i in range(1, 6)]


def k(tick, rnd, attacker, victim, **kw):
    at = T if attacker in TS else CT
    vt = T if victim in TS else CT
    return Kill(tick=tick, round=rnd, victim=victim, victim_team=vt, attacker=attacker, attacker_team=at, **kw)


def dmg(tick, rnd, attacker, victim, amount, weapon="ak47"):
    at = T if attacker in TS else CT
    vt = T if victim in TS else CT
    return Damage(tick, rnd, victim, vt, attacker, at, amount, weapon)


@pytest.fixture
def match() -> MatchData:
    rounds = [
        Round(1, 1000, 1600, T, "t_win", list(TS), list(CTS)),
        Round(2, 3000, 4000, CT, "ct_win", list(TS), list(CTS)),
    ]
    kills = [
        k(1100, 1, "a1", "b1", headshot=True, weapon="awp"),
        k(1200, 1, "a1", "b2", headshot=True),
        k(1300, 1, "a1", "b3"),
        k(1400, 1, "a1", "b4"),
        k(1500, 1, "a1", "b5"),
        k(3100, 2, "b1", "a1"),
        k(3200, 2, "a2", "b1"),
        k(3300, 2, "a3", "b2"),
        k(3400, 2, "a4", "b3"),
        k(3500, 2, "a5", "b4"),
        k(3600, 2, "b5", "a2", penetrated=1),
        k(3700, 2, "b5", "a3", noscope=True, weapon="awp"),
        k(3800, 2, "b5", "a4"),
        k(3900, 2, "b5", "a5"),
    ]
    damages = [dmg(1100, 1, "a1", "b1", 448, "awp")] + [
        dmg(t, 1, "a1", v, 100) for t, v in ((1200, "b2"), (1300, "b3"), (1400, "b4"), (1500, "b5"))
    ] + [dmg(x.tick, 2, x.attacker, x.victim, 100) for x in kills if x.round == 2]
    players = [Player(s, s.upper()) for s in TS + CTS]
    return MatchData("de_mirage", 64.0, players, rounds, kills, damages)
