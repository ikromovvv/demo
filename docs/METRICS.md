# Metric definitions (parser v0.1.1)

Spec §5.4: every metric has a formula, source fields and limitations. `null` = **unavailable**, never a guess.

Source events (demoparser2): `player_death`, `player_hurt`, `round_freeze_end`, `round_end`, `begin_new_match`, plus `team_num` sampled at each freeze-end tick.

| Metric | Formula | Notes / limitations |
|---|---|---|
| Round window | Round *n* = `[freeze_end_n, freeze_end_n+1)` | Post-round exit frags count in round *n*. Rounds before the last `begin_new_match` (FACEIT pre-live rounds) are dropped. |
| Kills | Enemy kills only (attacker ≠ victim, different side) | Team kills counted separately in `team_kills`; not subtracted. |
| Deaths | Every death incl. suicide / world / team kill | |
| Assists | `assister_steamid` on any death (excl. self) | Flash assists not yet separated. |
| K/D | `kills / max(deaths, 1)` | |
| HS% | `headshot_kills / kills × 100` | `null` when kills = 0. |
| ADR | `Σ capped enemy damage / rounds` | Damage capped at the victim's remaining HP (100 at round start), so a 448 AWP hit counts 100. Team/self damage excluded. Armor damage excluded. |
| Utility damage | Capped enemy damage from `hegrenade`, `inferno`, `molotov`, `incgrenade` | |
| KAST% | Rounds with **K**ill, **A**ssist, **S**urvived or **T**raded / rounds | Traded = the victim's killer died to the victim's side within **5 s** (`5 × tickrate` ticks). |
| Opening duel | First enemy kill of the round: attacker +opening kill, victim +opening death | |
| Entry success% | `opening_kills / (opening_kills + opening_deaths) × 100` | `null` with no opening duels. |
| Multi-kills | Enemy kills per player per round → 1k…5k | |
| Clutch 1vX | Player becomes last alive on their side while X ≥ 1 enemies live; win = their side wins the round | Counted once per round at the moment it starts. Disconnects are not modeled. |
| Rating | **HLTV Rating 1.0** (`rating_formula: "hltv_1_0"`): `(KPR/0.679 + 0.7·SPR/0.317 + RMK/1.277) / 2.7`, RMK = `(1k + 4·2k + 9·3k + 16·4k + 25·5k)/rounds` | Public formula. HLTV 2.x is unpublished and is **not** emulated. |
| Rounds | Rounds where the player was on a side at freeze-end | A late joiner is not counted for rounds they missed. |

## Highlight rules (`rules-v2`)

| Type | Rule |
|---|---|
| `ace` / `4k` / `3k` | ACE requires five distinct opponents from the round roster. 4K and 3K require four and three enemy kills. |
| `multi_kill` | ≥ 2 enemy kills inside 10 s (only when the round total is < 3, so 3k+ isn't duplicated) |
| `clutch` | Won 1vX (X ≥ 1) with a kill by the clutching player as evidence |
| `wallbang` | Kill with `penetrated > 0` |
| `noscope` | Kill with `noscope = true` |
| `entry_frag` | First enemy kill of the round |
| `round_winner` | Winner-side kill that eliminates the last observed opponent on the losing roster |

Every highlight carries `evidence_ticks` and a clip window padded by 3 s.


Highlight classification uses kills from freeze-end through round-end. Scoreboard metrics retain the exit-frag policy above. The elimination highlight requires a complete observed elimination of the starting roster. The detector may miss clips in rounds with untracked deaths, disconnects or roster changes. A kill-free clutch can still count in player statistics.

## Flash effects

The parser counts `player_blind` events in live rounds with a finite `blind_duration` of at least 0.5 seconds. It discards identical rows with the same attacker, victim, tick and duration. Both player IDs must resolve to an unambiguous team in that round's roster. Separate groups cover enemies, teammates and self-blinds. Each count measures effects, so one flash can contribute several effects. Seconds sum the source duration in each group and round it to one decimal. The parser omits blind-effect fields when it fails to read the event stream and records a warning. Throw counts remain available.

## Run a local accuracy benchmark

Keep authorized demos and human-reviewed references outside Git. For each demo, place a `*.truth.json` in the same folder using the format in `demolens_parser/benchmark.py`. Refer to players by Steam ID or an unambiguous scoreboard name. Enter independently reviewed values for any scoreboard and utility metrics you want measured. Include `reviewed_highlight_types` for categories fully reviewed across the demo, including categories with zero examples. List every positive label for the reviewed categories. The benchmark counts one detection per combination of type, round and player. Individual event timestamps within that combination are outside this measurement.

From `services/parser-worker`, run `python -m demolens_parser benchmark /path/to/authorized-demo-set`. Compare exact count metrics, documented percentage tolerances, flash-effect counts and flash seconds. Reports show mismatches, per-category precision and recall, and micro-averaged highlight scores. Undefined ratios appear as JSON null. Older labels without explicit coverage evaluate the categories present in their positive labels.
