//! Temporary parser data. The caller must hold the parser lock while using this module.

use std::fs::{self, File, Metadata, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};

use anyhow::Result;

const PREFIX: &str = "parse-";
const MARKER: &str = ".demolens-owner";
const SIGNATURE: &[u8] = b"DemoLens local parser workspace v1\n";

pub struct Scratch {
    path: PathBuf,
}

impl Scratch {
    pub fn path(&self) -> &Path {
        &self.path
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        // If an open file or interrupted cleanup leaves data behind, retry next time.
        let _ = remove_owned(&self.path);
    }
}

pub fn create(state: &Path) -> Result<Scratch> {
    let mut builder = tempfile::Builder::new();
    builder.prefix(PREFIX);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        builder.permissions(fs::Permissions::from_mode(0o700));
    }
    let directory = builder.tempdir_in(state)?;
    let mut marker = OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(directory.path().join(MARKER))?;
    marker.write_all(SIGNATURE)?;
    // Persist the marker before depositing any private files in this directory.
    marker.sync_all()?;
    #[cfg(unix)]
    File::open(directory.path())?.sync_all()?;
    Ok(Scratch {
        path: directory.keep(),
    })
}

pub fn lock_file(state: &Path) -> Result<File> {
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
        Ok(()) => recover(state),
        Err(std::fs::TryLockError::WouldBlock) => Ok(()),
        Err(std::fs::TryLockError::Error(error)) => Err(error.into()),
    }
}
pub fn recover(state: &Path) -> Result<()> {
    for entry in fs::read_dir(state)? {
        let entry = entry?;
        if entry
            .file_name()
            .to_str()
            .is_some_and(|name| name.starts_with(PREFIX))
        {
            remove_owned(&entry.path())?;
        }
    }
    Ok(())
}

/// Only descend into real directories with a real regular marker owned by this application.
fn remove_owned(path: &Path) -> io::Result<()> {
    let Some(directory) = metadata(path)? else {
        return Ok(());
    };
    if !directory.is_dir() || redirected(&directory) {
        return Ok(());
    }
    let marker = path.join(MARKER);
    let Some(info) = metadata(&marker)? else {
        return Ok(());
    };
    if !info.is_file() || redirected(&info) || info.len() != SIGNATURE.len() as u64 {
        return Ok(());
    }
    let mut signature = Vec::new();
    File::open(&marker)?
        .take(SIGNATURE.len() as u64 + 1)
        .read_to_end(&mut signature)?;
    if signature != SIGNATURE {
        return Ok(());
    }

    // Keep the marker until all payload files are gone so cleanup can resume after a crash.
    for entry in fs::read_dir(path)? {
        let entry = entry?;
        if entry.file_name() == MARKER {
            continue;
        }
        let candidate = entry.path();
        let Some(info) = metadata(&candidate)? else {
            continue;
        };
        if info.is_dir() {
            // std's recursive removal does not traverse links, including directory junctions.
            fs::remove_dir_all(candidate)?;
        } else {
            fs::remove_file(candidate)?;
        }
    }
    fs::remove_file(marker)?;
    fs::remove_dir(path)
}

fn metadata(path: &Path) -> io::Result<Option<Metadata>> {
    match fs::symlink_metadata(path) {
        Ok(info) => Ok(Some(info)),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(error),
    }
}

fn redirected(info: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
        info.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
    }
    #[cfg(not(windows))]
    info.file_type().is_symlink()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recovers_abandoned_work_and_preserves_unowned_directories() -> Result<()> {
        let state = tempfile::tempdir()?;
        let abandoned = create(state.path())?;
        let path = abandoned.path().to_owned();
        fs::write(path.join("input.dem"), b"private bytes")?;
        fs::create_dir(path.join("inner"))?;
        fs::write(path.join("inner").join("summary.json"), b"private summary")?;
        std::mem::forget(abandoned);

        let unowned = state.path().join("parse-unowned");
        fs::create_dir(&unowned)?;
        fs::write(unowned.join(MARKER), vec![0; SIGNATURE.len()])?;
        fs::write(unowned.join("input.dem"), b"original")?;
        let original = state.path().join("original.dem");
        fs::write(&original, b"original")?;

        recover(state.path())?;
        recover(state.path())?;
        assert!(!path.exists());
        assert_eq!(fs::read(&original)?, b"original");
        assert_eq!(fs::read(unowned.join("input.dem"))?, b"original");
        Ok(())
    }

    #[test]
    fn normal_cleanup_removes_the_workspace() -> Result<()> {
        let state = tempfile::tempdir()?;
        let scratch = create(state.path())?;
        let path = scratch.path().to_owned();
        fs::write(path.join("input.dem"), b"private bytes")?;
        drop(scratch);
        assert!(!path.exists());
        Ok(())
    }

    #[cfg(windows)]
    #[test]
    fn skips_an_abandoned_workspace_junction() -> Result<()> {
        use std::os::windows::process::CommandExt;
        use std::process::Command;

        let outside = tempfile::tempdir()?;
        fs::write(outside.path().join(MARKER), SIGNATURE)?;
        fs::write(outside.path().join("input.dem"), b"keep me")?;

        let state = tempfile::tempdir()?;
        let target = outside.path().to_str().expect("Unicode temp path");
        let workspace_link = state.path().join("parse-directory-link");
        let link = workspace_link.to_str().expect("Unicode temp path");
        let command = format!(r#"mklink /J "{link}" "{target}""#);
        let result = Command::new("cmd")
            .raw_arg("/D /S /C")
            .raw_arg(command)
            .output()?;
        assert!(result.status.success(), "{result:?}");

        recover(state.path())?;
        assert_eq!(fs::read(outside.path().join("input.dem"))?, b"keep me");
        fs::remove_dir(workspace_link)?;
        Ok(())
    }

    #[cfg(unix)]
    #[test]
    fn skips_redirected_workspaces_and_markers() -> Result<()> {
        use std::os::unix::fs::symlink;

        let outside = tempfile::tempdir()?;
        let real = outside.path().join(MARKER);
        fs::write(&real, SIGNATURE)?;
        fs::write(outside.path().join("input.dem"), b"keep me")?;

        let state = tempfile::tempdir()?;
        let workspace_link = state.path().join("parse-directory-link");
        symlink(outside.path(), &workspace_link)?;
        let marker_link = state.path().join("parse-marker-link");
        fs::create_dir(&marker_link)?;
        symlink(&real, marker_link.join(MARKER))?;

        let owned = create(state.path())?;
        let inner_link = owned.path().join("outside");
        symlink(outside.path(), &inner_link)?;
        drop(owned);

        recover(state.path())?;
        assert!(workspace_link.is_symlink());
        assert!(marker_link.join(MARKER).is_symlink());
        assert_eq!(fs::read(outside.path().join("input.dem"))?, b"keep me");
        Ok(())
    }
}
