//! Shared local queue operations for the desktop window and command line.
use std::collections::HashMap;
use std::fs::{self, DirBuilder};
use std::path::{Path, PathBuf};

use anyhow::{Result, bail, ensure};
use serde::Serialize;

use crate::discovery::{
    DiscoveryCache, ScanEvent, approved_folder, scan_granted_sizes, scan_incremental,
};
use crate::queue::{Queue, Status};
use crate::scratch;

#[derive(Debug)]
pub enum LocalError {
    MissingPermission,
    Paused,
    RevokeFirst,
}

impl std::fmt::Display for LocalError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "{self:?}")
    }
}

impl std::error::Error for LocalError {}

pub fn private_subdirectory(path: &Path) -> Result<()> {
    #[cfg(unix)]
    let created = {
        use std::os::unix::fs::DirBuilderExt;
        DirBuilder::new().mode(0o700).create(path)
    };
    #[cfg(not(unix))]
    let created = DirBuilder::new().create(path);
    match created {
        Ok(()) => {}
        Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => {}
        Err(error) => return Err(error.into()),
    }
    let metadata = fs::symlink_metadata(path)?;
    if !metadata.is_dir() || metadata.file_type().is_symlink() {
        bail!("invalid state directory");
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if metadata.file_attributes() & 0x400 != 0 {
            bail!("redirected state directory");
        }
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if metadata.mode() & 0o077 != 0 || metadata.uid() != unsafe { libc::geteuid() } {
            bail!("state directory must be private");
        }
    }
    Ok(())
}

pub fn default_state_directory() -> Result<PathBuf> {
    let base =
        dirs::data_local_dir().ok_or_else(|| anyhow::anyhow!("missing user data directory"))?;
    fs::create_dir_all(&base)?;
    let root = base.join("DemoLens");
    private_subdirectory(&root)?;
    let state = root.join("LocalQueue");
    private_subdirectory(&state)?;
    Ok(state.canonicalize()?)
}

fn overlaps(left: &Path, right: &Path) -> bool {
    // Both paths are canonical. Windows folders can be addressed with case variants.
    #[cfg(windows)]
    let left_lower = PathBuf::from(left.to_string_lossy().to_lowercase());
    #[cfg(windows)]
    let right_lower = PathBuf::from(right.to_string_lossy().to_lowercase());
    #[cfg(windows)]
    let (left, right) = (left_lower.as_path(), right_lower.as_path());
    left.starts_with(right) || right.starts_with(left)
}

pub fn require_grant(status: &Status) -> Result<()> {
    if status.folder.is_none() {
        return Err(LocalError::MissingPermission.into());
    }
    if status.paused {
        return Err(LocalError::Paused.into());
    }
    Ok(())
}

pub fn open_queue(state: &Path) -> Result<Queue> {
    let database = state.join("queue.sqlite3");
    match fs::symlink_metadata(&database) {
        Ok(metadata) if !metadata.file_type().is_file() => bail!("invalid queue database"),
        Err(error) if error.kind() != std::io::ErrorKind::NotFound => return Err(error.into()),
        _ => {}
    }
    Queue::open(&database)
}

pub enum Action {
    Status,
    Allow(PathBuf),
    Scan,
    ScanIf(String),
    RetryFailed,
    RetryFailedIf(String),
    Pause,
    PauseIf(String),
    Resume,
    ResumeIf(String),
    Revoke,
    RevokeIf(String),
}

#[derive(Debug, Serialize)]
pub struct Counts {
    pub rounds: u64,
    pub highlights: u64,
}

/// A view of the queue with no file paths, file hashes, or credentials.
#[derive(Debug, Serialize)]
pub struct Snapshot {
    pub granted: bool,
    pub grant: Option<String>,
    pub paused: bool,
    pub pending: u64,
    pub failed: u64,
    pub progress: crate::queue::TaskProgress,
    pub latest: Option<Counts>,
    pub added: Option<u64>,
    pub cancelled: bool,
}

pub fn run(action: Action) -> Result<Snapshot> {
    run_in(action, &default_state_directory()?)
}

/// Run against an already prepared private state directory.
pub fn run_in(action: Action, state: &Path) -> Result<Snapshot> {
    let mut queue = open_queue(state)?;
    let mut added = None;
    let mut scan_permission = None;
    match action {
        Action::Status => {}
        Action::Allow(folder) => {
            let folder = approved_folder(&folder)?;
            let resolved = folder.canonicalize()?;
            if overlaps(&resolved, &state.canonicalize()?) {
                bail!("discovery folder overlaps queue storage");
            }
            if queue
                .status()?
                .folder
                .is_some_and(|previous| previous != folder)
            {
                return Err(LocalError::RevokeFirst.into());
            }
            queue.allow(&folder)?;
        }
        Action::Pause => queue.pause()?,
        Action::PauseIf(generation) => queue.pause_if(&generation)?,
        Action::Resume => queue.resume()?,
        Action::ResumeIf(generation) => queue.resume_if(&generation)?,
        Action::Revoke => queue.revoke()?,
        Action::RevokeIf(generation) => queue.revoke_if(&generation)?,
        Action::Scan | Action::ScanIf(_) | Action::RetryFailed | Action::RetryFailedIf(_) => {
            let retry_failed = matches!(action, Action::RetryFailed | Action::RetryFailedIf(_));
            let permission = match action {
                Action::ScanIf(generation) | Action::RetryFailedIf(generation) => {
                    let permission = queue.permission_if(&generation)?;
                    scratch::recover_idle(state)?;
                    permission
                }
                _ => {
                    scratch::recover_idle(state)?;
                    require_grant(&queue.status()?)?;
                    queue.permission()?
                }
            };
            let mut count = 0;
            let failed_sizes = retry_failed.then(|| queue.failed_sizes()).transpose()?;
            if failed_sizes.as_ref().is_none_or(|sizes| !sizes.is_empty()) {
                let accepts_size = |size| {
                    failed_sizes
                        .as_ref()
                        .is_none_or(|sizes| sizes.contains(&size))
                };
                scan_granted_sizes(&permission, accepts_size, |event| {
                    match event {
                        ScanEvent::CheckPermission => ensure!(
                            queue.permission_current(&permission)?,
                            "scan permission changed"
                        ),
                        ScanEvent::Demo(demo) => {
                            let accepted = if retry_failed {
                                queue.retry_failed(&permission, &demo)?
                            } else {
                                queue.enqueue(&permission, &demo)?
                            };
                            count += u64::from(accepted);
                        }
                    }
                    Ok(())
                })?;
            }
            added = Some(count);
            scan_permission = Some(permission);
        }
    }
    if scan_permission.is_none() {
        scratch::recover_idle(state)?;
    }
    snapshot(&queue, scan_permission.as_ref(), added)
}

/// Session-local hints tied to the exact active folder grant.
#[derive(Default)]
pub struct FolderWatch {
    grant: String,
    cache: DiscoveryCache,
}

impl FolderWatch {
    pub fn scan(&mut self, grant: &str, active: impl Fn() -> bool) -> Result<Snapshot> {
        self.scan_in(grant, &default_state_directory()?, active)
    }

    pub fn scan_in(
        &mut self,
        grant: &str,
        state: &Path,
        active: impl Fn() -> bool,
    ) -> Result<Snapshot> {
        let result = self.scan_once(grant, state, active);
        if result.is_err() {
            *self = Self::default();
        }
        result
    }

    fn scan_once(
        &mut self,
        grant: &str,
        state: &Path,
        active: impl Fn() -> bool,
    ) -> Result<Snapshot> {
        let mut queue = open_queue(state)?;
        let permission = queue.permission_if(grant)?;
        if self.grant != grant {
            self.cache = DiscoveryCache::default();
            self.grant = grant.to_owned();
        }
        let mut positions = HashMap::<String, usize>::new();
        let mut candidates = Vec::<Vec<_>>::new();
        scan_incremental(&permission, &mut self.cache, |event| {
            ensure!(active(), "folder watch stopped");
            match event {
                ScanEvent::CheckPermission => ensure!(
                    queue.permission_current(&permission)?,
                    "scan permission changed"
                ),
                ScanEvent::Demo(demo) => {
                    let position = *positions.entry(demo.sha256.clone()).or_insert_with(|| {
                        candidates.push(Vec::new());
                        candidates.len() - 1
                    });
                    candidates[position].push(demo);
                }
            }
            Ok(())
        })?;
        let mut added = 0;
        for paths in candidates {
            ensure!(active(), "folder watch stopped");
            added += u64::from(queue.retain_discovered_path(&permission, &paths)?);
        }
        ensure!(active(), "folder watch stopped");
        snapshot(&queue, Some(&permission), Some(added))
    }
}

fn snapshot(
    queue: &Queue,
    permission: Option<&crate::queue::Permission>,
    added: Option<u64>,
) -> Result<Snapshot> {
    let (status, summary, grant) = queue.snapshot(permission)?;
    Ok(Snapshot {
        granted: status.folder.is_some(),
        grant,
        paused: status.paused,
        pending: status.pending,
        failed: status.failed,
        progress: status.progress,
        latest: summary.map(|summary| Counts {
            rounds: summary.rounds,
            highlights: summary.highlights,
        }),
        added,
        cancelled: false,
    })
}
