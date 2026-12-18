//! Explicit offline transfers to an operator-selected Python environment.
#[cfg(windows)]
use command_group::{CommandGroup, GroupChild as Child};
use demolens_core::scratch;
use std::fs::{self, File};
use std::io::Read;
use std::path::Path;
#[cfg(not(windows))]
use std::process::Child;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;

use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use anyhow::{Result, ensure};
use demolens_core::discovery::{copy_verified, folder_id};
use demolens_core::queue::{Lease, Permission, Queue, Summary};

const POLL: Duration = Duration::from_millis(200);
const RENEW: Duration = Duration::from_secs(25);
const MAX_OUTPUT: u64 = 4096;
pub const MAX_BATCH: usize = 32;

static INTERRUPTED: AtomicBool = AtomicBool::new(false);

pub fn install_interrupt() -> Result<()> {
    ctrlc::set_handler(|| INTERRUPTED.store(true, Ordering::Relaxed))?;
    Ok(())
}

#[derive(Debug)]
pub enum Failure {
    Busy,
    Runtime,
    Processing,
}

fn now() -> Result<u64> {
    Ok(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())
}

// Reap the child on cancellation, timeout and database errors before deleting its input.
struct Running(Child);
impl Drop for Running {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn invoke(
    python: &Path,
    work: &Path,
    args: &[&str],
    limit: Duration,
    mut check: impl FnMut() -> Result<()>,
) -> Result<()> {
    let mut command = Command::new(python);
    command
        .args(["-I", "-B", "-m", "demolens_parser"])
        .args(args)
        .current_dir(work)
        .env_clear()
        .env("TEMP", work)
        .env("TMP", work)
        .env("TMPDIR", work)
        .env("HOME", work)
        .env("RAYON_NUM_THREADS", "2")
        .env("OPENBLAS_NUM_THREADS", "1")
        .env("OMP_NUM_THREADS", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(windows)]
    if let Some(root) = std::env::var_os("SystemRoot") {
        command.env("SystemRoot", root);
    }
    ensure!(!INTERRUPTED.load(Ordering::Relaxed), "interrupted");
    check()?;
    let start = Instant::now();
    // A Windows virtual environment may launch a second process. Keep the entire
    // tree in one Job Object so a stopped launcher cannot orphan its interpreter.
    #[cfg(windows)]
    let mut child = Running(command.group().kill_on_drop(true).spawn()?);
    #[cfg(not(windows))]
    let mut child = Running(command.spawn()?);
    loop {
        ensure!(!INTERRUPTED.load(Ordering::Relaxed), "interrupted");
        check()?;
        ensure!(start.elapsed() < limit, "parser timeout");
        if let Some(status) = child.0.try_wait()? {
            ensure!(status.success(), "parser failed");
            return Ok(());
        }
        thread::sleep(POLL);
    }
}

fn read_summary(path: &Path) -> Result<Summary> {
    let meta = fs::symlink_metadata(path)?;
    ensure!(meta.is_file() && meta.len() <= MAX_OUTPUT, "invalid result");
    let mut bytes = Vec::new();
    File::open(path)?
        .take(MAX_OUTPUT + 1)
        .read_to_end(&mut bytes)?;
    ensure!(bytes.len() as u64 <= MAX_OUTPUT, "oversized result");
    Ok(serde_json::from_slice(&bytes)?)
}

fn check_folder(permission: &Permission) -> Result<()> {
    ensure!(
        folder_id(&permission.folder)? == permission.folder_id,
        "approved folder changed"
    );
    Ok(())
}

fn process(
    queue: &mut Queue,
    permission: &Permission,
    lease: &Lease,
    python: &Path,
    work: &Path,
    limit: Duration,
) -> Result<Summary> {
    let mut renewed = Instant::now();
    let mut check = || -> Result<()> {
        ensure!(!INTERRUPTED.load(Ordering::Relaxed), "interrupted");
        let stamp = now()?;
        ensure!(queue.is_current(permission, lease, stamp)?, "cancelled");
        check_folder(permission)?;
        if renewed.elapsed() >= RENEW {
            ensure!(queue.renew(lease, stamp)?, "expired");
            renewed = Instant::now();
        }
        Ok(())
    };
    {
        let mut input = File::create_new(work.join("input.dem"))?;
        let mut last = Instant::now();
        check()?;
        copy_verified(permission, lease, &mut input, || {
            if last.elapsed() >= POLL {
                check()?;
                last = Instant::now();
            }
            Ok(())
        })?;
    }
    invoke(
        python,
        work,
        &["parse-local", "input.dem", "--out", "summary.json"],
        limit,
        &mut check,
    )?;
    let summary = read_summary(&work.join("summary.json"))?;
    check()?;
    ensure!(
        queue.complete_with_summary(lease, now()?, &summary)?,
        "discarded result"
    );
    Ok(summary)
}

pub fn parse_one(
    queue: &mut Queue,
    state: &Path,
    python: &Path,
    limit: Duration,
) -> Result<Option<Summary>, Failure> {
    parse_ready(queue, state, python, limit, 1).map(|mut results| results.pop())
}

pub fn parse_ready(
    queue: &mut Queue,
    state: &Path,
    python: &Path,
    limit: Duration,
    count: usize,
) -> Result<Vec<Summary>, Failure> {
    if !(1..=MAX_BATCH).contains(&count) {
        return Err(Failure::Processing);
    }
    if !python.is_absolute() || !python.is_file() {
        return Err(Failure::Runtime);
    }
    #[cfg(windows)]
    if !python
        .extension()
        .is_some_and(|ext| ext.eq_ignore_ascii_case("exe"))
    {
        return Err(Failure::Runtime);
    }
    // The OS releases this lock even after a crash. Do not unlink the lock file.
    let permission = queue.permission().map_err(|_| Failure::Processing)?;
    let lock = scratch::lock_file(state).map_err(|_| Failure::Processing)?;
    lock.try_lock().map_err(|_| Failure::Busy)?;
    scratch::recover(state).map_err(|_| Failure::Processing)?;
    let stamp = now().map_err(|_| Failure::Processing)?;
    if !queue
        .has_ready_task(&permission, stamp)
        .map_err(|_| Failure::Processing)?
    {
        return Ok(Vec::new());
    }
    let check_batch = |queue: &Queue| -> Result<()> {
        ensure!(!INTERRUPTED.load(Ordering::Relaxed), "interrupted");
        ensure!(queue.permission_current(&permission)?, "cancelled");
        check_folder(&permission)
    };
    check_batch(queue).map_err(|_| Failure::Processing)?;
    let scratch = scratch::create(state).map_err(|_| Failure::Processing)?;
    // Keep the interpreter path intact for virtual environments. The probe runs before claim.
    invoke(
        python,
        scratch.path(),
        &["parse-local-check", "--out", "ready.txt"],
        Duration::from_secs(30),
        || check_batch(queue),
    )
    .map_err(|_| {
        if check_batch(queue).is_ok() {
            Failure::Runtime
        } else {
            Failure::Processing
        }
    })?;
    // A no-op executable returning success must never consume a task.
    const MARKER: &[u8] = b"demolens-local-v1";
    let ready = scratch.path().join("ready.txt");
    if !fs::symlink_metadata(&ready).is_ok_and(|m| m.is_file() && m.len() == MARKER.len() as u64)
        || !fs::read(&ready).is_ok_and(|data| data == MARKER)
    {
        return Err(Failure::Runtime);
    }
    drop(scratch);

    let mut results = Vec::with_capacity(count);
    for _ in 0..count {
        check_batch(queue).map_err(|_| Failure::Processing)?;
        let stamp = now().map_err(|_| Failure::Processing)?;
        if !queue
            .has_ready_task(&permission, stamp)
            .map_err(|_| Failure::Processing)?
        {
            break;
        }
        let scratch = scratch::create(state).map_err(|_| Failure::Processing)?;
        check_batch(queue).map_err(|_| Failure::Processing)?;
        let Some(lease) = queue
            .claim_for(&permission, now().map_err(|_| Failure::Processing)?)
            .map_err(|_| Failure::Processing)?
        else {
            // The grant might have changed while waiting on the database.
            check_batch(queue).map_err(|_| Failure::Processing)?;
            break;
        };
        match process(queue, &permission, &lease, python, scratch.path(), limit) {
            Ok(summary) => results.push(summary),
            Err(_) => {
                if let Ok(stamp) = now() {
                    let _ = queue.retry(&lease, stamp);
                }
                return Err(Failure::Processing);
            }
        }
    }
    Ok(results)
}

#[cfg(test)]
mod tests;
