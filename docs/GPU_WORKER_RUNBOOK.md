# GPU render worker: pilot runbook

Goal of the pilot: one Windows machine with an NVIDIA GPU renders POV clips for the site, so users need no PC of their own, and we
**measure time and cost per clip** before deciding on a pool. Nothing below has been run on a cloud machine yet; the agent code,
the checks and the statistics are tested, the machine is not.

## What the worker is
The same `services/render-agent` code, started with `--worker`:
- polls the API for clip jobs with the **operator token** (it may render any user's queued clip, so the token is a server secret);
- one job at a time; on Ctrl+C / SIGTERM / Ctrl+Break it finishes the current job, then exits (no half-rendered clip left claimed);
- no Downloads-folder watcher (that is for a player's own PC);
- trims the demo cache to `DEMO_CACHE_MAX_GB` (default 30) after each job;
- writes one line per job to `<work dir>\worker-stats.jsonl`.
The server already requeues a clip whose claim timed out, retries up to 3 times, refunds credits when it finally fails and records
a heartbeat for `/api/v1/metrics`.

## Verify operator activity

Scrape `/api/v1/metrics` over HTTPS with the configured bearer token. Use shared Redis for all API processes. The gauge `demolens_render_operator_last_seen_seconds` reports seconds since any operator worker polled for work or renewed an active job. A value of `-1` means the cache has no observation, including after a cache reset. The existing `demolens_render_agent_last_seen_seconds` also counts polls from player devices.

1. In staging, start a single idle operator worker. Confirm the operator age resets on an empty poll.
2. Run a long export. Confirm the age resets during the job as the worker renews its claim.
3. Stop the worker after it finishes. Leave a linked player device polling. The operator age should rise while the general poll age resets.
4. Restart the worker and confirm the age resets. Measure poll and renewal intervals, then choose an alert threshold and test delivery to the on-call contact.

One active worker can mask another worker's outage. Compare this gauge with queue age and stuck jobs to assess capacity. Remove dependent alert rules before rolling back the API. The cache key needs no migration.

## Open questions the owner must settle first (not technical)
1. **Steam account.** CS2 must be installed and Steam signed in on the worker. Use a dedicated Steam account created for this
   purpose; never share a personal account. Check the Steam Subscriber Agreement and Valve's rules for automated/server-side use
   of the game client and for publishing recordings (spec risk: legal review of Valve assets and terms). CS2 is launched with
   `-insecure`, so VAC is off for that session.
2. **Demo licensing/privacy.** The worker downloads demos of whoever requested a clip. The privacy policy draft must say so.
3. **Budget.** Decide the monthly ceiling before renting a machine (see "Cost" below).

## Machine
- Windows with a **real desktop session** and an NVIDIA GPU with NVENC (cloud examples: AWS G4dn/G5, Azure NV-series, GCP with an
  NVIDIA GPU, or a rented dedicated GPU box). Check current prices; do not assume.
- CS2 renders through the game window, so it needs a logged-in interactive session. A disconnected RDP session can stop GPU
  rendering: use auto-logon plus a virtual display or keep the session connected. **This is the biggest unknown of the pilot.**
- Disk: 60+ GB free (game, demo cache, outputs). Work dir without spaces (e.g. `D:\dl\work`).

## Install
1. Install Steam, sign in with the dedicated account, install CS2 (free). Install ffmpeg (`winget install Gyan.FFmpeg`) and HLAE
   (unzip, point its `ffmpeg\ffmpeg.ini` at ffmpeg). Install Python 3.12.
2. Copy `services/render-agent` to the machine. Create `.env` next to `agent.py` (never commit it):
   ```
   API_URL=https://<your api host>/api/v1
   RENDER_AGENT_TOKEN=<server value of RENDER_AGENT_TOKEN>
   AGENT_NAME=gpu-1
   RENDER_WORK_DIR=D:\dl\work
   HLAE_DIR=D:\dl\hlae
   # Set CS2_EXE only for a custom installation.
   CS2_EXE=D:\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe
   ```
3. Check the machine: `python agent.py --preflight` prints `[ok]` or `[FAIL]` for GPU, a one-frame FFmpeg NVENC encode, FFprobe, CS2, HLAE, work dir, free disk and
   API reachability, and exits non-zero if anything fails.
4. Try one job by hand: request a clip on the site, run `python agent.py --worker --once`.
5. Start at every sign-in: `python agent.py --worker --install-autostart` (per user, no admin rights).

## Network and security
- The worker only makes outbound HTTPS calls to the API. Open no inbound ports; keep RDP behind a VPN or an allow-list.
- The operator token can claim any queued clip and download its demo: store it only in that machine's `.env`, rotate it by changing
  `RENDER_AGENT_TOKEN` on the API and the worker together.
- The machine runs a game client with VAC off: do not sign in to personal accounts on it and keep it off the internal network.

## Measure (the point of the pilot)
After a day of real jobs:
```
python agent.py --stats --hourly-usd <machine price per hour> --utilisation 0.3
```
prints jobs, failures, average / median / 95th percentile seconds per clip, seconds of rendering per second of video, clips per busy
hour and **USD per clip**. `--utilisation` is the share of each hour the machine really renders: an idle hour is paid for, so the
true cost per clip is the busy cost divided by utilisation. Run it at 1.0 for the best case and at your expected load for the real one.

Pilot is a success when: preflight is green and survives a reboot and an RDP disconnect; at least 95% of 50 consecutive jobs succeed;
the median clip finishes in a time users accept; and the cost per clip fits the credit price (`matches/pricing.py`: credits are
placeholders until this number is known).

## Not built yet
Several workers at once (the claim endpoint already hands each worker a different job), automatic scaling, a worker-specific token
per machine, Linux workers (HLAE is Windows only), a packaged installer, alerting when the worker is offline beyond the existing
`/metrics` heartbeat.

## Optional 2160p pilot

Leave UHD off until the operator approves the eligible plans, additional credits and GPU budget. Upgrade the API, clients and agents before enabling it. Use a unique stable `AGENT_NAME` per operator machine. Agents sharing a name can withdraw each other's capacity. Deployments with multiple API processes need shared Redis.

1. On a dedicated Windows pilot machine set `RENDER_UHD_ENABLED=1` and run `python agent.py --preflight`. The agent probes FFprobe and one NVENC frame each at 3840×2160 and 2160×3840 at 120 fps. The 20 GiB free-space check is a floor. Measure peak capture disk use before accepting longer jobs. Restart the agent after changing settings.
2. On the API set `RENDER_UHD_PLANS` to the approved comma-separated subset of `free` and `pro`. Set `RENDER_UHD_SURCHARGE` to the approved nonnegative integer number of additional credits. No default price is supplied. Restart API processes. Wait for a capable agent to poll.
3. Confirm the signed-in user's `GET /api/v1/render/capabilities` result. Verify a different account cannot use a private linked agent. Confirm that a stale price and an unavailable worker prevent a new charge. The availability window is 90 seconds. A worker must still report the boolean `uhd_v1` to claim the job.
4. Start with one short licensed test clip. Verify the dimensions below, audio alignment, HUD, actual frame rate and duration. Then try a multi-match montage. Watch CPU, GPU memory, disk, queue latency, retries and refunds. The API upload cap still applies (300 MiB by default). Inspect the resulting MP4 locally before increasing the pilot scope.

| Format | Expected output |
|---|---|
| Landscape or stretched 4:3 | 3840×2160 |
| Native 4:3 | 2880×2160 |
| Portrait | 2160×3840 |
| Square | 2160×2160 |

For rollback, unset the API plan allowlist first and restart API processes. Keep capable agents running until outstanding jobs have completed or been refunded. Only then disable the agent flag and restore older binaries. Preserve claim and credit records.

## Recovering disconnected workers

A charged export has three claim attempts in total. A matching agent can recover a job after three minutes without a heartbeat. Otherwise recovery requires fifteen minutes. A clean release returns its attempt. When the last attempt times out, polling recovers one exhausted job in scope and the periodic expiry task processes up to 100 abandoned jobs. The existing 24-hour expiry remains enabled.

Check the job state, refunded flag, credit balance and in-app notice before requesting another export. A fresh request starts a new budget. Each failed export gets its own notification. The refund and in-app notification commit together. Provider delivery for recovery runs via a Celery worker after commit and is best effort. Eager mode skips external delivery. Check the broker and worker if the in-app notice exists without provider delivery.

Update workers before API instances. To roll back, pause claims and restore the previous API and Celery versions together. Keep recorded refunds and notifications. Do not manually refund the same export. Earlier versions can exceed the attempt limit when an agent disconnects.

## Limit concurrent operator work

Run the additive matches migration 0018 before updating the API and workers. Upgrade every API instance before enabling limits. Older instances can admit jobs outside the new controls. PostgreSQL serializes operator admission with a transaction advisory lock. An agent that loses the lock can poll again. SQLite is for local testing.

- Leave both `RENDER_OPERATOR_MAX_ACTIVE` and `RENDER_OPERATOR_MAX_ACTIVE_CREDITS` unset to preserve the previous behavior.
- Set both to approved nonnegative integers. The first limits the number of active operator renders. The second limits the sum of credits assigned to those active renders. Neither estimates monthly GPU spend.
- A zero in either field pauses new operator claims. Partial or malformed configuration blocks new operator claims. A private device can still render for its owner. Existing jobs can finish.
- Legacy active claims count toward both totals until completion or release. New private claims are excluded. Jobs that fit the total budget can queue while capacity is temporarily occupied. When the operator cannot serve a new request under the configured policy, submission requires recent evidence of a compatible personal renderer before charging the account.

Check the protected metrics endpoint. Under `demolens_render_operator_`, inspect `capacity_enabled`, `capacity_valid`, `active_jobs`, `active_credits`, `max_active_jobs`, `max_active_credits` and `queued_above_credit_limit`. A limit of -1 is unavailable. Investigate queued jobs above the credit ceiling and check whether a personal device can serve them. The count includes privately serviceable jobs.

In staging, run competing operator claims against one available slot. Confirm only one succeeds, release it and check capacity recovers. Poll a private agent with the same name and verify it cannot complete an operator claim. To return to the previous policy remove both variables from all API instances and restart them. Retain the nullable column. Pause operator polling first if unlimited admission would be unsafe.
