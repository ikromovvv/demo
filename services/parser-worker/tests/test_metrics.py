import json

from demolens_parser.extract import _sid, _team, assign_round
from demolens_parser.metrics import compute_player_stats
from demolens_parser.pipeline import analyze


def test_basic_counts(match):
    s = compute_player_stats(match)
    a1 = s["a1"]
    assert (a1.kills, a1.deaths, a1.assists) == (5, 1, 0)
    assert a1.headshot_kills == 2 and a1.hs_pct == 40.0
    assert a1.kd == 5.0
    assert s["b5"].kills == 4 and s["b5"].deaths == 1


def test_adr_caps_overkill(match):
    a1 = compute_player_stats(match)["a1"]
    # 448 AWP hit counts as 100; 5 x 100 over 2 rounds
    assert a1.damage == 500
    assert a1.adr == 250.0


def test_kast_counts_trades(match):
    s = compute_player_stats(match)
    assert s["a1"].kast_pct == 100.0  # round 2: died but traded by a2 within 5s
    assert s["b1"].kast_pct == 50.0  # round 1 died untraded, round 2 got a kill


def test_opening_duels(match):
    s = compute_player_stats(match)
    assert s["a1"].opening_kills == 1 and s["a1"].opening_deaths == 1
    assert s["a1"].entry_success_pct == 50.0
    assert s["b1"].opening_deaths == 1 and s["b1"].opening_kills == 1


def test_multikills_and_clutches(match):
    s = compute_player_stats(match)
    assert s["a1"].multi_kills["5k"] == 1
    assert s["b5"].multi_kills["4k"] == 1
    assert (s["b5"].clutch_attempts, s["b5"].clutch_wins) == (2, 1)  # 1v5 lost, 1v4 won
    assert (s["a5"].clutch_attempts, s["a5"].clutch_wins) == (1, 0)


def test_unavailable_is_none_not_zero(match):
    s = compute_player_stats(match)
    no_kills = s["b2"]
    assert no_kills.kills == 0 and no_kills.hs_pct is None
    assert s["a1"].rating is not None and s["a1"].rating_formula == "hltv_1_0"


def test_contract_is_json_serializable(match):
    out = analyze(match)
    json.dumps(out)
    assert out["match"]["side_round_wins"] == {"T": 1, "CT": 1}
    assert out["players"][0]["steamid"] == "a1"
    t = {x["start_side"]: x for x in out["match"]["teams"]}
    assert (t["T"]["score"], t["CT"]["score"]) == (1, 1)
    assert t["T"]["name"] == "Team A" and t["T"]["players"] == ["a1", "a2", "a3", "a4", "a5"]
    assert out["match"]["duration_seconds"] == round((4000 - 1000) / 64)


def test_assign_round():
    starts = [100, 500, 900]
    assert assign_round(50, starts) == 0
    assert assign_round(100, starts) == 1
    assert assign_round(899, starts) == 2
    assert assign_round(5000, starts) == 3


def test_normalizers():
    assert _team(2) == "T" and _team(3) == "CT" and _team("CT") == "CT" and _team(None) is None
    assert _sid(76561198000000000) == "76561198000000000"
    assert _sid(0) is None and _sid(None) is None
