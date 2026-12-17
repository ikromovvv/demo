//! Local copy and integrity check on a generated file. No parser or real queue.
use anyhow::{Result, ensure};
use demolens_core::discovery::{copy_verified, scan_granted};
use demolens_core::queue::Queue;
use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::io::{Read, Write};
use std::time::{Duration, Instant, SystemTime};

fn main() -> Result<()> {
    let root = tempfile::tempdir()?;
    let folder = root.path().canonicalize()?.join("approved");
    fs::create_dir(&folder)?;
    let mut file = File::create(folder.join("example.dem"))?;
    let mut chunk = vec![57; 64 * 1024];
    chunk[..8].copy_from_slice(b"PBDEMS2\0");
    for _ in 0..128 {
        file.write_all(&chunk)?;
    }
    file.set_modified(SystemTime::now() - Duration::from_secs(60))?;
    drop(file);

    let mut queue = Queue::open(&root.path().join("queue.sqlite3"))?;
    queue.allow(&folder)?;
    let grant = queue.permission()?;
    scan_granted(&folder, &grant.folder_id, |item| {
        queue.enqueue(&grant, &item)?;
        Ok(())
    })?;
    let lease = queue.claim(1)?.expect("synthetic input");
    let mut times = Vec::new();
    let output = root.path().join("input.dem");
    for _ in 0..40 {
        let start = Instant::now();
        let mut snapshot = File::create(&output)?;
        copy_verified(&grant, &lease, &mut snapshot, || Ok(()))?;
        drop(snapshot);
        times.push(start.elapsed());
    }
    let mut digest = Sha256::new();
    let mut snapshot = File::open(output)?;
    loop {
        let size = snapshot.read(&mut chunk)?;
        if size == 0 {
            break;
        }
        digest.update(&chunk[..size]);
    }
    ensure!(hex::encode(digest.finalize()) == lease.sha256);
    times.sort_unstable();
    let seconds = times.iter().sum::<Duration>().as_secs_f64();
    println!(
        "sha256={} p95_ms={:.3} MiB/s={:.2}",
        lease.sha256,
        times[37].as_secs_f64() * 1000.0,
        320.0 / seconds
    );
    Ok(())
}
