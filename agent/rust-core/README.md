# DemoLens offline discovery

This experimental desktop component runs only on explicit invocation. It has no network client, background watcher, login, parser or uploader. Keep the separate Python Downloads importer stopped during testing. Its consent and retry files are independent. Rendering-only mode uses `--worker` on the Python agent.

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
- `status` shows permission state, pending work (including active leases and delayed retries) and failed work. Duplicate hashes share one task. Pending work stays local until a consumer is integrated.
- `pause` blocks new work, invalidates leases and preserves tasks. `resume` enables manual scans again. An existing scan may finish reading its current file, but stale grants cannot enqueue it.
- `revoke` clears the grant and all task records. It leaves original files untouched. Run this explicitly before choosing a different folder.

## Storage and handoff

SQLite stores the chosen path, directory identity, task paths, sizes, hashes and retry state under the current user's local application data directory in `DemoLens/LocalQueue/queue.sqlite3`. It uses OS filesystem protections. It is unencrypted. Keep this directory private and outside the installation path. For rollback, stop invoking the CLI and preserve this directory.

The queue library grants a task for 120 seconds. Another process can recover expired work. The retry delays are 15, 30 and 60 seconds, with a maximum of four attempts. Only the current lease can complete or retry a task. A future consumer must recheck the permission, safely reopen the file and verify its digest before processing it. Local discovery grants no permission to transmit a demo. Python remains responsible for parsing.

## Local verification

Run in this directory. The benchmark generates temporary synthetic files, including duplicates. It reports scan p95 and throughput separately from queue and parser costs.

```sh
cargo fmt --all --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
cargo build --release --locked --example measure_discovery
/usr/bin/time -l target/release/examples/measure_discovery
```

The last command uses macOS time. On Linux use `/usr/bin/time -v`.
