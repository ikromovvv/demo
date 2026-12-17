# Phase 0 — Feasibility report (living document)

Spec §14 exit criteria: *a permitted, repeatable path exists for at least one target match source,
and the parser can extract a defined baseline of events with measured accuracy.*

**Current verdict (2026-12-12): CONDITIONAL GO.**
- **GO** for FACEIT as the first match source via the *user-initiated* path (see §2). Parser accuracy is now measured on 14 real matches.
- **NO-GO (blocked) for fully automatic server-side demo download** until FACEIT grants the Downloads API scope to our key.
- **Not validated**: Steam match history / GC demo download (terms must be checked before any code), Premier demos, retention windows, cross-platform desktop agent.

### 2026-12-17 · Evidence update

The 14 FACEIT matches below are historical observations. The current parser can
[aggregate labelled demos](../services/parser-worker/BENCHMARK.md) by source and version.
A fresh labelled run is still needed for highlight precision and recall. Metadata
alone does not establish the lifetime of a downloadable replay. Use the
[offline availability report](../scripts/DEMO_AVAILABILITY.md) with permitted observations.
No download window has been established.

## 1. Parser PoC — status: working, accuracy measured on 14 real FACEIT matches

| Item | Result |
|---|---|
| Library | `demoparser2` 0.42.2 (open source, pip install works on Windows / Python 3.12) |
| Real demo tested | 1 × FACEIT de_dust2, 206 MB, 16 rounds (13–3) |
| Parse time | ~3.5 s on the dev laptop (sha256 + 4 events + 1 tick sample) |
| Extracted | rounds + winners + reasons, side rosters per round, 133 deaths, damage events, player names |
| Bug found & fixed | FACEIT plays a pre-live round before `begin_new_match`; it was counted as round 1 (17 rounds, impossible 13–4 score). Rounds before the last `begin_new_match` are now dropped. |
| Unit tests | 12 passing on a synthetic 5v5 match with hand-computed expectations (ADR overkill cap, KAST trades, clutches, highlights) |

**Benchmark vs FACEIT scoreboard (2026-12-11):** match `1-8ec0299c…` (de_dust2 3:13) = the local `faceit.dem`.
70 checks (K, D, A, HS kills, ADR ±2, 3K, 4K × 10 players): **70/70 = 100%**. ADR differs by ≤ 0.9 per player.
Second real bug found by this benchmark and fixed: a "world" suicide on the end screen (after the final `round_end`) was counted as a death; FACEIT ignores it.

Second demo `1-ef89f3af…` (de_inferno 10:13, 23 rounds, includes an ACE): **80/80 = 100%**. Running total: **150/150 checks on 2 real matches**.

FACEIT demo download rate limit: after the first download, `POST /api/download/v2/demos/download-url` returned HTTP 429 for 7+ consecutive minutes (1 request/min). The window is longer than minutes; automatic sync must queue downloads one by one and back off for a long time.

FACEIT demo availability: the user's 17 matches from the last 90 days all report a demo URL on FACEIT's CDN (checked via the match-room data the site itself loads, while the user was signed in; that endpoint rate-limits at ~10 req/burst).

**Cross-check on 14 real FACEIT matches (2026-12-12)** against FACEIT's own per-match K/D/A and ADR (Data API):
- K/D/A exactly equal: **11/14**; the other 3 differ by a single event. ADR within 0.5 on every match.
- Bugs found and fixed by this check: (1) after a player dies the demo credits a taken-over bot's kills/damage/death to that SteamID (FACEIT ignores them) — now dropped; (2) kills whose victim the parser cannot resolve were discarded — now counted as an enemy kill, never as a death.
- Open: 2 matches miss one death and 1 has one extra assist (unresolved victim is the user; not guessable). The check now runs automatically after every analysis and sets the match verification level (`verified` / `partially_verified`).
- Still open: highlight precision/recall (no labelled set yet); Premier/other sources have no reference stats.

**Original plan to reach "measured accuracy" (partly done, kept for the highlight labels):**
1. Collect ≥ 10 legally obtained demos (own matches: Premier, Competitive, FACEIT).
2. For each, write `<demo>.truth.json` from the in-game / FACEIT scoreboard (K, D, A, ADR, HS%) and label highlights.
3. `python -m demolens_parser benchmark <folder>` → metric accuracy + highlight precision/recall.
4. Proposed baseline gate (to confirm from results, not invented — spec §13.2): K/D/A exact on 100% of players; ADR within ±2.

## 2. Demo acquisition — status: NOT validated (critical risk)

| Path | Status | What is known / to test |
|---|---|---|
| Manual upload | ✅ Available | Fallback that always works. Phase 1 builds it. |
| Local CS2 folder discovery (desktop agent) | 🟡 Plausible | A `.dem` was found in the user's CS2 `game\csgo` folder. Agent can watch the folder the *user* chooses. Needs per-OS test. |
| Steam match history + share codes | 🔴 Not validated | Requires the user's own Steam Web API "game authentication code" flow. Rate limits, terms and coverage unknown. |
| GC demo download URL | 🔴 Not validated | Needs a GC client session. Terms of use must be checked **before** any code. No credential collection, ever (§1.1). |
| FACEIT Data API | 🟢 Metadata validated, 🔴 download blocked | History, per-match stats, roster and `demo_url` work with the server key. The `demo_url` host does not resolve and `POST /download/v2/demos/download` returns 403 "no valid scope": the key lacks the Downloads scope (must be requested from FACEIT). |
| User-initiated FACEIT import | 🟢 Validated | The user clicks "Watch demo" on the match room page; the browser saves `1-<uuid>….dem.zst`; the local agent watches the folder, uploads it, the server decompresses, dedupes by sha256, links every roster user and parses. 14 matches imported this way. No credentials are ever collected. |
| Retention windows | 🔴 Unknown | Must be measured per source. |

## 3. Other Phase 0 items

| Item | Status |
|---|---|
| Cross-platform desktop agent assumptions | Windows only: a Python render/import agent works (folder watch + upload + job polling). macOS/Linux and a packaged installer untested. |
| Minimal replay/video pipeline | 🟢 Video: HLAE + CS2 POV recording, ffmpeg join, quality/FPS/format options, montages. 2D replay now uses sampled positions. Real capture and replay synchronisation still need Windows GPU acceptance. |
| Risk report + go/no-go | This document |

## Decision log
- 2026-12-11: Parser PoC on demoparser2 accepted for further benchmarking. Pre-live round filter added.
- 2026-12-12: Verdict moved to CONDITIONAL GO (FACEIT, user-initiated). Automatic download waits on the FACEIT Downloads scope; Steam/GC stays unvalidated.
