# Metric definitions (parser v0.1.0)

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

## Highlight rules (`rules-v1`)

| Type | Rule |
|---|---|
| `ace` / `4k` / `3k` | 5 / 4 / 3 enemy kills by one player in a round |
| `multi_kill` | ≥ 2 enemy kills inside 10 s (only when the round total is < 3, so 3k+ isn't duplicated) |
| `clutch` | Won 1vX (X ≥ 1) |
| `wallbang` | Kill with `penetrated > 0` |
| `noscope` | Kill with `noscope = true` |
| `entry_frag` | First enemy kill of the round |
| `round_winner` | Last enemy kill by the round-winning side |

Every highlight carries `evidence_ticks` and a clip window padded by 3 s.
