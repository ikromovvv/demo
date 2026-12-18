# DemoLens desktop queue

This development build shares the local SQLite queue with [demolens-local](../../agent/rust-core/README.md). Folder monitoring is off when the window opens. Stop the previous Downloads importer before trying it. The window can grant access to one folder, scan, pause, resume, refresh and revoke. Use the CLI for local parsing and any separately approved account operations.

When tasks have exhausted their retries, fix the underlying problem and choose **Retry failed demos** with the folder active. This only queues matching files again. Missing or changed files remain failed. Pause or revoke to interrupt the search.

The queue panel shows tasks ready to process, waiting for their next retry, processing, awaiting recovery after an interrupted lease, completed and failed. Refresh to see a new snapshot. Reading these counts does not start parsing or requeue an expired lease. The CLI parser recovers expired work when it next checks for a task. A paused queue can still contain ready tasks.

Choose **Watch folder** to check the approved folder while the window is open, with ten seconds between scans. The first check reads eligible demos. Later checks skip hashing when file identity and change metadata still match the previous scan. If the filesystem cannot provide those details, the app hashes the file again. A manual scan reads the files again. Stop watching, pausing, removing access, or closing the app ends monitoring. Watching only adds demos to the local queue.

## Run locally

Use Node 24, stable Rust and your platform's Tauri 2 build prerequisites. On Windows use the MSVC Rust toolchain, Visual Studio C++ build tools and WebView2. On macOS install Xcode build tools. Linux requires WebKitGTK 4.1 and GTK development packages.

From this directory, build a local binary with bundled UI assets.

```sh
npm ci
npm test
npm run build
cargo build --release --locked --manifest-path src-tauri/Cargo.toml --features custom-protocol
```

Launch `src-tauri/target/release/demolens-desktop.exe` on Windows or `src-tauri/target/release/demolens-desktop` on macOS/Linux. This path assumes Cargo's default target directory. For development only, use `npm run tauri dev` on a trusted machine with port 1420 free. A browser tab alone cannot operate the queue.

## Privacy and recovery

The native folder picker grants local access. The webview receives counts and a random grant identifier. Scan, pause, resume and revoke each require the identifier displayed when the action was requested. If another window or the CLI replaces or pauses the grant, stale commands fail and the window requests fresh status. Check the updated state before retrying. It receives no paths, file digests, tokens or command strings. A scan rechecks the grant before opening a demo and after 1 MiB or 50 ms of read progress. An OS read already in progress can finish first. Pausing keeps the queue. Revoking removes the queue and local summaries. Original demos and previously sent summaries stay where they are.

To roll back, close the window and use the CLI. Keep the existing private application data directory. This release does not install a startup task, updater or system service.
