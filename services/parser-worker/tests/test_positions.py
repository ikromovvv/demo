import pandas as pd

from demolens_parser.extract import POSITION_STEP, sample_positions
from demolens_parser.schema import Round


class FakeParser:
    def __init__(self, rows):
        self.rows, self.asked = rows, None

    def parse_ticks(self, props, ticks):
        self.asked = ticks
        return pd.DataFrame([r for r in self.rows if r["tick"] in set(ticks)])


def row(tick, sid, x, y, yaw=10.0, hp=100.0):
    return {"tick": tick, "steamid": sid, "X": x, "Y": y, "yaw": yaw, "health": hp}


def test_samples_every_step_inside_live_rounds_and_drops_strangers_and_nans():
    rnd = Round(number=1, start_tick=100, end_tick=100 + 2 * POSITION_STEP, winner="T", t_players=["1"], ct_players=["2"])
    rows = [row(100, "1", 1.4, 2.6), row(100, "2", -5, 5), row(100, "999", 0, 0),  # 999 is nobody in the match
            row(100 + POSITION_STEP, "1", 3, 4, hp=0.0), row(100 + POSITION_STEP, "2", float("nan"), 1)]
    out = sample_positions(FakeParser(rows), [rnd], {"1", "2"})
    r = out["rounds"]["1"]
    assert r["t"] == [100, 100 + POSITION_STEP, 100 + 2 * POSITION_STEP]
    assert r["p"]["1"] == [[1, 3, 10, 100], [3, 4, 10, 0], None]  # rounded to ints; dead keeps hp 0; missing tick is None
    assert r["p"]["2"] == [[-5, 5, 10, 100], None, None]  # NaN position is not invented
    assert "999" not in r["p"]


def test_no_rounds_gives_nothing():
    assert sample_positions(FakeParser([]), [], set()) == {}


def test_events_utility_and_bomb():
    from demolens_parser.extract import sample_events

    rnd = Round(number=1, start_tick=100, end_tick=900, winner="T", t_players=["1"], ct_players=["2"])
    samples = {"rounds": {"1": {"t": [100, 132, 164], "p": {"1": [[5, 6, 0, 100], [7, 8, 0, 100], [9, 10, 0, 100]], "2": [None] * 3}}}}

    class P:
        data = {
            "smokegrenade_detonate": [{"entityid": 7, "tick": 150, "user_steamid": "1", "x": 11.6, "y": 2.2}],
            "smokegrenade_expired": [{"entityid": 7, "tick": 400, "user_steamid": "1", "x": 11.6, "y": 2.2}],
            "flashbang_detonate": [{"entityid": 8, "tick": 160, "user_steamid": "1", "x": 1, "y": 2}, {"entityid": 9, "tick": 5000, "user_steamid": "1", "x": 1, "y": 2}],
            "bomb_planted": [{"tick": 164, "user_steamid": "1", "site": 1}],
            "bomb_exploded": [{"tick": 800, "user_steamid": "1", "site": 1}],
        }

        def parse_event(self, name):
            if name not in self.data:
                raise ValueError("no such event")
            return pd.DataFrame(self.data[name])

    ev = sample_events(P(), [rnd], samples)["1"]
    kinds = [(e["kind"], e["tick"], e["end"]) for e in ev]
    assert ("smoke", 150, 400) in kinds and ("flash", 160, None) in kinds
    assert all(e["tick"] != 5000 for e in ev)  # outside a live round
    plant = next(e for e in ev if e["kind"] == "plant")
    assert (plant["x"], plant["y"]) == (9, 10)  # the planter's nearest sample
    boom = next(e for e in ev if e["kind"] == "explode")
    assert (boom["x"], boom["y"]) == (9, 10)  # explodes where it was planted
    assert [e["tick"] for e in ev] == sorted(e["tick"] for e in ev)


def test_utility_stats_counts_throws_and_splits_blinds_by_side():
    from demolens_parser.extract import utility_stats

    rnd = Round(number=1, start_tick=100, end_tick=900, winner="T", t_players=["1", "3"], ct_players=["2"])
    events = {"1": [{"kind": "flash", "steamid": "1", "tick": 150}, {"kind": "smoke", "steamid": "1", "tick": 160},
                    {"kind": "flash", "steamid": "1", "tick": 170}]}

    class P:
        def parse_event(self, name):
            assert name == "player_blind"
            return pd.DataFrame([
                {"attacker_steamid": "1", "user_steamid": "2", "blind_duration": 2.5, "tick": 150},   # enemy
                {"attacker_steamid": "1", "user_steamid": "3", "blind_duration": 1.2, "tick": 150},   # teammate
                {"attacker_steamid": "1", "user_steamid": "1", "blind_duration": 0.8, "tick": 170},   # self is a separate bucket
                {"attacker_steamid": "1", "user_steamid": "2", "blind_duration": 0.2, "tick": 170},   # too short, ignored
                {"attacker_steamid": "1", "user_steamid": "2", "blind_duration": 3.0, "tick": 5000},  # outside a live round
            ])

    u = utility_stats(P(), [rnd], events)["1"]
    assert (u["flashes"], u["smokes"]) == (2, 1)
    assert (u["enemies_blinded"], u["enemy_blind_s"]) == (1, 2.5)
    assert (u["team_blinded"], u["team_blind_s"]) == (1, 1.2)
    assert (u["self_blinded"], u["self_blind_s"]) == (1, 0.8)


def test_blinds_follow_side_swap_and_deduplicate_identical_rows():
    from demolens_parser.extract import utility_stats

    first = Round(1, 100, 900, "T", t_players=["1", "2"], ct_players=["3"])
    second = Round(2, 1000, 1900, "CT", t_players=["3"], ct_players=["1", "2"])

    def blind(tick, victim, duration):
        return {"tick": tick, "attacker_steamid": "1", "user_steamid": victim, "blind_duration": duration}

    class P:
        def parse_event(self, name):
            return pd.DataFrame([blind(150, "2", 0.5), blind(150, "2", 0.5), blind(1050, "2", 0.6),
                                 blind(1100, "3", 1.0), blind(1200, "3", float("inf")), blind(1300, "4", 1.0)])

    stats = utility_stats(P(), [first, second], {})
    assert (stats["1"]["team_blinded"], stats["1"]["team_blind_s"]) == (2, 1.1)
    assert stats["1"]["enemies_blinded"] == 1
    assert stats["2"]["team_blinded"] == 0


def test_unreadable_blinds_preserve_throw_counts_and_report_missing_metrics():
    from demolens_parser.extract import utility_stats

    class P:
        def parse_event(self, name):
            raise ValueError("Missing event")

    warnings = []
    stats = utility_stats(P(), [], {"1": [{"kind": "flash", "steamid": "1"}]}, warnings)
    assert stats["1"]["flashes"] == 1
    assert "team_blinded" not in stats["1"]
    assert warnings == ["flash effects unavailable: could not read player_blind events"]


def test_economy_reads_each_side_at_freeze_end_and_ignores_other_players():
    from demolens_parser.extract import economy_stats

    def e(sid, team, equip, bal, spent):
        return {"tick": 100, "steamid": sid, "team_num": team, "current_equip_value": equip, "balance": bal, "cash_spent_this_round": spent}

    rnd = Round(number=2, start_tick=100, end_tick=200, winner="T", t_players=["1", "2"], ct_players=["3"])
    rows = [e("1", 2, 3000, 500, 4000), e("2", 2, 1000, 2000, 200), e("3", 3, 700, 4000, 0), e("9", 3, 9999, 9, 9)]  # 9 is not on the roster
    out = economy_stats(FakeParser(rows), [rnd])
    assert out == [{"round": 2, "T": {"players": 2, "equip": 4000, "bank": 2500, "spent": 4200}, "CT": {"players": 1, "equip": 700, "bank": 4000, "spent": 0}}]


def test_height_is_kept_as_a_fifth_value_when_the_source_has_it():
    rnd = Round(number=1, start_tick=100, end_tick=100, winner="T", t_players=["1"], ct_players=["2"])
    rows = [{**row(100, "1", 1, 2), "Z": -163.6}, {**row(100, "2", 3, 4), "Z": float("nan")}]
    out = sample_positions(FakeParser(rows), [rnd], {"1", "2"})["rounds"]["1"]["p"]
    assert out["1"] == [[1, 2, 10, 100, -164]]
    assert out["2"] == [[3, 4, 10, 100]]  # a NaN height is left out, not invented


def test_equipment_tracks_store_changes_and_clear_gaps_without_altering_positions():
    rnd = Round(number=1, start_tick=100, end_tick=100 + 4 * POSITION_STEP, winner="T", t_players=["1"], ct_players=["2"])
    recorded = {"Z": 30, "pitch": -12.5, "balance": 0, "armor_value": 0, "active_weapon_name": "ak47",
                "active_weapon_ammo": 0, "inventory": ["AK-47", "Smoke Grenade", "Flashbang", "Flashbang"]}
    rows = [
        {**row(100, "1", 1, 2), **recorded},
        {**row(132, "1", 5, 6), **recorded},
        {**row(196, "1", 7, 8, hp=0), **recorded, "balance": 800},
        {**row(228, "1", 9, 10), "balance": 800, "inventory": []},
        {**row(100, "99", 0, 0), **recorded},
    ]
    out = sample_positions(FakeParser(rows), [rnd], {"1", "2"})["rounds"]["1"]
    assert out["p"]["1"][0] == [1, 2, 10, 100, 30, -12]
    assert out["p"]["1"][2] is None
    assert out["equipment"] == {"1": [[0, [0, 0, "ak47", 3, 0]], [2, None], [3, [800, None, None, None, None]],
                                      [4, [800, None, None, 0, None]]]}


def test_unsupported_equipment_properties_do_not_lose_positions():
    class LegacyParser(FakeParser):
        def parse_ticks(self, props, ticks):
            if "inventory" in props:
                raise ValueError("unsupported field")
            return super().parse_ticks(props, ticks)

    rnd = Round(number=1, start_tick=100, end_tick=100, winner="T", t_players=["1"], ct_players=["2"])
    out = sample_positions(LegacyParser([row(100, "1", 1, 2)]), [rnd], {"1", "2"})["rounds"]["1"]
    assert out["p"]["1"] == [[1, 2, 10, 100]]
    assert "equipment" not in out
