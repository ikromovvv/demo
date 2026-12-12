"""Quirks found by checking parsed stats against FACEIT's own numbers on real demos."""
from demolens_parser.extract import UNKNOWN, _drop_bot_control
from demolens_parser.schema import CT, T, Damage, Kill


def kill(tick, victim, attacker, weapon="ak47", rnd=1):
    return Kill(tick=tick, round=rnd, victim=victim, victim_team=CT, attacker=attacker, attacker_team=T, weapon=weapon)


def hurt(tick, victim, attacker, weapon="ak47", rnd=1, hp=30):
    return Damage(tick=tick, round=rnd, victim=victim, victim_team=CT, attacker=attacker, attacker_team=T,
                  health_damage=hp, weapon=weapon)


def test_dead_players_bot_takeover_is_dropped():
    # "me" dies at 100, then the demo credits a gun kill, damage and a second death to "me" (a taken-over bot).
    kills = [kill(100, "me", "e1"), kill(200, "e2", "me"), kill(300, "me", "e3")]
    damages = [hurt(150, "e2", "me"), hurt(250, "me", "e3")]
    w: list[str] = []
    k, d = _drop_bot_control(kills, damages, w)
    assert [x.tick for x in k] == [100]
    assert d == []
    assert w and "bot takeover" in w[0]


def test_utility_kill_after_own_death_still_counts():
    kills = [kill(100, "me", "e1"), kill(200, "e2", "me", weapon="inferno")]
    k, _ = _drop_bot_control(kills, [], [])
    assert len(k) == 2


def test_same_tick_trade_and_other_rounds_are_untouched():
    kills = [kill(100, "me", "e1"), kill(100, "e1", "me"), kill(900, "me", "e1", rnd=2), kill(950, "e2", "me", rnd=2)]
    k, _ = _drop_bot_control(kills, [], [])
    assert [x.tick for x in k] == [100, 100, 900]  # round 2: the kill after my death goes; round 1 trade stays


def test_unresolved_victims_are_kept_and_never_a_death():
    kills = [Kill(tick=5, round=1, victim=f"{UNKNOWN}5", victim_team=CT, attacker="me", attacker_team=T, weapon="ak47")]
    k, _ = _drop_bot_control(kills, [], [])
    assert len(k) == 1
