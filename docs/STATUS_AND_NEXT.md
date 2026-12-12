# Status and next steps

Estimated completion against [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md): **about 58%**. This is a rough estimate from the phase
table in [ROADMAP.md](ROADMAP.md), not a measurement. Per-feature notes are in ROADMAP.md.

## What is done

**Platform (Phases 0-1).** Django REST API, Celery, PostgreSQL/Redis/MinIO, demo upload with CS2 magic-byte check and sha256 dedupe,
parser worker (demoparser2) measured on 14 real FACEIT matches, request IDs, JSON logs, health/readiness and Prometheus metrics, CI.

**Sync and integrity (Phase 2).** Steam and FACEIT sign-in, FACEIT demo import through the local agent, verification levels with an
automatic FACEIT cross-check, risk score and flags, review audit log, leaderboard policy, in-app and opt-in email notifications,
device authorization for the desktop agent (RFC 8628, rotating refresh tokens).

**Web platform (Phase 3).** Dashboard, match list and page, analytics, leaderboard, highlight library, public profiles with per-section
consent, teams and coach flow, friends, 2D replay with radar maps, positions, utility, bomb, heatmaps, utility statistics, Uzbek and English UI.

**AI coach (Phase 5, partly).** 12 evidence-based rules with confidence labels (no LLM), plus an AI gateway on Anthropic (monthly
per-user budget, usage log, refusal handling, answers cached) for "explain with AI" and a coach chat. Only structured findings are sent.

**Developer platform and business layer (Phases 6-7, partly).** Scoped read-only API keys, signed webhooks (SSRF-safe), Python and
JavaScript SDKs, OpenAPI document, Free/Pro entitlements and a usage page, data export and account deletion, raw-demo retention
(off by default, always warns first).

**Desktop agent v0.3.** Device-linked, refresh token encrypted with Windows DPAPI, per-user auto-start, imports FACEIT demos from
Downloads, records clips with CS2 + HLAE on the owner's PC.

## Honest gaps (built but not verified)

- The AI layer has **never called the real Anthropic API** (no key configured; a key costs money). It is tested with a fake provider only.
- Real SMTP email has not been sent (no credentials); real webhooks were only tested against a mock.
- Several UI sections were checked by typecheck and API tests, not in a browser: friends, API keys, webhooks, plan and usage, your data, email toggle.
- Radar visuals checked for Mirage only; flash/HE/fire/bomb animations and the montage round-end fix are unverified in a real replay.
- The parser's teammate-flash counts look high (about 7 per player) and were never compared with ground truth.
- Auto-start was installed but a real sign-out/sign-in cycle has not been observed.
- Retention and account deletion are covered by tests on temporary storage, never run against real data.

## Decisions that need the owner

1. **Clip rendering for ordinary users.** Today clips are recorded on the user's own PC (agent). For "press a button on the phone and
   the site makes it", options are: (a) GPU Windows render farm running CS2 + HLAE (best video, costs money, Steam-account and Valve-terms
   question needs legal review), (b) server-made 2D clip videos from the stored positions (cheap, no CS2, not a POV video), (c) 3D replay
   in the browser, (d) keep the agent as an optional extra. Recommended order: b first, then a pilot of a on one GPU machine.
2. **Anthropic key** for the real AI test, and whether to switch `AI_MODEL` to a cheaper model.
3. **Retention period** (`DEMO_RETENTION_DAYS`), plan limits and prices (all current numbers are placeholders).
4. **Repository visibility.** The GitHub repo is public; add a LICENSE or make it private.
5. **FACEIT Downloads API scope**, needed to fetch demos from the server instead of through the agent.

## Next steps

Product, roughly in order:
1. Server-made 2D clip videos (works from a phone); then a one-machine GPU pilot to measure time and cost per POV clip.
2. Verify the unverified items above in a browser; fix what breaks.
3. Real AI test with a key; compare prompts against a small benchmark set.
4. Web Push and Telegram notifications, digests, email address verification.
5. 3D replay, lineup/trajectory view, utility heatmaps across matches, economy analysis.
6. OAuth 2.0 apps, developer portal, more API endpoints (highlights, coach, positions).
7. Review dashboard and appeals for flagged matches.
8. Mobile app, tournaments, community features.
9. Payments (Stripe, Click, Payme) behind the existing entitlements layer.

Launch preparation:
1. Production deployment: one VPS (about 8 vCPU / 16 GB / NVMe) with Docker Compose, Caddy for HTTPS, parser worker as its own process,
   PostgreSQL with daily `pg_dump` to object storage (and one restore test), Redis, Next.js on the same VPS or Vercel.
2. Object storage (Cloudflare R2 or Backblaze B2) for raw demos and clips; turn retention on (30-60 days to start).
3. Security pass: `DEBUG=False`, strong `SECRET_KEY`, `ALLOWED_HOSTS`/CORS, admin protected, secrets only in the environment, database and
   Redis not reachable from outside.
4. Monitoring: Sentry, uptime checks, disk and queue alerts (Prometheus endpoint exists).
5. Legal: privacy policy, terms, FACEIT/Steam API terms, no Valve art in the repo (radar images are git-ignored), a documented backup deletion schedule.
6. Desktop agent: packaged installer (PyInstaller) and code signing, update channel, HLAE/ffmpeg bootstrap.
7. Closed beta with 20-50 players; measure parse time, storage and AI cost per user; then open up.
