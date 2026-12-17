//! Keep device credentials in the current user's OS credential store.
use std::fs::{self, File, Metadata, OpenOptions};
use std::io::{ErrorKind, Read, Write};
use std::path::Path;

use anyhow::{Result, anyhow, ensure};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

const SERVICE: &str = "DemoLens Local Device";
const LOCK_NAME: &str = "device-credentials.lock";
const INSTALLATION_NAME: &str = "device-installation";
const INSTALLATION_MAGIC: &[u8; 8] = b"DLENS001";
const INSTALLATION_LEN: usize = INSTALLATION_MAGIC.len() + 32;
// Keep the record within the Windows Credential Manager blob limit.
const RECORD_LIMIT: usize = 2048;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Record {
    pub origin: String,
    pub device_id: u64,
    pub account_id: u64,
    pub access: String,
    // A missing refresh token records that rotation may already have happened.
    pub refresh: Option<String>,
    pub expires_at: u64,
}

pub trait Vault {
    fn load(&self) -> Result<Option<Record>>;
    fn save(&self, record: &Record) -> Result<()>;
    fn clear(&self) -> Result<()>;
}

pub struct Store {
    entry: keyring::Entry,
    _lock: ProfileLock,
}

struct ProfileLock(File);

impl Drop for ProfileLock {
    fn drop(&mut self) {
        // On Unix a forked child can still hold the same open file description.
        // Unlock explicitly so it cannot delay the next credential command.
        let _ = self.0.unlock();
    }
}

impl Store {
    // The state path is created by the CLI in the current user's application data directory.
    // Scope the keyring entry and serialization lock to the same canonical directory.
    pub fn open(state: &Path) -> Result<Self> {
        let (lock, profile) = lock_profile(state)?;
        let entry = keyring::Entry::new(SERVICE, &profile).map_err(|_| unavailable())?;
        Ok(Self { entry, _lock: lock })
    }
}

impl Vault for Store {
    fn load(&self) -> Result<Option<Record>> {
        match self.entry.get_secret() {
            Ok(encoded) => decode(&encoded).map(Some),
            Err(keyring::Error::NoEntry) => Ok(None),
            Err(_) => Err(unavailable()),
        }
    }

    fn save(&self, record: &Record) -> Result<()> {
        self.entry
            .set_secret(&encode(record)?)
            .map_err(|_| unavailable())
    }

    fn clear(&self) -> Result<()> {
        match self.entry.delete_credential() {
            Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
            Err(_) => Err(unavailable()),
        }
    }
}

fn unavailable() -> anyhow::Error {
    anyhow!("OS credential store is unavailable")
}

fn invalid_record() -> anyhow::Error {
    anyhow!("invalid device credential record")
}

fn encode(record: &Record) -> Result<Vec<u8>> {
    let bytes = serde_json::to_vec(record).map_err(|_| invalid_record())?;
    ensure!(bytes.len() <= RECORD_LIMIT, invalid_record());
    Ok(bytes)
}

fn decode(bytes: &[u8]) -> Result<Record> {
    ensure!(bytes.len() <= RECORD_LIMIT, invalid_record());
    serde_json::from_slice(bytes).map_err(|_| invalid_record())
}

fn lock_profile(state: &Path) -> Result<(ProfileLock, String)> {
    let state_error = || anyhow!("invalid device credential state directory");
    let info = fs::symlink_metadata(state).map_err(|_| state_error())?;
    ensure!(info.is_dir() && !redirected(&info), state_error());
    #[cfg(unix)]
    ensure!(private(&info), state_error());

    let state = state.canonicalize().map_err(|_| state_error())?;
    let path = state.join(LOCK_NAME);
    let lock_error = || anyhow!("device credential lock is unavailable");
    let mut options = OpenOptions::new();
    options.read(true).write(true).create(true).truncate(false);
    no_follow(&mut options);
    let lock = options.open(path).map_err(|_| lock_error())?;
    ensure!(private_file(&lock), lock_error());
    match lock.try_lock() {
        Ok(()) => {}
        Err(fs::TryLockError::WouldBlock) => return Err(anyhow!("device credentials are in use")),
        Err(fs::TryLockError::Error(_)) => return Err(lock_error()),
    }
    // Keep the lock file so concurrent commands always synchronize on the same file.
    let lock = ProfileLock(lock);
    let mut profile = Sha256::new();
    profile.update(installation_identity(&state)?);
    profile.update(state.as_os_str().as_encoded_bytes());
    Ok((lock, hex::encode(profile.finalize())))
}

// Windows Credential Manager entries may roam with a domain profile. Local AppData
// holds this installation identifier so a different installation computes a different key.
fn installation_identity(state: &Path) -> Result<[u8; INSTALLATION_LEN]> {
    let path = state.join(INSTALLATION_NAME);
    let invalid = || anyhow!("device installation identity is unavailable or invalid");
    let mut options = OpenOptions::new();
    options.read(true);
    no_follow(&mut options);

    let mut bytes = [0; INSTALLATION_LEN];
    match options.open(&path) {
        Ok(mut file) => {
            ensure!(private_file(&file), invalid());
            file.read_exact(&mut bytes).map_err(|_| invalid())?;
            let mut excess = [0; 1];
            ensure!(
                file.read(&mut excess).map_err(|_| invalid())? == 0,
                invalid()
            );
            ensure!(bytes.starts_with(INSTALLATION_MAGIC), invalid());
        }
        Err(error) if error.kind() == ErrorKind::NotFound => {
            bytes[..INSTALLATION_MAGIC.len()].copy_from_slice(INSTALLATION_MAGIC);
            getrandom::fill(&mut bytes[INSTALLATION_MAGIC.len()..]).map_err(|_| invalid())?;
            let mut builder = tempfile::Builder::new();
            builder.prefix(".device-installation-");
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                builder.permissions(fs::Permissions::from_mode(0o600));
            }
            let mut pending = builder.tempfile_in(state).map_err(|_| invalid())?;
            pending.write_all(&bytes).map_err(|_| invalid())?;
            pending.as_file().sync_all().map_err(|_| invalid())?;
            pending.persist_noclobber(&path).map_err(|_| invalid())?;
            #[cfg(unix)]
            File::open(state)
                .and_then(|directory| directory.sync_all())
                .map_err(|_| invalid())?;
        }
        Err(_) => return Err(invalid()),
    }
    ensure!(
        bytes[INSTALLATION_MAGIC.len()..]
            .iter()
            .any(|&byte| byte != 0),
        invalid()
    );
    Ok(bytes)
}

fn no_follow(options: &mut OpenOptions) {
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options
            .mode(0o600)
            .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        const FILE_FLAG_OPEN_REPARSE_POINT: u32 = 0x0020_0000;
        options.custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    #[cfg(not(any(unix, windows)))]
    let _ = options;
}

fn private_file(file: &File) -> bool {
    let Ok(info) = file.metadata() else {
        return false;
    };
    let regular_file = info.is_file() && !redirected(&info);
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        regular_file && private(&info) && info.nlink() == 1
    }
    #[cfg(not(unix))]
    {
        regular_file
    }
}

#[cfg(unix)]
fn private(info: &Metadata) -> bool {
    use std::os::unix::fs::MetadataExt;
    info.mode() & 0o077 == 0 && info.uid() == unsafe { libc::geteuid() }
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
mod tests;
