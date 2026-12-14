# Mobile Legends: Bang Bang module — plan summary

Status: **not started, not scheduled.** The spec is about CS2; this is a possible later phase after the CS2 launch. The source
document (CSDEMOuz MLBB API Integration) was supplied by the owner; its endpoint paths, endpoint counts and URLs have **not** been
verified by us. Check the live OpenAPI schema before building anything.

Architecture rule from the source: MLBB gets its own parsers and pipelines; accounts, storage, notifications, video and clips are shared.

## Data sources

| Source | Gives | Status / caveat |
|---|---|---|
| Rone Arena API (unofficial, community-run) | Heroes, builds, player profile, match history, esports | Primary source. Not endorsed by Moonton; can change or vanish |
| Hero API | Hero rank, win/pick/ban rate, counters | Public data, cacheable |
| Academy API | Equipment, emblems, spells, builds, guides | Reference data |
| Player API | Player stats, match history and details | Needs the player's in-game verification code; some match routes marked deprecated |
| FightHistory parser (open source, MLBB History Analyst) | KDA, gold, damage, healing, CC time | Reads local files on the phone, not a server API; may break on game updates |
| BattleRecord / replay | Possible replay source | Unproven: research task |
| Official cloud highlights | In-game videos | No known external API |
| Uploaded MP4 + AI | Highlight detection (OpenCV, OCR, FFmpeg) | Practical first highlight path; we would build it |

## Features and confidence

| Feature | Source | Confidence |
|---|---|---|
| Player profile, match history | Rone Arena | Medium (unofficial API) |
| Hero stats and rankings | Rone Arena | Good |
| Local match statistics | FightHistory | Medium |
| AI highlights (Savage, Maniac, Lord steal...) | Uploaded MP4 | We must build it; accuracy unknown |
| Clips | FFmpeg | Good |
| Replay import | BattleRecord | Unknown |
| 3D replay | Custom parser + Three.js | Experimental; without coordinates only a 2D timeline is honest |

## Order in the source

Rone Arena integration, player profiles, match history, match details, FightHistory parser, hero analytics, MP4 upload, AI highlight
detection, automatic clips, BattleRecord research, 3D viewer (experimental).

## Rules to keep

Never ask for or store a player's password; keep player tokens on the backend only; rate-limit and cache; validate and size-limit uploads;
track parser and game versions; do not advertise "match ID to full replay" until it is demonstrated; check Moonton and API terms first.
