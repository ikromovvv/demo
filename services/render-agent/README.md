# Render agent

Local acceptance on CS2 1.41.3.5 (client 2000728) used HLAE 2.189.4 and AfxHookSource2 0.38.4. Verify compatibility again after game updates. For a locally recorded offline demo, the standalone record_clip.py CLI accepts `--bot-slot N` in place of `--player NAME`. Use the controller entity index (1–64). The script checks team and zero Steam ID throughout capture and rejects an incomplete take. This option is unavailable to remote jobs. Set HLAE_DIR, CS2_EXE and RENDER_WORK_DIR in the CLI environment before launch.

Upgrade the API and agent together. The agent advertises `format_4_3` for native 4:3, `stretched_v1` for 4:3 capture exported at 16:9, and `victim_pov_v1` for opponent replays. Square exports require `square_v1` (agent v0.4.0+). Multi-match edits also require `multi_match_v1` and Studio effects require `studio_v1`. Stop legacy agents before migrating. Verify the output display aspect ratio with FFprobe.

Turns clip requests from the site ("Klip yaratish", "Raundni yozib olish") into real in-game POV videos.

```
site button -> POST /api/v1/matches/{id}/clips  (status: queued)
agent       -> POST /api/v1/render/claim         (status: rendering)
            -> GET  /api/v1/render/jobs/{id}/demo (cached by sha256)
            -> CS2 + HLAE records the ticks from the player's eyes, ffmpeg adds audio
            -> POST /api/v1/render/jobs/{id}/complete  (status: ready; or /fail -> retried up to 3x)
```

## Requirements (Windows)
- CS2 installed through Steam, Steam running.
- HLAE (https://github.com/advancedfx/advancedfx/releases) unzipped to `HLAE_DIR`
  (default `C:\Users\<you>\demolens-tools\hlae`). For capture, put `ffmpeg.exe` in HLAE's `ffmpeg\bin` folder
  or create `ffmpeg\ffmpeg.ini` with `[Ffmpeg]` and `Path=C:\path\to\ffmpeg.exe` on separate lines.
- For export, the agent looks for `ffmpeg.exe` and `ffprobe.exe` on `PATH`, then in the Gyan.FFmpeg WinGet package,
  then in HLAE's `ffmpeg\bin` folder. An NVIDIA GPU (NVENC) is used for encoding.
- `RENDER_WORK_DIR` (default `C:\Users\<you>\demolens-tools\work`) must not contain spaces.

Use a dedicated PC for offline demo playback. The agent launches CS2 with `-insecure` and asks it to quit at the end of the recording. Close your game before starting a render.

## Config: `services/render-agent/.env` (git-ignored)
```
API_URL=http://localhost:8000/api/v1
RENDER_AGENT_TOKEN=<same value as RENDER_AGENT_TOKEN in services/core-api/.env>
AGENT_NAME=home-pc
```

## Run
```
python -m pip install -r requirements.txt
python agent.py          # poll forever
python agent.py --once   # at most one job
python record_clip.py --demo match.dem --player NAME --start-tick 13743 --end-tick 14667 --out clip.mp4
```

The default `classic` template keeps the existing cuts and fades. `pulse` uses shorter windows around kills and adds a brief impact accent. `cinema` grades the gameplay and uses longer fades. `hype` uses fast cuts, a vivid grade, and center punch-ins on kills, with a full-bleed crop in 9:16. The `square` template places widescreen gameplay inside an original graphic frame with a moving highlight below the action for a 1:1 feed post. Classic, Pulse and Cinema also support 1:1 with plain margins. Square uses 16:9 capture and exports 720×720, 1080×1080 or 1440×1440 without stretching the gameplay. Hype stays 9:16. Both original 4:3 and stretched 4:3 exports remain available in Classic, Pulse and Cinema. The optional `beat` mixes original synthesized percussion and kill accents under the game audio.

The optional `shake` adds a brief camera jolt on confirmed kills. `freeze` holds the gameplay frame for about 160 ms at each kill while the soundtrack and clip timeline keep moving.

The optional broadcast HUD replaces the game HUD with the two teams' scores, the elapsed round clock, and the selected player's name and K/D/A. The API supplies live snapshots from the recorded demo. The overlay works in portrait, landscape and square and follows the demo timeline during slow motion. In square output the score and player panels sit above the gameplay, with the kill badge in the lower margin. The Windows package bundles Pillow for the HUD. Development runs from source need the requirements installed before the agent can claim jobs that use the studio features.

Agent v0.6.0 can render the Default, Mint and Sunset palettes for team labels, score panel accents and kill badges. The agent advertises `hud_palette_v1` when Pillow is installed. For a direct test capture, pass `--broadcast-hud --hud-palette mint` to `record_clip.py`.

Agent v0.7.0 advertises `branding_v1` with Pillow. Use `--intro-text`, `--outro-text` and `--logo-text` to check optional branding in a direct capture. Titles overlay gameplay for up to 1.6 seconds at each end and the monogram stays visible. A montage uses its first and last sources for the titles. The logo accepts up to four ASCII letters or digits. The agent checks installed fonts for every title and monogram before downloading a demo. The export fails through the normal retry and credit return flow if no font covers the chosen characters.


## Linking to your account (device authorization)

Without `RENDER_AGENT_TOKEN` the agent links itself to a DemoLens account (OAuth 2.0 Device Authorization, RFC 8628):

1. Start `python agent.py`. It prints a code such as `ABCD-EFGH`.
2. Signed in on the website, open **Settings -> Desktop agents** and enter the code.
3. The agent receives a 1-hour access token and a rotating refresh token (kept in `<work dir>/device.json`) and connects.

A linked agent only ever receives the clip jobs *you* requested and can only hand over FACEIT demos of matches you played.
Remove it in Settings to cut it off; a replayed refresh token revokes the device. `RENDER_AGENT_TOKEN` remains for an operator's
own render farm.

## Offline recording in 0.8.12

Each capture gets its own `USRLOCALCSGO` profile under the job directory. The HLAE Custom Loader passes `-insecure`, `+sv_lan 1` and `-afxDisableSteamStorage` to CS2. The game can still write its console log. Keep diagnostic files private.

HLAE 2.193.2 reported AfxHookSource2 errors on CS2 1.41.3.5 during local testing. If this happens, stop the recording attempt and check for a compatible [official HLAE release](https://github.com/advancedfx/advancedfx/releases). A successful preflight does not test the in-game hook. Keep the operator queue paused until a short offline demo records successfully.

## Windows video checks in 0.8.11

Preflight encodes one 1280×720 frame. The previous 128×128 frame was below the minimum accepted by the tested RTX 5080 driver. The UHD checks still test both full-size orientations. Windows HUD playlists now use quoted absolute file paths so a work path containing `#` or an apostrophe keeps its full name.

## Free disk space before rendering in 0.8.10

On Windows, the agent checks the drive containing its work folder before claiming a render. The render queue pauses when that drive has less than 20 GiB free or when Windows cannot report its free space. The agent keeps sending heartbeats and resumes claiming automatically once its checks pass. Normal mode continues importing from Downloads. An idle `--once` run exits after these checks.

Run `--preflight` to see the work directory and disk checks. A render can still run out of disk space if free space changes after it starts.

## Final video checks in 0.8.9

Before upload, the agent checks the final MP4 for the requested dimensions, video and audio streams, a positive duration and the server's byte limit when provided. FFprobe has 20 seconds to inspect the file. A valid silent audio track is accepted. The checks apply to individual clips and the final file for multi-match montages, including 4:3 and stretched 4:3.

Update the API first to send the configured byte limit for every job. Older API versions can still send standard jobs without a limit. If you roll back, stop the agent and restore the previous version. Verify playback and audio sync with an actual CS2 demo separately.

## Interrupted demo downloads in 0.8.8

During a single render download, the agent retries transport interruptions up to twice after one and two seconds. A matching local filesystem response can resume at the last written byte. The agent verifies the range, strong ETag and length before appending. A full response restarts the download from zero. Only a file of the expected length and SHA-256 replaces the cache entry. A restart of the agent starts a new transfer.

Update the API first. Older APIs and remote storage can still return the full file. Every request checks job access again, including the selected source for a multi-match export. To roll back, stop the agent and return to the prior client first.

## Windows game check in 0.8.6

Before claiming a render job, the agent checks the Windows process list. If CS2 is open or the list cannot be verified, the job stays in the queue. The agent continues sending heartbeats and resumes polling automatically. In this situation `--once` exits without claiming a job. The normal Downloads import policy still applies. Run `--preflight` to see the game check. A second check before capture protects an existing game if it starts after the claim. That race can still cost a render attempt.

To process one known clip with a linked personal agent, run `python agent.py --worker --once --clip-id ID`. The API checks ownership, render compatibility and queue state. This command requires an updated API and leaves other jobs in the queue.

## Device refresh and recovery in 0.8.5

A linked agent shares one token refresh between concurrent heartbeat and transfer requests. Normal uploads do not hold the refresh lock. After an authorization rejection the agent can retry once with the current access token. A FACEIT upload still has to match its original account and server.

The agent validates device credentials and writes a temporary file in the same directory before replacing `device.json`. Windows encrypts the payload with DPAPI before writing. On POSIX use a private work directory. The credential file is plaintext with owner-only permissions. Credential files larger than 1 MiB are rejected.

If a refresh may already have reached the server and the result is unknown, the agent stops for relinking. If a new token could not be saved, the running process can still use it until it exits. Fix disk space and permissions, then restart in an interactive console to link again. If the agent reports that it could not clear a spent credential, stop the agent and remove only that device file before relinking. Never restore an old device file after token rotation. A reused refresh token revokes the device. Review linked devices in Settings and remove obsolete entries.

## Console and broadcast languages (v0.5.0)

Run `python agent.py --status --lang uz` or `python agent.py --help --lang ru`. The explicit choice takes precedence over `DEMOLENS_LANG`, then the system language. Unsupported languages fall back to English. The supported codes are `en`, `uz`, `ru`, `tr`, `es`, `pt`, `de` and `fr`. The version string and JSON statistics stay machine-readable.

Choose the HUD language separately for each export. Saved styles keep the current export language. English is the default. A translated broadcast requires Pillow and an installed bold font covering the labels. The agent advertises `hud_i18n_v1` after a glyph check. The API looks for a recent agent that supports all requested effects and formats before charging. If the language choices are unavailable, check the font and agent connection, then reopen the recording dialog after its next poll. The API can reject a later submission if the agent goes offline or lacks another requested feature. The console language does not change the video.

## Token protection, auto-start, status (v0.3)
- The refresh token is stored encrypted with **Windows DPAPI** (bound to your Windows user; copying the file to another PC or
  user does not work, you simply link again). Other systems: file readable by its owner only. An older plain file is upgraded
  automatically.
- `python agent.py --install-autostart` starts the agent when you sign in (per user, no admin rights: a Run registry value on
  Windows, a `.desktop` file on Linux, a LaunchAgent on macOS). `--uninstall-autostart` removes exactly that entry.
- `python agent.py --status` shows version, whether it is linked, how the token is protected and whether auto-start is on.
- `python agent.py --preflight` (or `DemoLensAgent.exe --preflight`) checks that FFmpeg can encode a synthetic frame with
  `h264_nvenc` and preset `p5`. It also runs `ffprobe -version`. Each tool command times out after 20 seconds. The frame is
  discarded locally. The separate HLAE FFmpeg check reads the capture configuration and checks whether the configured file
  exists. The check does not start CS2 or upload footage. A pass confirms basic encoder startup. Use a real demo to
  verify capture, full-resolution encoding and audio sync.
- Tests: `python -m unittest discover -s tests` (no network, no registry changes).

On a Windows PC with a working NVIDIA driver and FFmpeg with `h264_nvenc` and `libx264`, run the opt-in montage
test from `services/render-agent`. Make `ffmpeg` and `ffprobe` available to the agent before starting.

```powershell
$env:DEMOLENS_TEST_NVENC = '1'
try {
    python -m unittest discover -v -s tests -p test_windows_nvenc.py
} finally {
    Remove-Item Env:DEMOLENS_TEST_NVENC
}
```

The test joins two generated clips in all five aspect modes at 720p and 60 FPS, then checks the exported streams,
dimensions, duration and decoded audio. FFmpeg and FFprobe work only with the synthetic files in a temporary folder.

Not done yet: a packaged installer (.exe/MSI) and code signing, an update channel, macOS/Linux recording (HLAE is Windows only).

## Windows package (v0.3.0+)
`powershell -ExecutionPolicy Bypass -File packaging\build.ps1` builds `packaging\dist\DemoLensAgent-<version>-win64.zip` (+ `.sha256`)
with PyInstaller in its own virtual environment: no Python needed on the user's PC. The zip holds `DemoLensAgent.exe` (console: shows the
link code, `--status`, `--preflight`), `DemoLensAgentBg.exe` (windowless twin that auto-start uses; it logs to `<work dir>\agent.log`),
`install.ps1`, `uninstall.ps1` and their shared `package-files.ps1` helper.

Install (per user, no administrator rights): unzip, then
`powershell -ExecutionPolicy Bypass -File install.ps1 -ApiUrl https://<api host>/api/v1`
It copies the program to `%LOCALAPPDATA%\Programs\DemoLensAgent`, writes `.env` (an upgrade keeps the old one), adds a Start menu
shortcut and the sign-in auto-start. Use `-NoAutostart`, `-NoShortcut` or `-InstallDir` to change these defaults.

Close the agent before upgrades and removal. Keep the previous ZIP and your settings for rollback. Run the installer from a
separate, fully extracted package. It checks the local ownership manifest and stops on collisions with unrelated or modified files.
For legacy installs without a manifest, use a fresh directory and keep the original folder intact. Avoid older uninstall scripts
that remove entire directories.

Starting with 0.8.7, an interrupted file replacement can leave `.demolens-install-recovery` in the installation folder. Stop the agent and rerun the same installer from a trusted, separately extracted archive. It checks the journal and hashes under the install lock before restoring the previous files and retrying. Preserve the folder and backups if validation fails. Finish recovery before using any older installer. The journal covers package files and the ownership manifest. Check settings, startup and shortcuts separately after an interruption. Package hashes alone do not authenticate the publisher.

To uninstall, run the new `uninstall.ps1` with `-InstallDir` pointing to the installed folder. It checks the manifest, removes
unchanged package files and clears only matching startup and shortcut entries. Modified files, settings, linked-device data,
clips and unrelated files stay on disk. Revoke the device under Settings → Desktop agents to disconnect it.
The package is **not code-signed**: Windows SmartScreen will warn. Publish the `.sha256` beside the download so people can verify it.

## Stopping in the middle of a job

From 0.8.4 the agent checks the Windows process list before starting HLAE. It refuses to launch if CS2 is running or if the check fails. HLAE launches the game separately, so the agent cannot safely identify a game process by its name alone. It never force-closes CS2.

Outside `--worker` mode, Ctrl+C asks the server to return unfinished work to the queue without charging an attempt. In worker mode it requests a stop after the current job. After an interruption or timeout, inspect the Windows desktop and Task Manager. Close only the recording session you recognize, wait for it to exit and check for locked capture files before retrying. Never end every process named cs2.exe.

While a job runs the agent pings the server every minute. If it is killed without a chance to say anything (window closed, power cut), the server takes the job back when the same agent asks for work again and the job has been silent for 3 minutes, or after 15 silent minutes for any agent.

## Demo cache checks in 0.8.4

The agent requires a positive integer byte count on each source. A supplied Content-Length must agree. The agent reads up to 1 MiB per block and checks for an extra byte at the end. It only replaces the cached file after the size and SHA-256 match. An incomplete or oversized response leaves the previous file in place. These checks bound the bytes written per download to the declared size. Keep enough free space for capture, audio and export as well.

## Multi-match exports

The updated worker advertises `multi_match_v1` and `format_4_3` at claim time, plus `studio_v1` when Pillow is available. A single-match job retains its previous shape. A multi-match job contains ordered `sources` and shared `id` and `options`. For each source the worker uses `GET /api/v1/render/jobs/{id}/demo?source={zero-based index}`, checks size and SHA-256, and captures that source with its own player name, tickrate, kill ticks and HUD timeline. FFmpeg joins the composed takes into one H.264/AAC MP4. Effects and beat start anew for each match. Temporary takes are discarded after success or failure. The usual demo cache policy applies.

Update all API instances and agents before exposing the new client controls. An older API may interpret a multi-match request incorrectly and older workers do not understand multi-source jobs. Drain or refund pending jobs before rolling back. The default API upload limit remains 300 MiB. Budget disk space for the source demos, intermediate recordings and the final encode.

## Optional 4K rendering

Follow the [2160p pilot procedure](../../docs/GPU_WORKER_RUNBOOK.md#optional-2160p-pilot). The agent defaults to standard resolutions. Enabling 4K requires an explicit agent flag, successful encoder probes and server approval. Final uploads stream in chunks of at most 256 KiB. The agent checks 4K dimensions and the job's output byte limit before uploading.

Agent v0.8.0 advertises `logo_mark_v1` with Pillow. A logo mark is a single color and a 48 × 48 pixel mask. It appears throughout the clip, including across matches. Choose either a logo mark or a monogram. The agent validates the mark before downloading the demo and builds the overlay from the fixed-size mask.

## MP4 quota support

Drain old render agents and upgrade to v0.8.1 or newer before enabling API enforcement. The server may refuse a completed upload with HTTP 409 and code `mp4_storage_full` or `mp4_storage_unknown`. The job is already final and any charge has been refunded. The agent stops heartbeats and records the result before cleaning up its temporary files. It must never call fail or release again for that refusal. If temporary files are locked, check local cleanup logs. Disable enforcement before rolling back to older agents.

## FACEIT browser imports from 0.8.3

The non-worker scanner watches DEMO_WATCH_DIR (Downloads by default) for
FACEIT match files saved by the user. It streams .dem and .dem.zst data from
the open file in chunks up to 256 KiB. It leaves matching .upload siblings
alone. It skips links, reparse points, nonregular files and recently modified
files. The server must still check match participation, quota and content.

Quota failures, rate limits, temporary provider errors and missing upload
acknowledgements are retried after 5 minutes with exponential backoff. A
longer Retry-After can extend the delay up to 24 hours.

Before uploading, the scanner records the normalized match ID and SHA-256
of the downloaded file in imported-demos.json. Each reservation belongs to
one API server and account. Operator mode has a separate scope per server.
Renaming identical bytes under the same match ID preserves the reservation,
including after an interruption or account change. Different bytes under the
same name can start a new import. Use a separate private DEMO_WATCH_DIR per
account. Files never previously scanned have no recorded owner. Only one
scanner should use a given work directory.

Stop older agents before upgrading and back up imported-demos.json and its
.quota-retry.json sidecar privately. Legacy completed and pending matches
have no verifiable owner, so all aliases for those IDs are skipped. Review
them manually under the original account. The first new reservation saves
version 2 history and leaves the legacy sidecar untouched. On Windows the
scanner needs filesystem support for file change timestamps.

If history cannot be read, stop the agent and recover a valid copy before
resuming. Clearing history can cause old downloads to be submitted again.
For rollback, stop the scanner, preserve both histories and point
DEMO_WATCH_DIR to a dedicated empty directory before starting an older
build. Version 0.8.2 pauses on version 2 history. Earlier versions may
overwrite .upload siblings. Keep the original files and reconcile any newer
reservations before resuming with older history.
