//! Permissioned, nonrecursive discovery of completed CS2 demos.

use std::collections::HashMap;
use std::ffi::{OsStr, OsString};
use std::fs::{File, Metadata};
use std::io::{self, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::time::{Duration, SystemTime};

use anyhow::{Context, Result, ensure};
use sha2::{Digest, Sha256};

use crate::queue::{Lease, Permission};

pub const MIN_DEMO_AGE: Duration = Duration::from_secs(3);
pub const MAX_DEMO_BYTES: u64 = 600 * 1024 * 1024;
const MAGIC: &[u8; 8] = b"PBDEMS2\0";
const BUFFER_BYTES: usize = 64 * 1024;

#[derive(Debug, PartialEq, Eq)]
pub struct Demo {
    pub path: PathBuf,
    pub sha256: String,
    pub size: u64,
}

/// Validate and return an absolute path suitable for recording as a grant.
pub fn approved_folder(path: &Path) -> Result<PathBuf> {
    let path = absolute_folder_path(path)?;
    platform::open_folder(&path).context("Open approved folder")?;
    Ok(path)
}

/// Identify the directory through the same no-follow traversal used for scans.
pub fn folder_id(path: &Path) -> Result<Vec<u8>> {
    let path = absolute_folder_path(path)?;
    let folder = platform::open_folder(&path).context("Open approved folder")?;
    Ok(folder.id()?)
}

fn absolute_folder_path(path: &Path) -> Result<PathBuf> {
    ensure!(!path.as_os_str().is_empty(), "Choose a folder");
    // Reject parent traversal before any normalisation can erase it.
    ensure!(
        !path.components().any(|part| part == Component::ParentDir),
        "Parent directory components are unsupported"
    );
    let absolute = std::path::absolute(path)?;
    ensure!(absolute.is_absolute(), "Choose an absolute folder path");
    ensure!(
        absolute.parent().is_some(),
        "Choose a folder below the filesystem root"
    );
    Ok(absolute)
}

pub fn scan(folder: &Path, visit: impl FnMut(Demo) -> Result<()>) -> Result<()> {
    scan_internal(folder, None, |_| true, visit_only(visit), None)
}

/// Scan only the specific directory identified when a user granted access.
pub fn scan_granted(
    folder: &Path,
    expected: &[u8],
    visit: impl FnMut(Demo) -> Result<()>,
) -> Result<()> {
    scan_internal(folder, Some(expected), |_| true, visit_only(visit), None)
}

pub enum ScanEvent {
    CheckPermission,
    Demo(Demo),
}

/// Check permission before opening and during hashing of demo files.
pub fn scan_granted_cancellable(
    permission: &Permission,
    event: impl FnMut(ScanEvent) -> Result<()>,
) -> Result<()> {
    scan_granted_sizes(permission, |_| true, event)
}

pub(crate) fn scan_granted_sizes(
    permission: &Permission,
    accepts_size: impl Fn(u64) -> bool,
    event: impl FnMut(ScanEvent) -> Result<()>,
) -> Result<()> {
    scan_internal(
        &permission.folder,
        Some(&permission.folder_id),
        accepts_size,
        event,
        None,
    )
}

type FileStamp = (u64, SystemTime, platform::ChangeRecord);

#[derive(Default)]
pub(crate) struct DiscoveryCache(HashMap<OsString, (FileStamp, String)>);

pub(crate) fn scan_incremental(
    permission: &Permission,
    cache: &mut DiscoveryCache,
    event: impl FnMut(ScanEvent) -> Result<()>,
) -> Result<()> {
    scan_internal(
        &permission.folder,
        Some(&permission.folder_id),
        |_| true,
        event,
        Some(cache),
    )
}

fn visit_only(mut visit: impl FnMut(Demo) -> Result<()>) -> impl FnMut(ScanEvent) -> Result<()> {
    move |event| match event {
        ScanEvent::CheckPermission => Ok(()),
        ScanEvent::Demo(demo) => visit(demo),
    }
}

#[derive(Debug)]
struct ScanInterrupted;

impl std::fmt::Display for ScanInterrupted {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str("scan interrupted")
    }
}

fn scan_internal(
    folder: &Path,
    expected: Option<&[u8]>,
    accepts_size: impl Fn(u64) -> bool,
    mut event: impl FnMut(ScanEvent) -> Result<()>,
    cache: Option<&mut DiscoveryCache>,
) -> Result<()> {
    event(ScanEvent::CheckPermission)?;
    let path = absolute_folder_path(folder)?;
    let folder = platform::open_folder(&path).context("Open approved folder")?;
    if let Some(expected) = expected {
        ensure!(folder.id()? == expected, "Approved folder changed");
    }
    let mut buffer = vec![0; BUFFER_BYTES];
    // Use one timestamp per scan so eligibility is independent of enumeration order.
    let now = SystemTime::now();
    let mut observed = HashMap::new();
    folder.for_each_name(|name| {
        let file_path = path.join(name);
        if !is_demo(&file_path) {
            return Ok(());
        }

        event(ScanEvent::CheckPermission)?;
        let mut bytes_since_check = 0;
        let mut last_check = std::time::Instant::now();
        let mut stamp = None;
        let mut cached = None;
        let result = read_demo(
            &folder,
            name,
            now,
            &mut buffer,
            &accepts_size,
            |file, metadata| {
                if let Some(cache) = &cache {
                    stamp = platform::change_record(file, metadata)
                        .ok()
                        .and_then(|record| {
                            Some((metadata.len(), metadata.modified().ok()?, record))
                        });
                    if let Some((previous, digest)) = cache.0.get(name)
                        && stamp.as_ref() == Some(previous)
                    {
                        cached = Some((previous.0, digest.clone()));
                    }
                }
                cached.is_some()
            },
            |block| {
                bytes_since_check += block.len();
                if bytes_since_check >= 1024 * 1024
                    || last_check.elapsed() >= Duration::from_millis(50)
                {
                    event(ScanEvent::CheckPermission).context(ScanInterrupted)?;
                    bytes_since_check = 0;
                    last_check = std::time::Instant::now();
                }
                Ok(())
            },
        );
        let (size, sha256) = match (result, cached) {
            (Ok(Some(demo)), _) | (Ok(None), Some(demo)) => demo,
            (Err(error), _) if error.downcast_ref::<ScanInterrupted>().is_some() => {
                return Err(error);
            }
            // An individual file may disappear, be in use, or be inaccessible.
            _ => return Ok(()),
        };
        if let Some(stamp) = stamp {
            observed.insert(name.to_os_string(), (stamp, sha256.clone()));
        }
        event(ScanEvent::Demo(Demo {
            path: file_path,
            sha256,
            size,
        }))?;
        Ok(())
    })?;
    if let Some(cache) = cache {
        cache.0 = observed;
    }
    Ok(())
}
fn is_demo(path: &Path) -> bool {
    path.extension()
        .is_some_and(|ext| ext.eq_ignore_ascii_case("dem"))
}

/// Copy a leased demo into caller-owned private scratch.
/// The caller must discard the output if any check fails.
pub fn copy_verified(
    permission: &Permission,
    lease: &Lease,
    writer: &mut impl Write,
    mut check_cancel: impl FnMut() -> Result<()>,
) -> Result<()> {
    check_cancel()?;
    let name = lease.path.file_name().context("Missing demo file name")?;
    ensure!(
        lease.path.parent() == Some(permission.folder.as_path()) && is_demo(&lease.path),
        "Demo is outside the approved folder or has the wrong extension"
    );
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        ensure!(
            !name.encode_wide().any(|unit| unit == u16::from(b':')),
            "Alternate data streams are unsupported"
        );
    }
    let path = absolute_folder_path(&permission.folder)?;
    let folder = platform::open_folder(&path).context("Open approved folder")?;
    ensure!(
        folder.id()? == permission.folder_id,
        "Approved folder changed"
    );

    let mut buffer = vec![0; BUFFER_BYTES];
    let (_, sha256) = read_demo(
        &folder,
        name,
        SystemTime::now(),
        &mut buffer,
        |size| size == lease.size,
        |_, _| false,
        |block| {
            check_cancel()?;
            writer.write_all(block)?;
            Ok(())
        },
    )?
    .context("Demo changed or is incomplete")?;
    ensure!(sha256 == lease.sha256, "Demo digest changed");
    check_cancel()
}

fn read_demo(
    folder: &platform::Folder,
    name: &OsStr,
    now: SystemTime,
    buffer: &mut [u8],
    accepts_size: impl Fn(u64) -> bool,
    skip_file: impl FnOnce(&File, &Metadata) -> bool,
    mut consume: impl FnMut(&[u8]) -> Result<()>,
) -> Result<Option<(u64, String)>> {
    let mut file = folder.open_file(name)?;
    let before = file.metadata()?;
    let size = before.len();
    if !before.is_file()
        || !(MAGIC.len() as u64 + 1..=MAX_DEMO_BYTES).contains(&size)
        || !accepts_size(size)
        || now.duration_since(before.modified()?).unwrap_or_default() < MIN_DEMO_AGE
        || skip_file(&file, &before)
    {
        return Ok(None);
    }

    let mut header = [0; MAGIC.len()];
    file.read_exact(&mut header)?;
    if &header != MAGIC {
        return Ok(None);
    }
    consume(&header)?;

    let mut digest = Sha256::new();
    digest.update(header);
    let mut remaining = size - MAGIC.len() as u64;
    while remaining > 0 {
        let length = remaining.min(buffer.len() as u64) as usize;
        let block = &mut buffer[..length];
        file.read_exact(block)?;
        consume(block)?;
        digest.update(block);
        remaining -= length as u64;
    }

    if file.read(&mut header[..1])? != 0
        || !same_snapshot(&before, &file.metadata()?)?
        || !folder.still_names(name, &before)?
    {
        return Ok(None);
    }

    Ok(Some((size, hex::encode(digest.finalize()))))
}

fn same_snapshot(before: &Metadata, after: &Metadata) -> io::Result<bool> {
    Ok(after.is_file()
        && before.len() == after.len()
        && before.modified()? == after.modified()?
        && platform::same_change_record(before, after))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::queue::Queue;

    #[test]
    fn scan_checks_size_before_hashing_and_keeps_cancellation_checks() -> Result<()> {
        let root = tempfile::tempdir()?;
        let state = root.path().canonicalize()?.join("demos");
        std::fs::create_dir(&state)?;
        let folder = approved_folder(&state)?;
        let mut file = File::create(folder.join("match.dem"))?;
        file.write_all(MAGIC)?;
        let size = 3 * 1024 * 1024;
        file.set_len(size)?;
        file.set_modified(SystemTime::now() - Duration::from_secs(10))?;
        drop(file);

        let mut queue = Queue::open(&root.path().join("queue.sqlite3"))?;
        queue.allow(&folder)?;
        let permission = queue.permission()?;
        let mut checks = 0;
        scan_granted_sizes(
            &permission,
            |candidate| candidate == size - 1,
            |event| {
                match event {
                    ScanEvent::CheckPermission => checks += 1,
                    ScanEvent::Demo(_) => anyhow::bail!("unexpected demo with a different size"),
                }
                Ok(())
            },
        )?;
        assert_eq!(checks, 2, "check the grant before inspecting the file");

        let mut checks = 0;
        let result = scan_granted_sizes(
            &permission,
            |candidate| candidate == size,
            |event| {
                match event {
                    ScanEvent::CheckPermission => {
                        checks += 1;
                        ensure!(checks < 3, "grant changed during hashing");
                    }
                    ScanEvent::Demo(_) => panic!("cancelled candidate reached discovery"),
                }
                Ok(())
            },
        );
        assert!(result.is_err());
        assert_eq!(checks, 3);

        let mut cache = DiscoveryCache::default();
        let mut demos = 0;
        scan_incremental(&permission, &mut cache, |event| {
            demos += usize::from(matches!(event, ScanEvent::Demo(_)));
            Ok(())
        })?;
        assert_eq!(demos, 1);
        // Filesystems without a usable identity safely fall back to hashing.
        if cache.0.len() == 1 {
            let mut checks = 0;
            scan_incremental(&permission, &mut cache, |event| {
                checks += usize::from(matches!(event, ScanEvent::CheckPermission));
                Ok(())
            })?;
            assert_eq!(checks, 2, "an unchanged demo requires no hashing");
        }
        Ok(())
    }
}

#[cfg(unix)]
mod platform {
    use super::*;
    use std::ffi::{CStr, CString};
    use std::os::fd::{AsRawFd, FromRawFd, IntoRawFd};
    use std::os::unix::ffi::OsStrExt;
    use std::os::unix::fs::{MetadataExt, OpenOptionsExt};

    pub struct Folder {
        path: PathBuf,
        directory: File,
    }

    const DIRECTORY_FLAGS: libc::c_int = libc::O_NOFOLLOW | libc::O_DIRECTORY | libc::O_CLOEXEC;
    const FILE_FLAGS: libc::c_int = libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC;

    fn open_at(parent: &File, name: &OsStr, flags: libc::c_int) -> io::Result<File> {
        let name = CString::new(name.as_bytes())?;
        // The live parent descriptor anchors this lookup at one directory component.
        let fd = unsafe { libc::openat(parent.as_raw_fd(), name.as_ptr(), libc::O_RDONLY | flags) };
        if fd < 0 {
            return Err(io::Error::last_os_error());
        }
        // openat returned a new owned descriptor.
        Ok(unsafe { File::from_raw_fd(fd) })
    }

    pub fn open_folder(path: &Path) -> io::Result<Folder> {
        let mut directory = File::options()
            .read(true)
            .custom_flags(DIRECTORY_FLAGS)
            .open("/")?;
        for component in path.components() {
            if let Component::Normal(name) = component {
                directory = open_at(&directory, name, DIRECTORY_FLAGS)?;
            }
        }
        Ok(Folder {
            path: path.to_path_buf(),
            directory,
        })
    }

    struct DirectoryStream(*mut libc::DIR);

    impl Drop for DirectoryStream {
        fn drop(&mut self) {
            // fdopendir assigned ownership of the descriptor to this stream.
            unsafe { libc::closedir(self.0) };
        }
    }

    // These targets use thread-local errno. Reset before readdir to distinguish
    // an exhausted stream from an I/O error.
    #[cfg(target_os = "linux")]
    use libc::__errno_location as errno;
    #[cfg(target_os = "macos")]
    use libc::__error as errno;

    impl Folder {
        pub fn id(&self) -> io::Result<Vec<u8>> {
            let info = self.directory.metadata()?;
            let mut id = Vec::with_capacity(28);
            id.extend(info.dev().to_le_bytes());
            id.extend(info.ino().to_le_bytes());
            // A creation time also distinguishes reused inode numbers on filesystems
            // that expose one. It stays constant when demos are added or removed.
            if let Some(created) = info
                .created()
                .ok()
                .and_then(|time| time.duration_since(SystemTime::UNIX_EPOCH).ok())
            {
                id.extend(created.as_secs().to_le_bytes());
                id.extend(created.subsec_nanos().to_le_bytes());
            }
            Ok(id)
        }

        pub fn for_each_name(&self, mut visit: impl FnMut(&OsStr) -> Result<()>) -> Result<()> {
            let duplicate = self.directory.try_clone()?;
            // fdopendir takes ownership on success only.
            let ptr = unsafe { libc::fdopendir(duplicate.as_raw_fd()) };
            if ptr.is_null() {
                return Err(io::Error::last_os_error().into());
            }
            let _ = duplicate.into_raw_fd();
            let stream = DirectoryStream(ptr);
            loop {
                let entry = unsafe {
                    *errno() = 0;
                    libc::readdir(stream.0)
                };
                if entry.is_null() {
                    let result = io::Error::last_os_error();
                    return if result.raw_os_error() == Some(0) {
                        Ok(())
                    } else {
                        Err(result.into())
                    };
                }
                // readdir supplies a terminated name valid until the next call.
                let name = unsafe { CStr::from_ptr((*entry).d_name.as_ptr()) };
                visit(OsStr::from_bytes(name.to_bytes()))?;
            }
        }

        pub fn open_file(&self, name: &OsStr) -> io::Result<File> {
            open_at(&self.directory, name, FILE_FLAGS)
        }

        pub fn still_names(&self, name: &OsStr, before: &Metadata) -> io::Result<bool> {
            // Reopen the approved path without following links in case a directory
            // was renamed during the scan.
            let current_folder = open_folder(&self.path)?;
            let before_folder = self.directory.metadata()?;
            let after_folder = current_folder.directory.metadata()?;
            if (before_folder.dev(), before_folder.ino())
                != (after_folder.dev(), after_folder.ino())
            {
                return Ok(false);
            }
            // Check the directory entry without following a link or reopening the file.
            let name = CString::new(name.as_bytes())?;
            let mut record = std::mem::MaybeUninit::<libc::stat>::uninit();
            let result = unsafe {
                libc::fstatat(
                    self.directory.as_raw_fd(),
                    name.as_ptr(),
                    record.as_mut_ptr(),
                    libc::AT_SYMLINK_NOFOLLOW,
                )
            };
            if result != 0 {
                return Err(io::Error::last_os_error());
            }
            let record = unsafe { record.assume_init() };
            Ok(record.st_dev == before.dev() as libc::dev_t && record.st_ino == before.ino())
        }
    }

    pub type ChangeRecord = (u64, u64, i64, i64);

    pub fn change_record(_: &File, metadata: &Metadata) -> io::Result<ChangeRecord> {
        Ok((
            metadata.dev(),
            metadata.ino(),
            metadata.ctime(),
            metadata.ctime_nsec(),
        ))
    }

    pub fn same_change_record(before: &Metadata, after: &Metadata) -> bool {
        before.ctime() == after.ctime() && before.ctime_nsec() == after.ctime_nsec()
    }
}

#[cfg(windows)]
mod platform {
    use super::*;
    use std::ffi::c_void;
    use std::io::ErrorKind;
    use std::os::windows::fs::{MetadataExt, OpenOptionsExt};
    use std::os::windows::io::AsRawHandle;
    use std::path::Prefix;

    const FILE_FLAG_OPEN_REPARSE_POINT: u32 = 0x0020_0000;
    const FILE_FLAG_BACKUP_SEMANTICS: u32 = 0x0200_0000;
    const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
    const FILE_READ_ATTRIBUTES: u32 = 0x80;
    const FILE_SHARE_READ: u32 = 1;
    const FILE_ID_INFO_CLASS: i32 = 18;

    #[repr(C)]
    struct FileIdInfo {
        volume_serial_number: u64,
        file_id: [u8; 16],
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetFileInformationByHandleEx(
            file: *mut c_void,
            info_class: i32,
            output: *mut c_void,
            output_size: u32,
        ) -> i32;
    }

    pub struct Folder {
        path: PathBuf,
        handles: Vec<File>,
    }

    pub fn open_folder(path: &Path) -> io::Result<Folder> {
        let mut prefix = PathBuf::new();
        let mut handles = Vec::new();
        for component in path.components() {
            prefix.push(component);
            match component {
                Component::Prefix(part)
                    if matches!(part.kind(), Prefix::Disk(_) | Prefix::VerbatimDisk(_)) =>
                {
                    continue;
                }
                Component::RootDir | Component::Normal(_) => {}
                _ => return Err(ErrorKind::InvalidInput.into()),
            }
            // An open handle prevents this component from being replaced while the
            // child path is opened. Deny writes to block reparse changes.
            let folder = File::options()
                .access_mode(FILE_READ_ATTRIBUTES)
                .share_mode(FILE_SHARE_READ)
                .custom_flags(FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT)
                .open(&prefix)?;
            let metadata = folder.metadata()?;
            if !metadata.is_dir() || is_reparse_point(&metadata) {
                return Err(ErrorKind::InvalidInput.into());
            }
            handles.push(folder);
        }
        Ok(Folder {
            path: path.to_path_buf(),
            handles,
        })
    }

    impl Folder {
        pub fn id(&self) -> io::Result<Vec<u8>> {
            let directory = self.handles.last().ok_or(ErrorKind::InvalidInput)?;
            // This Win32 class writes precisely a FILE_ID_INFO.
            let info: FileIdInfo = unsafe { file_info(directory, FILE_ID_INFO_CLASS)? };
            let mut id = Vec::with_capacity(24);
            id.extend(info.volume_serial_number.to_le_bytes());
            id.extend(info.file_id);
            Ok(id)
        }

        pub fn for_each_name(&self, mut visit: impl FnMut(&OsStr) -> Result<()>) -> Result<()> {
            for entry in std::fs::read_dir(&self.path)? {
                visit(&entry?.file_name())?;
            }
            Ok(())
        }

        pub fn open_file(&self, name: &OsStr) -> io::Result<File> {
            // Do not follow a reparse point. Exclude writers and replacement for
            // the lifetime of the read, allowing other readers.
            let file = File::options()
                .read(true)
                .share_mode(FILE_SHARE_READ)
                .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
                .open(self.path.join(name))?;
            if is_reparse_point(&file.metadata()?) {
                return Err(ErrorKind::InvalidInput.into());
            }
            Ok(file)
        }

        pub fn still_names(&self, _: &OsStr, _: &Metadata) -> io::Result<bool> {
            // The non-delete-sharing file and directory handles still anchor the name.
            Ok(true)
        }
    }

    fn is_reparse_point(metadata: &Metadata) -> bool {
        metadata.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
    }

    pub type ChangeRecord = (u64, [u8; 16], i64);

    #[repr(C)]
    struct FileBasicInfo {
        creation_time: i64,
        last_access_time: i64,
        last_write_time: i64,
        change_time: i64,
        file_attributes: u32,
    }

    // Safety: the caller must pair T with the fixed-layout Win32 type for info_class.
    unsafe fn file_info<T>(file: &File, info_class: i32) -> io::Result<T> {
        let mut info = std::mem::MaybeUninit::<T>::uninit();
        // Only called with the matching fixed-layout Win32 type for each class.
        if unsafe {
            GetFileInformationByHandleEx(
                file.as_raw_handle(),
                info_class,
                info.as_mut_ptr().cast(),
                std::mem::size_of::<T>() as u32,
            )
        } == 0
        {
            return Err(io::Error::last_os_error());
        }
        Ok(unsafe { info.assume_init() })
    }

    pub fn change_record(file: &File, _: &Metadata) -> io::Result<ChangeRecord> {
        // These Win32 classes write FILE_ID_INFO and FILE_BASIC_INFO respectively.
        let id: FileIdInfo = unsafe { file_info(file, FILE_ID_INFO_CLASS)? };
        let basic: FileBasicInfo = unsafe { file_info(file, 0)? };
        if basic.change_time <= 0 || id.file_id == [0; 16] {
            return Err(ErrorKind::Unsupported.into());
        }
        Ok((id.volume_serial_number, id.file_id, basic.change_time))
    }

    pub fn same_change_record(before: &Metadata, after: &Metadata) -> bool {
        before.last_write_time() == after.last_write_time()
    }
}
