# Match integrity (spec §8)

Hash and duplicate detection happen on upload (sha256, dedupe by hash, parser version stored per demo). This document covers
the checks that run after analysis. Code: `services/core-api/matches/integrity.py`.

**The risk score is a review signal. It is not proof of cheating and never triggers a penalty by itself.** An odd match can be
a smurf, a stack, a forfeit or a parser edge case. Unverified matches are not treated as fraudulent either; they are only
kept out of rankings.

| Rule | Weight | Fires when |
|---|---|---|
| `roster` | 20 | not exactly two teams of equal size |
| `score_mismatch` | 25 | team scores do not add up to the rounds played |
| `unfinished` | 8 | neither team reached 13 (forfeit / cut-off demo) |
| `kill_death_mismatch` | 15 | enemy kills and deaths differ by more than 5% |
| `impossible_stats` | 40 | a player has more deaths than rounds, or more than 5 kills per round on average |
| `extreme_hs` | 15 | ≥ 85% headshots over ≥ 15 kills |
| `extreme_performance` | 10 | rating ≥ 2.2 or ADR ≥ 150 over ≥ 16 rounds |
| `stats_disagree_with_source` | 25 | parsed K/D/A differ from the source platform (FACEIT) by more than 3 |
| `parser_warnings` | 5 | warnings other than the routine "dropped pre-live round" / "ignored bot-takeover events" |

Score = sum of fired weights, capped at 100. `REVIEW_THRESHOLD = 40` (worth a human look), `LEADERBOARD_MAX_RISK = 30`.
Thresholds are starting values, to be tuned on real data (spec §16), not validated truths.

**Leaderboard policy** (`leaderboard_eligible`): not `unverified`, not flagged by a reviewer, and either risk ≤ 30 or cleared by a reviewer.

**Manual review and audit:** in the admin, *Match → actions* "mark as cleared" / "flag as suspicious" set `review_status` and write an
`AuditLog` row (actor, action, previous state, score, fired rules). The audit log is read-only in the admin. Rescoring never changes a
reviewer's decision. Not built yet: appeals, a dedicated review dashboard, cross-match checks (same player in many flagged matches),
replay validation.
