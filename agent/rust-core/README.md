# DemoLens offline discovery

This experimental desktop component runs only on explicit invocation. It can pass one verified snapshot to an installed Python parser. Only explicit account commands contact a server. Discovery and parsing stay offline. There is no background watcher or demo uploader. Keep the separate Python Downloads importer stopped during testing. Its consent and retry files are independent. Rendering-only mode uses `--worker` on the Python agent.

## Windows quick check

Use a dedicated folder containing only your own unpacked CS2 demos. With stable Rust and the MSVC build tools installed, run these commands from the repository root.

```powershell
cargo build --locked --release --manifest-path agent/rust-core/Cargo.toml
$cli = ".\agent\rust-core\target\release\demolens-local.exe"
& $cli --lang uz status
& $cli --lang uz allow "C:\MyDemos"
& $cli --lang uz scan
& $cli --lang uz status
```

The same commands work on macOS and Linux with the executable at `agent/rust-core/target/release/demolens-local`. Choose a real directory, with no symbolic links, junctions or parent traversal along its path. The selected directory must be separate from the queue. The language is selected by `--lang`, then `DEMOLENS_LANG`, then the system language, with English fallback.

- `allow FOLDER` grants access to one directory. The queue checks the directory identity to detect a replacement at the same path.
- `scan` checks direct children once. It considers regular .dem files up to 600 MiB that have been unchanged for at least three seconds. It checks the CS2 header and hashes the file in 64 KiB blocks. Header detection alone cannot prove a recording is complete. Run the scan again after an in-progress copy finishes.
- `retry-failed` searches the active, unpaused folder for failed tasks. Files with unrelated sizes skip hashing. Only an exact SHA-256 match returns to the queue, even after a rename. Ordinary scans leave failed tasks alone. Use `parse-one` separately when ready.
- `status` shows permission state, pending work (including active leases and delayed retries) and failed work. Duplicate hashes share one task. After parsing, this command also shows the latest round and highlight totals.
- `pause` blocks new work, invalidates leases and preserves tasks. `resume` enables manual scans again. An existing scan may finish reading its current file, but stale grants cannot enqueue it.
- `revoke` clears the grant and all task records. It leaves original files untouched. Run this explicitly before choosing a different folder.

## Parse one file offline

Use a trusted Python 3.12 installation. From the repository root, create a separate environment once and install the local parser with its dependencies. Installation needs access to the package registry.

```powershell
py -3.12 -m venv out/local-parser
$python = (Resolve-Path .\out\local-parser\Scripts\python.exe).Path
& $python -m pip install ./services/parser-worker
& $cli --lang uz parse-one $python
& $cli --lang uz status
```

Run `parse-one` once for each ready task. On Unix, use the absolute path of the environment's `bin/python`. The selected interpreter and its installed packages execute with your account permissions. Only supply an interpreter you trust. The readiness check verifies protocol support, it cannot authenticate the executable.

The agent runs one parser at a time. With a valid interpreter path, an idle queue recovers expired leases and abandoned workspaces without starting Python. An idle result does not verify the parser installation. It verifies the current grant, copies a single demo into a private temporary directory and checks the SHA-256 before launching Python. Allow free space for a full copy. The readiness check times out after 30 seconds and parsing after five minutes. Pause or revoke from a second terminal to stop the active parser. A failed readiness check consumes no queue attempt. Parse failures use the queue retry policy.

The result contains the schema version, digest, size, parser version, round count and highlight count. The local transaction records the summary and marks the task complete together. A stale lease cannot publish a result. Revoke clears the summaries too. Ctrl+C requests cleanup. A hard crash can leave a raw copy in the private queue directory until a later `status`, `revoke`, `scan` or parser invocation recovers it. Stop the old process before recovering.

## Optional device pairing

Use a trusted HTTPS API origin without a path. Replace the example address with the address of your own installation. Its FRONTEND_URL must also use HTTPS. The HTTP development server cannot be paired.

```powershell
& $cli --lang uz link https://api.example.org
& $cli --lang uz whoami
& $cli --lang uz unlink
```

Check the server and website before entering the displayed code on the signed-in website. Never share the code. Check the account name, account ID, device ID and API origin shown on success. Pairing grants no directory access. The server receives the device name, OS and version. No demo or summary is sent by these commands.

Tokens are stored together in Windows Credential Manager, macOS Keychain or Linux Secret Service. An unlocked OS credential store is required. A private installation identifier in local app data separates key lookups even if Windows credentials roam. Do not clone the local state directory between PCs. Rotation removes the old refresh token from the stored record before sending it. If the response is lost, revoke the device on the website, run `forget-local` and pair again.

`unlink` revokes the verified device and clears its local credentials. `forget-local` only removes local credentials. Neither changes the local queue. `revoke` affects only the offline folder and queue. Before rolling back to an older binary, unlink while the API still supports it or revoke on the website and run `forget-local`.

## Storage and handoff

SQLite stores the chosen path, directory identity, task paths, sizes, hashes and retry state under the current user's local application data directory in `DemoLens/LocalQueue/queue.sqlite3`. It uses OS filesystem protections. It is unencrypted. Keep this directory private and outside the installation path. For rollback, stop invoking the CLI and preserve this directory.

The queue library grants a task for 120 seconds. Another process can recover expired work. The retry delays are 15, 30 and 60 seconds, with a maximum of four attempts. Only the current lease can complete or retry a task. The local parser command rechecks permission, reopens the file and verifies the copied bytes against its queued digest. Local discovery grants no permission to transmit a demo. Python remains responsible for parsing.

## Local verification

Run in this directory. The benchmark generates temporary synthetic files, including duplicates. It reports scan p95 and throughput separately from queue and parser costs.

```sh
cargo fmt --all --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
cargo build --release --locked --examples
/usr/bin/time -l target/release/examples/measure_discovery
/usr/bin/time -l target/release/examples/measure_handoff
```

The last two commands use macOS time. On Linux use `/usr/bin/time -v`.

## Send one private summary

The server administrator must run Django migrations and set `LOCAL_SUMMARY_SYNC_ENABLED=1` on the API. Keep it off until your retention policy and HTTPS deployment are ready. Pair the device, run a successful offline parse, then run `demolens-local --lang uz sync-one` from an interactive terminal.

Check the account, device, HTTPS origin and the six fields in the preview. Type `SEND` on its own line to send this one summary. Any other response cancels. The CLI checks the account, grant, folder identity and latest summary again after confirmation. Pause and revoke invalidate pending confirmations. They cannot recall an in-flight request.

Only the schema version, SHA-256, file size, parser version, round count and highlight count leave the queue. The digest can identify the same file across sources. The server stores private, unverified metadata. This creates no match, ranking, rendering job or AI request. If a receipt is lost, check the account export first. Sending the same summary again returns the same ID. Conflicting counts for the same account, digest and parser version are rejected.

Folder revocation and device unlinking leave server records in place. The signed-in account can inspect `unverified_local_summaries` in `GET /api/v1/auth/me/export` and remove a record via `DELETE /api/v1/auth/me/local-summaries/<id>`. Deleting the account removes these records. To roll back writes, turn the flag off and restart API workers. Keep the table and export and deletion routes available.

## Real replay acceptance on native runners

The desktop queue CI matrix downloads a pinned public CS2 fixture and verifies its SHA-256 before running the production local queue and Python handoff against a private temporary directory. It checks duplicate drafts of the same file, pause state after reopening, the parsed round and highlight counts, and revocation while preserving the original inputs. For a local repeat, install the parser into a trusted Python 3.12 environment, then run this command from the repository root.

```sh
python scripts/check_native_real_queue.py
```

Use --demo with an existing copy of the same public fixture to avoid another download. This acceptance covers the offline queue on native runner operating systems. Account linking and the desktop window retain separate tests.

## Offline Windows package check

Build the verifier with `cargo build --locked --release --bin demolens-verify` from a trusted checkout. Supply `DEMOLENS_UPDATE_PUBLIC_KEY_HEX` through trusted operator configuration. This is the 32-byte Ed25519 **public** key encoded in hex. Never take the verifier, public key, installed version or command from a candidate package.

```powershell
.\target\release\demolens-verify.exe render-agent windows-x86_64 stable 0.8.1 release.json release.sig candidate.zip
```

Choose the installed product (`desktop` or `render-agent`), target (`windows-x86_64` or `windows-aarch64`), channel (`stable`, `beta` or `nightly`) and actual installed SemVer. A release publisher signs the exact UTF-8 manifest bytes with Ed25519 and supplies a detached raw 64-byte signature. The JSON object contains exactly these fields.

| Field | Value |
|---|---|
| schema | Integer 1 |
| product, target, channel | Strings matching the selected product, target and channel |
| version | A higher SemVer precedence, without a prerelease suffix on stable |
| expires_at | Future Unix timestamp in seconds |
| size_bytes | Integer from 1 through 536870912 |
| sha256 | SHA-256 of the entire artifact, 64 hexadecimal digits |

The manifest limit is 8 KiB. Missing trust configuration, expired metadata, signature mismatch and package mismatch all produce a nonzero exit and `{"verified":false}`. A successful check returns exit code zero with `verified`, `version` and `size_bytes`. The result covers only the bytes read during that invocation. A future installer must bind the check to the exact bytes it uses. No package is fetched, extracted, installed or executed. No trust root ships here, and automatic updates remain disabled.

### Stage an authenticated package offline

Append `--stage DESTINATION` to the verification command to save a new package.
For example, use `--stage .\private-staging\candidate.zip` with a directory
provisioned in advance. Keep it outside the queue and installation trees.
Use a trusted local path whose ancestors cannot be replaced by other users.
The verifier rejects linked staging directories and Windows reparse points.
On Unix the directory must belong to the caller and exclude group and other
access. On Windows the temporary file inherits the directory ACL. The operator
must restrict and check this ACL before use.

The command writes a temporary file as it hashes the same stream. It checks
length and digest, syncs the file and publishes it without replacing any
existing destination. Success adds `"staged":true` to the verification result.
The verifier holds a lock on its private workspace until staging ends. After a
process crash, the next authenticated staging run in the same directory
removes abandoned workspaces whose ownership marker matches their name and
whose contents match the staging layout. Active workspaces, unknown files,
and unmarked temporary files from earlier versions are preserved. A crash
before the ownership marker is complete can leave an empty workspace for
manual cleanup. Staging inputs and destinations must be outside the
reserved workspace paths. Never use an unpublished file as a verified package.
Before installation, verify the bytes again under a trusted installer.
To roll back, omit the flag and remove only staging files you own.
