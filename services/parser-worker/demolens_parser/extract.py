"""demoparser2 -> normalized MatchData. The ONLY module that imports demoparser2,
so the parser can be swapped or version-pinned without touching metrics.

Phase 0 status: column names follow demoparser2 0.42 docs. They must be verified
against real CS2 demos (see docs/PHASE0_REPORT.md); any missing column is recorded
in MatchData.warnings instead of crashing or guessing.
"""
from __future__ import annotations

import math
from itertools import repeat
from typing import Any, Optional

from .schema import CT, T, Damage, Kill, MatchData, Player, Round

TEAM_BY_NUM = {2: T, 3: CT}


def _team(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, str):
        u = v.upper()
        if u in (T, "TERRORIST", "TERRORISTS"):
            return T
        if u in (CT, "COUNTERTERRORIST", "CT_WIN"):
            return CT
        if u.isdigit():
            return TEAM_BY_NUM.get(int(u))
        return None
    try:
        return TEAM_BY_NUM.get(int(v))
    except (TypeError, ValueError):
        return None


def _sid(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).split(".")[0]
    return None if s in ("", "0", "None", "nan") else s


def _records(df) -> list[dict]:
    if df is None or len(df) == 0:
        return []
    return df.to_dict("records")


def _not_warmup(rows: list[dict]) -> list[dict]:
    return [r for r in rows if not bool(r.get("is_warmup_period", False))]


UNKNOWN = "unknown:"  # victim the parser could not resolve to a player (counted as a kill, never as a death)
# Damage/kills a dead player can still legitimately cause after dying (thrown utility, bomb, world).
POST_MORTEM_OK = {"hegrenade", "inferno", "molotov", "incgrenade", "planted_c4", "world", "decoy", "flashbang", "smokegrenade"}


def _opposite(team: Optional[str]) -> str:
    return {T: CT, CT: T}.get(team or "", "")


def assign_round(tick: int, starts: list[int]) -> int:
    """Round n spans [start_n, start_{n+1}); post-round exit frags belong to round n.
    Events before the first freeze-end (warmup/pre-match) return 0 and are dropped."""
    n = 0
    for i, s in enumerate(starts, start=1):
        if tick >= s:
            n = i
        else:
            break
    return n


def live_start_tick(p) -> Optional[int]:
    try:
        if "begin_new_match" not in (p.list_game_events() or []):
            return None
        ticks = [int(r["tick"]) for r in _records(p.parse_event("begin_new_match"))]
    except Exception:  # event list unavailable in this demo/parser version
        return None
    return max(ticks) if ticks else None


def _drop_bot_control(kills: list[Kill], damages: list[Damage], warnings: list[str]):
    """After a player dies, a dead player may take over a bot: the demo then attributes that bot's gun kills,
    damage and even deaths to the player's SteamID. FACEIT does not count them (verified: +2 kills, +1 death
    and +6 ADR on a real demo). Drop, per round, a player's gun kills/damage after their first death and any
    second death of the same player."""
    died: dict[tuple[int, str], int] = {}
    for k in sorted(kills, key=lambda k: k.tick):
        if not k.victim.startswith(UNKNOWN):
            died.setdefault((k.round, k.victim), k.tick)

    def attacker_dead(rnd: int, att: Optional[str], tick: int, weapon: str) -> bool:
        return bool(att) and (rnd, att) in died and tick > died[(rnd, att)] and weapon not in POST_MORTEM_OK

    keep_k = [k for k in kills
              if not (not k.victim.startswith(UNKNOWN) and k.tick > died[(k.round, k.victim)])
              and not attacker_dead(k.round, k.attacker, k.tick, k.weapon)]
    keep_d = [d for d in damages
              if not (not d.victim.startswith(UNKNOWN) and (d.round, d.victim) in died and d.tick > died[(d.round, d.victim)])
              and not attacker_dead(d.round, d.attacker, d.tick, d.weapon)]
    if len(keep_k) != len(kills):
        warnings.append(f"ignored {len(kills) - len(keep_k)} kill/death event(s) of dead players (bot takeover)")
    return keep_k, keep_d


POSITION_STEP = 32  # ticks between samples: 0.5 s at 64 tick, enough for a smooth 2D replay once interpolated
POSITION_FIELDS = ["X", "Y", "Z", "yaw", "health"]
EQUIPMENT_FIELDS = ["balance", "armor_value", "active_weapon_name", "inventory", "active_weapon_ammo"]
GRENADE_NAMES = {"smokegrenade", "flashbang", "hegrenade", "highexplosivegrenade", "molotov",
                 "incgrenade", "incendiarygrenade", "decoy", "decoygrenade", "tagrenade"}


def _sample_count(value) -> int | None:
    try:
        number = int(value)
        return number if number >= 0 and number == value else None
    except (TypeError, ValueError, OverflowError):
        return None


def _sample_pitch(value) -> int | None:
    try:
        pitch = float(value)
        return round(pitch) if math.isfinite(pitch) else None
    except (TypeError, ValueError):
        return None


def _sample_equipment(balance, armor, weapon, inventory, ammo, *, alive):
    balance = _sample_count(balance)
    if not alive:
        return None if balance is None else [balance, None, None, None, None]
    armor = _sample_count(armor)
    active = weapon.strip()[:64] if isinstance(weapon, str) and weapon.strip() else None
    ammo = _sample_count(ammo) if active else None
    utility = None
    if isinstance(inventory, (list, tuple)) and all(isinstance(item, str) for item in inventory):
        utility = sum(item.lower().removeprefix("weapon_").replace(" ", "") in GRENADE_NAMES for item in inventory)
    values = [balance, armor, active, utility, ammo]
    return values if any(value is not None for value in values) else None


def _equipment_changes(samples, ticks, sid):
    previous = None
    changes = []
    for index, tick in enumerate(ticks):
        current = samples.get(tick, {}).get(sid)
        if current != previous:
            changes.append([index, current])
            previous = current
    return changes


def sample_positions(p, rounds: list[Round], valid: set[str]) -> dict:
    """Player positions for a 2D replay and heatmaps, one sample every POSITION_STEP ticks of each live round.

    Position tuples preserve x, y, yaw, hp and optional z, then append pitch when recorded.
    Each optional equipment track is `[position array index, [balance, armor, weapon, utility, ammo] | None]`
    and records changes only, including a clear when the sample becomes unavailable.
    x/y are world units, rounded to integers; None = the player had no sample at that tick. Dead players keep hp 0 and
    their last position. The map image/calibration is not stored: the viewer fits the data's own bounds."""
    ticks = sorted({t for r in rounds for t in range(r.start_tick, r.end_tick + 1, POSITION_STEP)})
    if not ticks:
        return {}
    try:
        df = p.parse_ticks([*POSITION_FIELDS, "pitch", *EQUIPMENT_FIELDS], ticks=ticks)
    except Exception:
        # Older demos or parser versions can reject optional properties as a batch.
        df = p.parse_ticks(POSITION_FIELDS, ticks=ticks)

    def column(name):
        return df[name] if name in df else repeat(None)

    by_tick: dict[int, dict[str, list]] = {}
    equipment: dict[int, dict[str, list]] = {}
    for tick, sid, x, y, z, yaw, hp, pitch, *gear in zip(
        df["tick"], df["steamid"], df["X"], df["Y"], column("Z"), df["yaw"], df["health"],
        column("pitch"), *(column(name) for name in EQUIPMENT_FIELDS),
    ):
        s = _sid(sid)
        if s in valid and x == x and y == y:  # NaN check
            sample = [round(float(x)), round(float(y)), round(float(yaw)) if yaw == yaw else 0, int(hp) if hp == hp else 0]
            if z is not None and z == z:
                sample.append(round(float(z)))
                if pitch is not None and (angle := _sample_pitch(pitch)) is not None:
                    sample.append(angle)
            at = int(tick)
            by_tick.setdefault(at, {})[s] = sample
            if (recorded := _sample_equipment(*gear, alive=sample[3] > 0)) is not None:
                equipment.setdefault(at, {})[s] = recorded
            elif at in equipment:
                equipment[at].pop(s, None)
    out: dict[str, dict] = {}
    for r in rounds:
        ts = [t for t in range(r.start_tick, r.end_tick + 1, POSITION_STEP)]
        who = sorted(set(r.t_players) | set(r.ct_players))
        round_data = {"t": ts, "p": {sid: [by_tick.get(t, {}).get(sid) for t in ts] for sid in who}}
        if equipment:
            tracks = {sid: changes for sid in who if (changes := _equipment_changes(equipment, ts, sid))}
            if tracks:
                round_data["equipment"] = tracks
        out[str(r.number)] = round_data
    return {"step": POSITION_STEP, "rounds": out}


UTILITY = {"smokegrenade_detonate": ("smoke", "smokegrenade_expired"), "inferno_startburn": ("fire", "inferno_expire"),
           "flashbang_detonate": ("flash", None), "hegrenade_detonate": ("he", None)}
BOMB = {"bomb_planted": "plant", "bomb_defused": "defuse", "bomb_exploded": "explode"}


def _round_of(rounds: list[Round], tick: int) -> Optional[Round]:
    for r in rounds:
        if r.start_tick <= tick <= r.end_tick:
            return r
    return None


def sample_events(p, rounds: list[Round], samples: dict) -> dict:
    """Utility and bomb events per round for the 2D replay: {"<round>": [{tick, end, kind, x, y, steamid}]}.

    Smokes and fires carry `end` (the expiry tick, matched by entity id); flashes and HEs are instant (end None). Bomb
    events have no coordinates of their own, so they borrow the acting player's nearest position sample; an explosion
    sits where the bomb was planted. Events outside a live round are dropped."""
    out: dict[str, list] = {str(r.number): [] for r in rounds}

    def where(rnd: Round, sid: Optional[str], tick: int):
        arr = (samples.get("rounds", {}).get(str(rnd.number), {}).get("p", {}) or {}).get(sid or "")
        ts = samples.get("rounds", {}).get(str(rnd.number), {}).get("t", [])
        if not arr or not ts:
            return None
        i = min(range(len(ts)), key=lambda k: abs(ts[k] - tick))
        c = arr[i]
        return (c[0], c[1]) if c else None

    def events(name):
        try:
            return _records(p.parse_event(name))
        except Exception:  # noqa: BLE001  an event type that is absent from a demo is normal
            return []

    for start_name, (kind, end_name) in UTILITY.items():
        ends = {}
        if end_name:
            for e in events(end_name):
                ends[e.get("entityid")] = int(e["tick"])
        for e in events(start_name):
            rnd = _round_of(rounds, int(e["tick"]))
            if rnd is None or e.get("x") is None or e["x"] != e["x"]:
                continue
            end = ends.get(e.get("entityid"))
            out[str(rnd.number)].append({"tick": int(e["tick"]), "end": end if end and end >= int(e["tick"]) else None, "kind": kind,
                                         "x": round(float(e["x"])), "y": round(float(e["y"])), "steamid": _sid(e.get("user_steamid"))})
    planted_at: dict[int, tuple] = {}
    for name, kind in BOMB.items():
        for e in events(name):
            rnd = _round_of(rounds, int(e["tick"]))
            if rnd is None:
                continue
            sid = _sid(e.get("user_steamid"))
            xy = where(rnd, sid, int(e["tick"])) if kind != "explode" else planted_at.get(rnd.number)
            if kind == "plant" and xy:
                planted_at[rnd.number] = xy
            if xy:
                out[str(rnd.number)].append({"tick": int(e["tick"]), "end": None, "kind": kind, "x": xy[0], "y": xy[1], "steamid": sid,
                                             "site": str(e.get("site")) if e.get("site") is not None else None})
    for lst in out.values():
        lst.sort(key=lambda v: v["tick"])
    return {k: v for k, v in out.items() if v}


MIN_BLIND_S = 0.5  # shorter than this the victim barely noticed; not counted as a blind


def economy_stats(p, rounds: list[Round]) -> list[dict]:
    """Per round and side, read at freeze-time end (after buying): players, total equipment value, money left in the bank and
    money spent this round. [{round, T: {players, equip, bank, spent}, CT: {...}}]. Empty when the demo lacks the properties."""
    starts = [r.start_tick for r in rounds]
    if not starts:
        return []
    df = p.parse_ticks(["current_equip_value", "balance", "cash_spent_this_round", "team_num"], ticks=starts)
    by_tick: dict[int, list[dict]] = {}
    for row in _records(df):
        by_tick.setdefault(int(row["tick"]), []).append(row)
    out = []
    for r in rounds:
        entry = {"round": r.number}
        for side, roster in ((T, r.t_players), (CT, r.ct_players)):
            rows = [x for x in by_tick.get(r.start_tick, []) if _sid(x.get("steamid")) in set(roster) and _team(x.get("team_num")) == side]
            entry[side] = {"players": len(rows), "equip": int(sum(int(x.get("current_equip_value") or 0) for x in rows)),
                           "bank": int(sum(int(x.get("balance") or 0) for x in rows)),
                           "spent": int(sum(int(x.get("cash_spent_this_round") or 0) for x in rows))}
        out.append(entry)
    return out


def utility_stats(p, rounds: list[Round], events: dict, warnings: list[str] | None = None) -> dict:
    """Count live-round blind events by victim relationship using that round's roster."""
    out: dict[str, dict] = {}
    throws = {"smoke": "smokes", "flash": "flashes", "he": "hes", "fire": "fires"}

    def row(sid):
        return out.setdefault(sid, dict.fromkeys(throws.values(), 0))

    for lst in events.values():
        for e in lst:
            if e["kind"] in throws and e.get("steamid"):
                row(e["steamid"])[throws[e["kind"]]] += 1
    try:
        blinds = _records(p.parse_event("player_blind"))
        if blinds and not {"tick", "attacker_steamid", "user_steamid", "blind_duration"} <= blinds[0].keys():
            raise ValueError("Invalid player_blind fields")
    except Exception:  # noqa: BLE001
        if warnings is not None:
            warnings.append("flash effects unavailable: could not read player_blind events")
        return out

    counts = {"enemy": "enemies_blinded", "team": "team_blinded", "self": "self_blinded"}
    fields = {**dict.fromkeys(counts.values(), 0), **{f"{group}_blind_s": 0.0 for group in counts}}
    seen = set()

    def side(sid, rnd):
        t, ct = sid in rnd.t_players, sid in rnd.ct_players
        return None if t == ct else T if t else CT

    for b in blinds:
        att, vic = _sid(b.get("attacker_steamid")), _sid(b.get("user_steamid"))
        try:
            tick, dur = int(b["tick"]), float(b["blind_duration"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        rnd = _round_of(rounds, tick)
        if rnd is None or not att or not vic or not math.isfinite(dur) or dur < MIN_BLIND_S:
            continue
        attacker_side, victim_side = side(att, rnd), side(vic, rnd)
        if attacker_side is None or victim_side is None:
            continue
        event = (tick, att, vic, dur)
        if event in seen:
            continue
        seen.add(event)
        group = "self" if att == vic else "team" if attacker_side == victim_side else "enemy"
        r = row(att)
        count, seconds = counts[group], f"{group}_blind_s"
        r[count] = r.get(count, 0) + 1
        r[seconds] = r.get(seconds, 0.0) + dur
    for rnd in rounds:
        for sid in set(rnd.t_players) | set(rnd.ct_players):
            row(sid)
    for r in out.values():
        for name, default in fields.items():
            r[name] = round(r.get(name, default), 1) if name.endswith("_blind_s") else r.get(name, default)
    return out


def extract(path: str) -> MatchData:
    from demoparser2 import DemoParser  # local import: tests do not need demo files

    p = DemoParser(path)
    warnings: list[str] = []
    header = p.parse_header() or {}

    freeze = _not_warmup(_records(p.parse_event("round_freeze_end", other=["is_warmup_period"])))
    ends = _not_warmup(_records(p.parse_event("round_end", other=["is_warmup_period"])))
    starts = sorted({int(r["tick"]) for r in freeze})
    # FACEIT/league servers play "pre-live" rounds, then mp_restartgame fires begin_new_match.
    # Only rounds after the LAST begin_new_match are the real match (found on a real FACEIT demo).
    live_from = live_start_tick(p)
    if live_from is not None:
        dropped = [s for s in starts if s < live_from]
        starts = [s for s in starts if s >= live_from]
        if dropped:
            warnings.append(f"dropped {len(dropped)} pre-live round(s) before begin_new_match at tick {live_from}")
    if not starts:
        warnings.append("no round_freeze_end events outside warmup; rounds unavailable")

    # roster per round: who is on which side at freeze-time end
    rosters: dict[int, dict[str, list[str]]] = {}
    clan_names: dict[int, dict[str, str]] = {}
    if starts:
        ticks_df = p.parse_ticks(["team_num", "is_alive", "team_clan_name"], ticks=starts)
        for row in _records(ticks_df):
            t = int(row["tick"])
            side = _team(row.get("team_num"))
            sid = _sid(row.get("steamid"))
            if side and sid:
                rosters.setdefault(t, {T: [], CT: []})[side].append(sid)
            name = row.get("team_clan_name")
            if side and isinstance(name, str) and name.strip():
                clan_names.setdefault(t, {})[side] = name.strip()

    end_rows = sorted(ends, key=lambda r: int(r["tick"]))
    rounds: list[Round] = []
    for i, s in enumerate(starts, start=1):
        nxt = starts[i] if i < len(starts) else None
        end = next((e for e in end_rows if int(e["tick"]) > s and (nxt is None or int(e["tick"]) <= nxt)), None)
        roster = rosters.get(s, {T: [], CT: []})
        rounds.append(
            Round(
                number=i,
                start_tick=s,
                end_tick=int(end["tick"]) if end else (nxt or s),
                winner=_team(end.get("winner")) if end else None,
                reason=str(end.get("reason")) if end and end.get("reason") is not None else None,
                t_players=sorted(roster[T]),
                ct_players=sorted(roster[CT]),
                t_name=clan_names.get(s, {}).get(T),
                ct_name=clan_names.get(s, {}).get(CT),
            )
        )
        if end is None:
            warnings.append(f"round {i}: no round_end event; winner unavailable")

    kills: list[Kill] = []
    for r in _records(p.parse_event("player_death", player=["team_num"], other=["is_warmup_period"])):
        if r.get("is_warmup_period"):
            continue
        tick = int(r["tick"])
        rn = assign_round(tick, starts)
        victim = _sid(r.get("user_steamid"))
        vteam = _team(r.get("user_team_num")) or ""
        if victim is None and _team(r.get("attacker_team_num")):
            # demoparser2 sometimes cannot resolve the victim pawn (all victim fields NaN). FACEIT still counts the
            # kill, so keep it, assuming an enemy (the only reading that matches FACEIT's totals on real demos).
            victim, vteam = f"{UNKNOWN}{tick}", _opposite(_team(r.get("attacker_team_num")))
        if rn == 0 or victim is None:
            continue
        kills.append(
            Kill(
                tick=tick,
                round=rn,
                victim=victim,
                victim_team=vteam,
                attacker=_sid(r.get("attacker_steamid")),
                attacker_team=_team(r.get("attacker_team_num")),
                assister=_sid(r.get("assister_steamid")),
                weapon=str(r.get("weapon") or ""),
                headshot=bool(r.get("headshot", False)),
                penetrated=int(r.get("penetrated") or 0),
                noscope=bool(r.get("noscope", False)),
                thrusmoke=bool(r.get("thrusmoke", False)),
                attackerblind=bool(r.get("attackerblind", False)),
            )
        )

    damages: list[Damage] = []
    for r in _records(p.parse_event("player_hurt", player=["team_num"], other=["is_warmup_period"])):
        if r.get("is_warmup_period"):
            continue
        tick = int(r["tick"])
        rn = assign_round(tick, starts)
        victim = _sid(r.get("user_steamid"))
        vteam = _team(r.get("user_team_num")) or ""
        if victim is None and _team(r.get("attacker_team_num")):
            victim, vteam = f"{UNKNOWN}{rn}", _opposite(_team(r.get("attacker_team_num")))
        if rn == 0 or victim is None:
            continue
        damages.append(
            Damage(
                tick=tick,
                round=rn,
                victim=victim,
                victim_team=vteam,
                attacker=_sid(r.get("attacker_steamid")),
                attacker_team=_team(r.get("attacker_team_num")),
                health_damage=int(r.get("dmg_health") or 0),
                weapon=str(r.get("weapon") or ""),
            )
        )

    kills, damages = _drop_bot_control(kills, damages, warnings)

    # Anything after the final round_end happened after the match was over (e.g. a "world"
    # suicide on the end screen). FACEIT does not count it; found via benchmark on a real demo.
    if rounds and rounds[-1].winner is not None:
        match_end = rounds[-1].end_tick
        late = sum(1 for k in kills if k.tick > match_end)
        kills = [k for k in kills if k.tick <= match_end]
        damages = [d for d in damages if d.tick <= match_end]
        if late:
            warnings.append(f"ignored {late} death(s) after the match ended (tick {match_end})")

    players: dict[str, Player] = {}
    for r in _records(p.parse_player_info()):
        sid = _sid(r.get("steamid"))
        if sid:
            players[sid] = Player(sid, str(r.get("name") or sid))

    # CS2 simulates at 64 ticks/s for all official and FACEIT servers; header rarely carries it.
    tickrate = 64.0
    try:
        if header.get("playback_ticks") and header.get("playback_time"):
            tickrate = float(round(float(header["playback_ticks"]) / float(header["playback_time"])))
    except (TypeError, ValueError, ZeroDivisionError):
        pass

    try:
        positions = sample_positions(p, rounds, set(players))
        if positions:
            positions["events"] = sample_events(p, rounds, positions)
            positions["utility"] = utility_stats(p, rounds, positions["events"], warnings)
            try:
                positions["economy"] = economy_stats(p, rounds)
            except Exception as exc:  # noqa: BLE001  an extra of an extra
                warnings.append(f"economy unavailable: {type(exc).__name__}")
    except Exception as exc:  # noqa: BLE001  positions are an extra; a failure must not lose the match
        warnings.append(f"positions unavailable: {type(exc).__name__}")
        positions = {}

    return MatchData(
        map_name=str(header.get("map_name") or "unknown"),
        tickrate=float(tickrate),
        players=list(players.values()),
        rounds=rounds,
        kills=kills,
        damages=damages,
        server_name=header.get("server_name"),
        warnings=warnings,
        positions=positions,
    )
