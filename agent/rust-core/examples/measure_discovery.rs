//! Repeatable, synthetic discovery benchmark. No access to a configured queue.
use anyhow::{Result, ensure};
use demolens_core::discovery::{ScanEvent, scan, scan_granted_cancellable};
use demolens_core::queue::Queue;
use std::fs::File;
use std::io::Write;
use std::time::{Duration, Instant, SystemTime};

const PASSES: usize = 40;
const FILES: usize = 8;
const MIB: usize = 1024 * 1024;

fn main() -> Result<()> {
    let temp = tempfile::tempdir()?;
    let root = temp.path().canonicalize()?;
    let old = SystemTime::now() - Duration::from_secs(60);
    for index in 0..FILES {
        let mut file = File::create(root.join(format!("{index}.dem")))?;
        file.write_all(b"PBDEMS2\0")?;
        let block = vec![(index % 4) as u8; 64 * 1024];
        file.write_all(&block[8..])?;
        for _ in 1..(4 * MIB / block.len()) {
            file.write_all(&block)?;
        }
        file.set_modified(old)?;
    }

    let guarded = std::env::args().nth(1).as_deref() == Some("--check-grant");
    let state = tempfile::tempdir()?;
    let mut queue = Queue::open(&state.path().join("queue.sqlite3"))?;
    queue.allow(&root)?;
    let permission = queue.permission()?;
    let mut times = Vec::with_capacity(PASSES);
    let mut hashes = Vec::with_capacity(FILES);
    for _ in 0..PASSES {
        hashes.clear();
        let start = Instant::now();
        let mut take_demo = |demo: demolens_core::discovery::Demo| -> Result<()> {
            ensure!(demo.size == (4 * MIB) as u64);
            hashes.push(demo.sha256);
            Ok(())
        };
        if guarded {
            scan_granted_cancellable(&permission, |event| match event {
                ScanEvent::Demo(demo) => take_demo(demo),
                ScanEvent::CheckPermission => {
                    ensure!(queue.permission_current(&permission)?);
                    Ok(())
                }
            })?;
        } else {
            scan(&root, take_demo)?;
        }
        times.push(start.elapsed());
        hashes.sort_unstable();
        ensure!(hashes.len() == FILES);
        hashes.dedup();
        ensure!(hashes.len() == 4);
    }
    times.sort_unstable();
    let seconds = times.iter().sum::<Duration>().as_secs_f64();
    println!("sha256={hashes:?}");
    println!(
        "p95_ms={:.3} MiB/s={:.2}",
        times[(PASSES * 95).div_ceil(100) - 1].as_secs_f64() * 1000.0,
        (PASSES * FILES * 4) as f64 / seconds
    );
    Ok(())
}
