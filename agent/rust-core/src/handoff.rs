//! One explicit, offline transfer to an operator-selected Python environment.
use crate::scratch;
#[cfg(windows)]
use command_group::{CommandGroup, GroupChild as Child};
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
use demolens_core::discovery::copy_verified;
use demolens_core::queue::{Lease, Permission, Queue, Summary};

const POLL: Duration = Duration::from_millis(200);
const RENEW: Duration = Duration::from_secs(25);
const MAX_OUTPUT: u64 = 4096;

static INTERRUPTED: AtomicBool = AtomicBool::new(false);

pub fn install_interrupt() -> Result<()> {
    ctrlc::set_handler(|| INTERRUPTED.store(true, Ordering::Relaxed))?;
    Ok(())
}

fn lock_file(state: &Path) -> Result<File> {
    Ok(File::options()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(state.join("parser.lock"))?)
}

pub fn recover_idle(state: &Path) -> Result<()> {
    let lock = lock_file(state)?;
    match lock.try_lock() {
        Ok(()) => scratch::recover(state),
        Err(std::fs::TryLockError::WouldBlock) => Ok(()),
        Err(std::fs::TryLockError::Error(error)) => Err(error.into()),
    }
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
        check,
    )?;
    let summary = read_summary(&work.join("summary.json"))?;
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
    let lock = lock_file(state).map_err(|_| Failure::Processing)?;
    lock.try_lock().map_err(|_| Failure::Busy)?;
    scratch::recover(state).map_err(|_| Failure::Processing)?;
    let scratch = scratch::create(state).map_err(|_| Failure::Processing)?;
    // Keep the interpreter path intact for virtual environments. The probe runs before claim.
    invoke(
        python,
        scratch.path(),
        &["parse-local-check", "--out", "ready.txt"],
        Duration::from_secs(30),
        || {
            ensure!(queue.permission_current(&permission)?, "cancelled");
            Ok(())
        },
    )
    .map_err(|_| {
        if queue.permission_current(&permission).unwrap_or(false) {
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
    let stamp = now().map_err(|_| Failure::Processing)?;
    let Some(lease) = queue
        .claim_for(&permission, stamp)
        .map_err(|_| Failure::Processing)?
    else {
        return Ok(None);
    };
    match process(queue, &permission, &lease, python, scratch.path(), limit) {
        Ok(summary) => Ok(Some(summary)),
        Err(_) => {
            if let Ok(stamp) = now() {
                let _ = queue.retry(&lease, stamp);
            }
            Err(Failure::Processing)
        }
    }
}

#[cfg(test)]
mod tests;
