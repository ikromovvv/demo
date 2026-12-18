//! Local demo discovery consent and a durable SQLite task queue.

use std::collections::HashSet;
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use anyhow::{Result, ensure};
use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use serde::{Deserialize, Serialize};

use crate::discovery::{Demo, folder_id};

const SCHEMA_VERSION: i32 = 1;
const MAX_ATTEMPTS: u32 = 4;
const LEASE_SECONDS: i64 = 120;
const RETRY_SECONDS: i64 = 15;

pub struct Queue {
    connection: Connection,
}

#[derive(Debug)]
pub struct Status {
    pub folder: Option<PathBuf>,
    pub paused: bool,
    pub pending: u64,
    pub failed: u64,
    pub progress: TaskProgress,
}

#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct TaskProgress {
    pub ready: u64,
    pub delayed: u64,
    pub active: u64,
    pub expired: u64,
    pub done: u64,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Permission {
    pub folder: PathBuf,
    pub folder_id: Vec<u8>,
    generation: Vec<u8>,
}

#[derive(Debug)]
pub struct Lease {
    pub id: i64,
    pub path: PathBuf,
    pub sha256: String,
    pub size: u64,
    pub attempt: u32,
    token: Vec<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Summary {
    pub schema_version: String,
    pub sha256: String,
    pub file_size: u64,
    pub parser_version: String,
    pub rounds: u64,
    pub highlights: u64,
}

impl Summary {
    pub fn validate(&self) -> Result<()> {
        ensure!(self.schema_version == "1", "unsupported summary schema");
        ensure!(
            self.sha256.len() == 64
                && self
                    .sha256
                    .bytes()
                    .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)),
            "invalid summary digest"
        );
        ensure!(
            self.parser_version.len() <= 32
                && self.parser_version.contains('.')
                && self.parser_version.split('.').all(|part| {
                    !part.is_empty() && part.bytes().all(|byte| byte.is_ascii_digit())
                }),
            "invalid parser version"
        );
        i64::try_from(self.file_size)?;
        i64::try_from(self.rounds)?;
        i64::try_from(self.highlights)?;
        Ok(())
    }
}

fn schema_version(connection: &Connection) -> Result<i32> {
    let version = connection.pragma_query_value(None, "user_version", |row| row.get(0))?;
    ensure!(
        (0..=SCHEMA_VERSION).contains(&version),
        "unsupported queue schema version {version}"
    );
    Ok(version)
}

fn initialize_schema(connection: &mut Connection) -> Result<()> {
    if schema_version(connection)? == SCHEMA_VERSION {
        return Ok(());
    }

    // Another process can upgrade between the read and acquiring the write lock.
    let transaction = connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
    if schema_version(&transaction)? == 0 {
        // Both historical layouts were unversioned. Add missing objects in place.
        transaction.execute_batch(
            "CREATE TABLE IF NOT EXISTS consent (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                folder BLOB NOT NULL,
                folder_id BLOB NOT NULL,
                generation BLOB NOT NULL,
                paused INTEGER NOT NULL CHECK (paused IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY,
                path BLOB NOT NULL,
                sha256 TEXT NOT NULL UNIQUE,
                size INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'pending'
                    CHECK (state IN ('pending','leased','done','failed')),
                attempt INTEGER NOT NULL DEFAULT 0,
                ready_at INTEGER NOT NULL DEFAULT 0,
                lease_until INTEGER,
                lease_token BLOB
            );
            CREATE INDEX IF NOT EXISTS tasks_ready ON tasks(state, ready_at, id);
            CREATE INDEX IF NOT EXISTS tasks_leased ON tasks(state, lease_until);
            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY,
                task_id INTEGER NOT NULL UNIQUE,
                schema_version TEXT NOT NULL,
                parser_version TEXT NOT NULL,
                rounds INTEGER NOT NULL,
                highlights INTEGER NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS tasks_delete_summary AFTER DELETE ON tasks
            BEGIN
                DELETE FROM summaries WHERE task_id = OLD.id;
            END;",
        )?;
        transaction.pragma_update(None, "user_version", SCHEMA_VERSION)?;
    }
    transaction.commit()?;
    Ok(())
}

impl Queue {
    pub fn open(path: &Path) -> Result<Self> {
        #[cfg(unix)]
        {
            use std::fs::OpenOptions;
            use std::os::unix::fs::OpenOptionsExt;

            match OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .open(path)
            {
                Ok(_) => {}
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => {}
                Err(error) => return Err(error.into()),
            }
        }

        let mut connection = Connection::open(path)?;
        connection.busy_timeout(Duration::from_secs(5))?;
        connection.pragma_update(None, "secure_delete", "ON")?;
        initialize_schema(&mut connection)?;
        Ok(Self { connection })
    }

    /// Grant a folder already validated by discovery. Revoke the current grant before changing folders.
    pub fn allow(&mut self, folder: &Path) -> Result<()> {
        ensure!(folder.is_absolute(), "the approved folder must be absolute");
        let identity = folder_id(folder)?;
        let folder = encode_path(folder);
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let previous = transaction
            .query_row(
                "SELECT folder, folder_id FROM consent WHERE id = 1",
                [],
                |row| Ok((row.get::<_, Vec<u8>>(0)?, row.get::<_, Vec<u8>>(1)?)),
            )
            .optional()?;
        if let Some((old_folder, old_identity)) = previous {
            ensure!(
                old_folder == folder && old_identity == identity,
                "revoke the current folder before approving another"
            );
        } else {
            transaction.execute(
                "INSERT INTO consent (id, folder, folder_id, generation, paused)
                 VALUES (1, ?1, ?2, randomblob(16), 0)",
                params![folder, identity],
            )?;
        }
        transaction.commit()?;
        Ok(())
    }

    pub fn pause(&mut self) -> Result<()> {
        self.set_paused(true, None)
    }

    pub(crate) fn pause_if(&mut self, generation: &str) -> Result<()> {
        self.set_paused(true, Some(decode_generation(generation)?))
    }

    pub fn resume(&mut self) -> Result<()> {
        self.set_paused(false, None)
    }

    pub(crate) fn resume_if(&mut self, generation: &str) -> Result<()> {
        self.set_paused(false, Some(decode_generation(generation)?))
    }

    fn set_paused(&mut self, paused: bool, expected: Option<[u8; 16]>) -> Result<()> {
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        require_generation(&transaction, expected)?;
        transaction.execute(
            "UPDATE consent SET paused = ?1, generation = randomblob(16) WHERE paused != ?1",
            [paused],
        )?;
        if paused {
            transaction.execute(RESET_LEASES, [])?;
        }
        transaction.commit()?;
        Ok(())
    }

    pub fn revoke(&mut self) -> Result<()> {
        self.revoke_at(None)
    }

    pub(crate) fn revoke_if(&mut self, generation: &str) -> Result<()> {
        self.revoke_at(Some(decode_generation(generation)?))
    }

    fn revoke_at(&mut self, expected: Option<[u8; 16]>) -> Result<()> {
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        require_generation(&transaction, expected)?;
        transaction.execute("DELETE FROM tasks", [])?;
        transaction.execute("DELETE FROM consent", [])?;
        transaction.commit()?;
        Ok(())
    }

    pub fn status(&self) -> Result<Status> {
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
        self.status_at(i64::try_from(now)?)
    }

    fn status_at(&self, now: i64) -> Result<Status> {
        let (folder, paused, pending, failed, progress) = self.connection.query_row(
            "SELECT
                (SELECT folder FROM consent WHERE id = 1),
                coalesce((SELECT paused FROM consent WHERE id = 1), 0),
                (SELECT count(*) FROM tasks WHERE state IN ('pending', 'leased')),
                (SELECT count(*) FROM tasks WHERE state = 'failed'),
                (SELECT count(*) FROM tasks WHERE state = 'pending' AND ready_at <= ?1),
                (SELECT count(*) FROM tasks WHERE state = 'pending' AND ready_at > ?1),
                (SELECT count(*) FROM tasks WHERE state = 'leased' AND lease_until > ?1),
                (SELECT count(*) FROM tasks WHERE state = 'leased' AND lease_until <= ?1),
                (SELECT count(*) FROM tasks WHERE state = 'done')",
            [now],
            |row| {
                Ok((
                    row.get::<_, Option<Vec<u8>>>(0)?,
                    row.get(1)?,
                    row.get(2)?,
                    row.get(3)?,
                    TaskProgress {
                        ready: row.get(4)?,
                        delayed: row.get(5)?,
                        active: row.get(6)?,
                        expired: row.get(7)?,
                        done: row.get(8)?,
                    },
                ))
            },
        )?;
        Ok(Status {
            folder: folder.map(decode_path).transpose()?,
            paused,
            pending,
            failed,
            progress,
        })
    }

    pub(crate) fn snapshot(
        &self,
        expected: Option<&Permission>,
    ) -> Result<(Status, Option<Summary>, Option<String>)> {
        // Read consent and summary from the same point in time even if
        // another process concurrently revokes the grant.
        let transaction = self.connection.unchecked_transaction()?;
        if let Some(permission) = expected {
            ensure!(
                self.permission_current(permission)?,
                "scan permission changed"
            );
        }
        let generation = transaction
            .query_row("SELECT generation FROM consent WHERE id = 1", [], |row| {
                row.get::<_, Vec<u8>>(0)
            })
            .optional()?
            .map(hex::encode);
        let status = self.status()?;
        let summary = self.latest_summary()?;
        transaction.commit()?;
        Ok((status, summary, generation))
    }

    pub fn permission(&self) -> Result<Permission> {
        let row = self
            .connection
            .query_row(
                "SELECT folder, folder_id, generation FROM consent WHERE id = 1 AND paused = 0",
                [],
                |row| Ok((row.get::<_, Vec<u8>>(0)?, row.get(1)?, row.get(2)?)),
            )
            .optional()?;
        let (folder, folder_id, generation) =
            row.ok_or_else(|| anyhow::anyhow!("demo discovery is disabled"))?;
        Ok(Permission {
            folder: decode_path(folder)?,
            folder_id,
            generation,
        })
    }

    pub(crate) fn permission_if(&self, expected: &str) -> Result<Permission> {
        let expected = decode_generation(expected)?;
        let permission = self.permission()?;
        // Compare the generation from the same row read as the folder and its identity.
        ensure!(permission.generation == expected, "folder grant changed");
        Ok(permission)
    }

    pub fn permission_current(&self, permission: &Permission) -> Result<bool> {
        permission_current(&self.connection, permission)
    }

    pub fn enqueue(&mut self, permission: &Permission, demo: &Demo) -> Result<bool> {
        validate_discovery(permission, demo)?;
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        ensure!(
            permission_current(&transaction, permission)?,
            "demo discovery permission changed"
        );
        let path = encode_path(&demo.path);
        let sha256 = demo.sha256.to_ascii_lowercase();
        let size = i64::try_from(demo.size)?;
        let inserted = transaction.execute(
            "INSERT INTO tasks (path, sha256, size) VALUES (?1, ?2, ?3)
             ON CONFLICT(sha256) DO NOTHING",
            params![path, sha256, size],
        )?;
        if inserted == 0 {
            // Keep queued work reachable after a rename. An active lease keeps its own path.
            transaction.execute(
                "UPDATE tasks SET path = ?1, size = ?3
                 WHERE sha256 = ?2 AND state = 'pending' AND (path != ?1 OR size != ?3)",
                params![path, sha256, size],
            )?;
        }
        transaction.commit()?;
        Ok(inserted != 0)
    }

    pub(crate) fn retain_discovered_path(
        &mut self,
        permission: &Permission,
        candidates: &[Demo],
    ) -> Result<bool> {
        let Some(first) = candidates.first() else {
            return Ok(false);
        };
        let existing = self
            .connection
            .query_row(
                "SELECT path, state FROM tasks WHERE sha256 = ?1",
                [&first.sha256],
                |row| Ok((row.get::<_, Vec<u8>>(0)?, row.get::<_, String>(1)?)),
            )
            .optional()?;
        if let Some((path, state)) = existing
            && (state != "pending"
                || candidates
                    .iter()
                    .any(|demo| encode_path(&demo.path) == path))
        {
            return Ok(false);
        }
        // A verified alternative repairs a pending path after a rename or removal.
        self.enqueue(permission, first)
    }

    pub(crate) fn failed_sizes(&self) -> Result<HashSet<u64>> {
        let mut query = self
            .connection
            .prepare("SELECT size FROM tasks WHERE state = 'failed'")?;
        Ok(query
            .query_map([], |row| row.get(0))?
            .collect::<rusqlite::Result<_>>()?)
    }

    pub(crate) fn retry_failed(&mut self, permission: &Permission, demo: &Demo) -> Result<bool> {
        validate_discovery(permission, demo)?;
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        ensure!(
            permission_current(&transaction, permission)?,
            "demo discovery permission changed"
        );
        let updated = transaction.execute(
            "UPDATE tasks SET path = ?1, size = ?2, state = 'pending', attempt = 0, ready_at = 0,
                 lease_until = NULL, lease_token = NULL
             WHERE sha256 = ?3 AND state = 'failed'",
            params![
                encode_path(&demo.path),
                i64::try_from(demo.size)?,
                demo.sha256.to_ascii_lowercase(),
            ],
        )?;
        transaction.commit()?;
        Ok(updated != 0)
    }

    /// Recover expired leases and check for work without spending an attempt.
    pub fn has_ready_task(&mut self, permission: &Permission, now: u64) -> Result<bool> {
        let now = i64::try_from(now)?;
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        ensure!(
            permission_current(&transaction, permission)?,
            "parser permission changed"
        );
        recover_expired_leases(&transaction, now)?;
        let ready = transaction.query_row(
            "SELECT EXISTS (SELECT 1 FROM tasks WHERE state = 'pending' AND ready_at <= ?1)",
            [now],
            |row| row.get(0),
        )?;
        transaction.commit()?;
        Ok(ready)
    }

    /// Claim one task. Times supplied to the queue are Unix seconds.
    pub fn claim(&mut self, now: u64) -> Result<Option<Lease>> {
        self.claim_inner(None, now)
    }

    /// Claim only under the active grant captured by the caller.
    pub fn claim_for(&mut self, permission: &Permission, now: u64) -> Result<Option<Lease>> {
        self.claim_inner(Some(permission), now)
    }

    fn claim_inner(&mut self, permission: Option<&Permission>, now: u64) -> Result<Option<Lease>> {
        let now = i64::try_from(now)?;
        let lease_until = now
            .checked_add(LEASE_SECONDS)
            .ok_or_else(|| anyhow::anyhow!("lease time overflow"))?;
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        if let Some(permission) = permission
            && !permission_current(&transaction, permission)?
        {
            return Ok(None);
        }
        recover_expired_leases(&transaction, now)?;
        let row = transaction
            .query_row(
                "UPDATE tasks SET state = 'leased', attempt = attempt + 1, lease_until = ?1,
                     lease_token = randomblob(16)
                 WHERE id = (SELECT id FROM tasks WHERE state = 'pending' AND ready_at <= ?2
                     ORDER BY ready_at, id LIMIT 1)
                 AND EXISTS (SELECT 1 FROM consent WHERE id = 1 AND paused = 0)
                 RETURNING id, path, sha256, size, attempt, lease_token",
                params![lease_until, now],
                |row| {
                    Ok((
                        row.get(0)?,
                        row.get::<_, Vec<u8>>(1)?,
                        row.get(2)?,
                        row.get(3)?,
                        row.get(4)?,
                        row.get(5)?,
                    ))
                },
            )
            .optional()?;
        let lease = row
            .map(|(id, path, sha256, size, attempt, token)| {
                Ok::<_, anyhow::Error>(Lease {
                    id,
                    path: decode_path(path)?,
                    sha256,
                    size,
                    attempt,
                    token,
                })
            })
            .transpose()?;
        transaction.commit()?;
        Ok(lease)
    }

    pub fn complete(&mut self, lease: &Lease, now: u64) -> Result<bool> {
        Ok(self.connection.execute(
            "UPDATE tasks SET state = 'done', lease_until = NULL, lease_token = NULL
             WHERE id = ?1 AND state = 'leased' AND lease_token = ?2 AND lease_until > ?3",
            params![lease.id, lease.token, i64::try_from(now)?],
        )? == 1)
    }

    pub fn is_current(&self, permission: &Permission, lease: &Lease, now: u64) -> Result<bool> {
        Ok(self.connection.query_row(
            "SELECT EXISTS (
                SELECT 1 FROM tasks CROSS JOIN consent
                WHERE tasks.id = ?1 AND tasks.state = 'leased'
                    AND tasks.lease_token = ?2 AND tasks.lease_until > ?3
                    AND consent.id = 1 AND consent.paused = 0 AND consent.folder = ?4
                    AND consent.folder_id = ?5 AND consent.generation = ?6
            )",
            params![
                lease.id,
                lease.token,
                i64::try_from(now)?,
                encode_path(&permission.folder),
                permission.folder_id,
                permission.generation
            ],
            |row| row.get(0),
        )?)
    }

    pub fn renew(&mut self, lease: &Lease, now: u64) -> Result<bool> {
        let now = i64::try_from(now)?;
        let until = now
            .checked_add(LEASE_SECONDS)
            .ok_or_else(|| anyhow::anyhow!("lease time overflow"))?;
        Ok(self.connection.execute(
            "UPDATE tasks SET lease_until = max(lease_until, ?1)
             WHERE id = ?2 AND state = 'leased' AND lease_token = ?3 AND lease_until > ?4
                 AND EXISTS (SELECT 1 FROM consent WHERE id = 1 AND paused = 0)",
            params![until, lease.id, lease.token, now],
        )? == 1)
    }

    pub fn complete_with_summary(
        &mut self,
        lease: &Lease,
        now: u64,
        summary: &Summary,
    ) -> Result<bool> {
        summary.validate()?;
        ensure!(
            summary.sha256 == lease.sha256 && summary.file_size == lease.size,
            "summary does not match the demo lease"
        );
        let transaction = self
            .connection
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let updated = transaction.execute(
            "UPDATE tasks SET state = 'done', lease_until = NULL, lease_token = NULL
             WHERE id = ?1 AND state = 'leased' AND lease_token = ?2 AND lease_until > ?3
                 AND sha256 = ?4 AND size = ?5
                 AND EXISTS (SELECT 1 FROM consent WHERE id = 1 AND paused = 0)",
            params![
                lease.id,
                lease.token,
                i64::try_from(now)?,
                summary.sha256,
                summary.file_size
            ],
        )?;
        if updated == 0 {
            return Ok(false);
        }
        transaction.execute(
            "INSERT INTO summaries (task_id, schema_version, parser_version, rounds, highlights)
             VALUES (?1, ?2, ?3, ?4, ?5)",
            params![
                lease.id,
                summary.schema_version,
                summary.parser_version,
                summary.rounds,
                summary.highlights
            ],
        )?;
        transaction.commit()?;
        Ok(true)
    }

    pub fn latest_summary(&self) -> Result<Option<Summary>> {
        Ok(self
            .connection
            .query_row(
                "SELECT s.schema_version, t.sha256, t.size, s.parser_version, s.rounds, s.highlights
                 FROM summaries s JOIN tasks t ON s.task_id = t.id
                 WHERE t.state = 'done' ORDER BY s.id DESC LIMIT 1",
                [],
                |row| {
                    Ok(Summary {
                        schema_version: row.get(0)?,
                        sha256: row.get(1)?,
                        file_size: row.get(2)?,
                        parser_version: row.get(3)?,
                        rounds: row.get(4)?,
                        highlights: row.get(5)?,
                    })
                },
            )
            .optional()?)
    }

    /// Read the exact input to a one-time summary confirmation.
    /// Read it again after confirmation and before starting the request.
    pub fn sync_candidate(&self) -> Result<(Permission, Summary)> {
        let permission = self.permission()?;
        let summary = self
            .latest_summary()?
            .ok_or_else(|| anyhow::anyhow!("no completed local summary"))?;
        summary.validate()?;
        ensure!(
            folder_id(&permission.folder)? == permission.folder_id
                && self.permission_current(&permission)?,
            "the approved folder changed"
        );
        Ok((permission, summary))
    }

    pub fn retry(&mut self, lease: &Lease, now: u64) -> Result<bool> {
        let now = i64::try_from(now)?;
        // attempt is informational on the public Lease. Apply the stored value for policy.
        Ok(self.connection.execute(
            "UPDATE tasks SET state = CASE WHEN attempt >= ?1 THEN 'failed' ELSE 'pending' END,
                 ready_at = ?2 + (?3 << (attempt - 1)), lease_until = NULL, lease_token = NULL
             WHERE id = ?4 AND state = 'leased' AND lease_token = ?5 AND lease_until > ?2",
            params![MAX_ATTEMPTS, now, RETRY_SECONDS, lease.id, lease.token],
        )? == 1)
    }
}

fn validate_discovery(permission: &Permission, demo: &Demo) -> Result<()> {
    ensure!(
        demo.path.parent() == Some(permission.folder.as_path()),
        "demo is outside the approved folder"
    );
    ensure!(
        demo.sha256.len() == 64 && demo.sha256.as_bytes().iter().all(u8::is_ascii_hexdigit),
        "invalid demo digest"
    );
    Ok(())
}

fn decode_generation(generation: &str) -> Result<[u8; 16]> {
    let mut decoded = [0; 16];
    hex::decode_to_slice(generation, &mut decoded)?;
    Ok(decoded)
}

fn require_generation(connection: &Connection, expected: Option<[u8; 16]>) -> Result<()> {
    if let Some(expected) = expected {
        let current: bool = connection.query_row(
            "SELECT EXISTS (SELECT 1 FROM consent WHERE id = 1 AND generation = ?1)",
            [expected.as_slice()],
            |row| row.get(0),
        )?;
        ensure!(current, "folder grant changed");
    }
    Ok(())
}

fn recover_expired_leases(connection: &Connection, now: i64) -> Result<()> {
    connection.execute(
        "UPDATE tasks SET state = CASE WHEN attempt >= ?1 THEN 'failed' ELSE 'pending' END,
             lease_until = NULL, lease_token = NULL
         WHERE state = 'leased' AND lease_until <= ?2",
        params![MAX_ATTEMPTS, now],
    )?;
    Ok(())
}

fn permission_current(connection: &Connection, permission: &Permission) -> Result<bool> {
    Ok(connection.query_row(
        "SELECT EXISTS (SELECT 1 FROM consent WHERE id = 1
            AND folder = ?1 AND folder_id = ?2 AND generation = ?3 AND paused = 0)",
        params![
            encode_path(&permission.folder),
            permission.folder_id,
            permission.generation
        ],
        |row| row.get(0),
    )?)
}

const RESET_LEASES: &str = "UPDATE tasks SET state = 'pending', attempt = attempt - 1,
    lease_until = NULL, lease_token = NULL WHERE state = 'leased'";

#[cfg(unix)]
fn encode_path(path: &Path) -> Vec<u8> {
    use std::os::unix::ffi::OsStrExt;
    path.as_os_str().as_bytes().to_vec()
}

#[cfg(unix)]
fn decode_path(bytes: Vec<u8>) -> Result<PathBuf> {
    use std::os::unix::ffi::OsStringExt;
    Ok(OsString::from_vec(bytes).into())
}

#[cfg(windows)]
fn encode_path(path: &Path) -> Vec<u8> {
    use std::os::windows::ffi::OsStrExt;
    path.as_os_str()
        .encode_wide()
        .flat_map(u16::to_le_bytes)
        .collect()
}

#[cfg(windows)]
fn decode_path(bytes: Vec<u8>) -> Result<PathBuf> {
    use std::os::windows::ffi::OsStringExt;
    let (words, remainder) = bytes.as_chunks::<2>();
    ensure!(remainder.is_empty(), "invalid UTF-16 path data");
    let wide: Vec<_> = words.iter().copied().map(u16::from_le_bytes).collect();
    Ok(OsString::from_wide(&wide).into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn progress_classifies_persisted_tasks_without_recovering_leases() -> Result<()> {
        let directory = tempfile::tempdir()?;
        let folder = directory.path().canonicalize()?;
        let path = folder.join("queue.sqlite3");
        let mut queue = Queue::open(&path)?;
        queue.allow(&folder)?;
        let grant = queue.permission()?;

        for key in ['a', 'b', 'c', 'd'] {
            assert!(queue.enqueue(
                &grant,
                &Demo {
                    path: folder.join(format!("{key}.dem")),
                    sha256: key.to_string().repeat(64),
                    size: 10,
                },
            )?);
        }

        let done = queue.claim(100)?.unwrap();
        assert!(queue.complete(&done, 100)?);
        queue.claim(100)?.unwrap();
        let delayed = queue.claim(205)?.unwrap();
        assert!(queue.retry(&delayed, 205)?);
        drop(queue);

        let mut queue = Queue::open(&path)?;
        let before = queue.status_at(219)?;
        assert_eq!(before.pending, 3);
        assert_eq!(before.failed, 0);
        assert_eq!(
            before.progress,
            TaskProgress {
                ready: 1,
                delayed: 1,
                active: 1,
                expired: 0,
                done: 1,
            }
        );

        // The retry and lease are due exactly at 220. Status only reads them.
        let due = queue.status_at(220)?;
        assert_eq!(due.pending, 3);
        assert_eq!(
            due.progress,
            TaskProgress {
                ready: 2,
                delayed: 0,
                active: 0,
                expired: 1,
                done: 1,
            }
        );
        assert_eq!(queue.status_at(220)?.progress, due.progress);

        queue.pause()?;
        let paused = queue.status_at(220)?;
        assert!(paused.paused);
        assert_eq!(paused.progress.ready, 3);
        assert_eq!(paused.progress.expired, 0);
        assert_eq!(paused.progress.done, 1);
        assert!(queue.claim(220)?.is_none());

        queue.revoke()?;
        let revoked = queue.status_at(220)?;
        assert!(revoked.folder.is_none());
        assert_eq!(revoked.pending, 0);
        assert_eq!(
            revoked.progress,
            TaskProgress {
                ready: 0,
                delayed: 0,
                active: 0,
                expired: 0,
                done: 0,
            }
        );
        Ok(())
    }
}
