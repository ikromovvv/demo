use std::path::Path;

use anyhow::Result;
use demolens_core::discovery::Demo;
use demolens_core::queue::{Queue, Summary};
use tempfile::TempDir;

fn demo(folder: &Path, name: &str, sha: char) -> Demo {
    Demo {
        path: folder.join(name),
        sha256: sha.to_string().repeat(64),
        size: 10,
    }
}

#[test]
fn grants_persist_and_hashes_deduplicate_across_renames_and_restarts() -> Result<()> {
    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let folder = canonical.as_path();
    let path = folder.join("queue.sqlite3");
    let mut queue = Queue::open(&path)?;
    assert!(queue.permission().is_err());
    assert!(queue.claim(100)?.is_none());
    queue.allow(folder)?;
    let permission = queue.permission()?;
    assert!(queue.enqueue(&permission, &demo(folder, "match.dem", 'a'))?);
    assert!(!queue.enqueue(&permission, &demo(folder, "same.dem", 'A'))?);
    assert!(queue.enqueue(&permission, &demo(folder, "match.dem", 'b'))?);
    drop(queue);

    let mut queue = Queue::open(&path)?;
    assert_eq!(queue.status()?.folder.as_deref(), Some(folder));
    assert_eq!(queue.status()?.pending, 2);
    assert!(!queue.enqueue(&permission, &demo(folder, "same.dem", 'a'))?);
    let entry = queue.claim(100)?.expect("first discovery");
    assert_eq!(entry.path, folder.join("same.dem"));
    assert_eq!(entry.size, 10);
    assert!(queue.complete(&entry, 100)?);
    assert!(!queue.enqueue(&permission, &demo(folder, "same.dem", 'a'))?);
    assert_eq!(queue.status()?.pending, 1);
    Ok(())
}

#[test]
fn pause_and_revocation_invalidate_stale_scans_and_leases_across_connections() -> Result<()> {
    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let folder = canonical.as_path();
    let path = folder.join("queue.sqlite3");
    let mut controller = Queue::open(&path)?;
    let mut worker = Queue::open(&path)?;
    controller.allow(folder)?;
    let permission = worker.permission()?;
    assert!(worker.enqueue(&permission, &demo(folder, "match.dem", 'a'))?);
    assert!(
        worker
            .enqueue(&permission, &demo(&folder.join("nested"), "match.dem", 'b'))
            .is_err()
    );
    let first = worker.claim(100)?.expect("first lease");

    controller.pause()?;
    assert!(worker.status()?.paused);
    assert!(worker.permission().is_err());
    assert!(worker.claim(100)?.is_none());
    controller.resume()?;
    assert!(
        worker
            .enqueue(&permission, &demo(folder, "other.dem", 'b'))
            .is_err()
    );
    assert!(!worker.complete(&first, 100)?);
    let second = worker.claim(100)?.expect("restored lease");
    assert_eq!(second.attempt, 1);
    assert_eq!(second.id, first.id);
    let permission = worker.permission()?;
    controller.revoke()?;
    let status = worker.status()?;
    assert!(status.folder.is_none());
    assert_eq!(status.pending, 0);
    controller.allow(folder)?;
    assert!(
        worker
            .enqueue(&permission, &demo(folder, "other.dem", 'b'))
            .is_err()
    );
    assert!(!worker.retry(&second, 100)?);
    assert!(worker.enqueue(&worker.permission()?, &demo(folder, "other.dem", 'a'))?);
    Ok(())
}

#[test]
fn expired_leases_recover_without_duplicate_claims_and_retries_stop() -> Result<()> {
    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let folder = canonical.as_path();
    let path = folder.join("queue.sqlite3");
    let mut worker = Queue::open(&path)?;
    worker.allow(folder)?;
    worker.enqueue(&worker.permission()?, &demo(folder, "match.dem", 'a'))?;
    let first = worker.claim(100)?.expect("first lease");
    drop(worker);

    let mut second_worker = Queue::open(&path)?;
    assert!(second_worker.claim(219)?.is_none());
    assert!(!second_worker.complete(&first, 220)?);
    let second = second_worker.claim(220)?.expect("recovered lease");
    assert_eq!(second.attempt, 2);
    assert!(!second_worker.retry(&first, 222)?);
    assert!(second_worker.retry(&second, 223)?);
    assert!(!second_worker.enqueue(
        &second_worker.permission()?,
        &demo(folder, "renamed.dem", 'a')
    )?);
    assert!(second_worker.claim(252)?.is_none());
    let third = second_worker.claim(253)?.expect("retry after backoff");
    assert_eq!(third.attempt, 3);
    assert_eq!(third.path, folder.join("renamed.dem"));
    let fourth = second_worker.claim(373)?.expect("final recovery");
    assert_eq!(fourth.attempt, 4);
    assert!(second_worker.claim(493)?.is_none());
    let status = second_worker.status()?;
    assert_eq!((status.pending, status.failed), (0, 1));
    Ok(())
}

#[test]
fn switching_folders_requires_revoking_the_current_grant() -> Result<()> {
    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let old = canonical.join("before");
    let new = canonical.join("after");
    std::fs::create_dir(&old)?;
    std::fs::create_dir(&new)?;
    let path = directory.path().join("queue.sqlite3");
    let mut queue = Queue::open(&path)?;
    queue.allow(&old)?;
    let old_permission = queue.permission()?;
    assert!(queue.enqueue(&old_permission, &demo(&old, "previous.dem", 'a'))?);
    let entry = queue.claim(100)?.expect("existing lease");
    queue.allow(&old)?;
    assert!(queue.complete(&entry, 100)?);
    queue.pause()?;
    queue.allow(&old)?;
    assert!(queue.status()?.paused);
    assert!(queue.allow(&new).is_err());
    assert_eq!(queue.status()?.folder.as_deref(), Some(old.as_path()));
    queue.revoke()?;
    queue.allow(&new)?;
    assert_eq!(queue.status()?.pending, 0);
    assert_eq!(queue.status()?.folder.as_deref(), Some(new.as_path()));
    assert!(
        queue
            .enqueue(&old_permission, &demo(&old, "previous.dem", 'a'))
            .is_err()
    );
    assert!(queue.enqueue(&queue.permission()?, &demo(&new, "current.dem", 'a'))?);
    Ok(())
}

#[cfg(unix)]
#[test]
fn unix_queue_database_is_private() -> Result<()> {
    use std::os::unix::fs::PermissionsExt;

    let directory = TempDir::new()?;
    let database = directory.path().join("private.sqlite3");
    let folder = directory.path().canonicalize()?.join("papka-é");
    std::fs::create_dir(&folder)?;
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    assert_eq!(queue.permission()?.folder, folder);
    assert_eq!(
        std::fs::metadata(database)?.permissions().mode() & 0o777,
        0o600,
    );
    Ok(())
}

#[test]
fn concurrent_workers_lease_a_task_exactly_once() -> Result<()> {
    use std::sync::{Arc, Barrier};
    use std::thread;

    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let folder = canonical.as_path();
    let path = folder.join("queue.sqlite3");
    let mut controller = Queue::open(&path)?;
    controller.allow(folder)?;
    let permission = controller.permission()?;
    controller.enqueue(&permission, &demo(folder, "match.dem", 'a'))?;

    let start = Arc::new(Barrier::new(2));
    let workers: Vec<_> = [Queue::open(&path)?, Queue::open(&path)?]
        .into_iter()
        .map(|mut queue| {
            let start = Arc::clone(&start);
            thread::spawn(move || {
                start.wait();
                queue.claim(100).map(|lease| lease.is_some())
            })
        })
        .collect();
    let mut leased = 0;
    for worker in workers {
        leased += usize::from(worker.join().expect("queue worker did not panic")?);
    }
    assert_eq!(leased, 1);
    Ok(())
}

#[test]
fn a_replacement_directory_at_the_same_path_requires_a_fresh_grant() -> Result<()> {
    let directory = TempDir::new()?;
    let canonical = directory.path().canonicalize()?;
    let folder = canonical.join("approved");
    let parked = canonical.join("parked");
    std::fs::create_dir(&folder)?;
    let database = canonical.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    let original = queue.permission()?;
    assert!(queue.enqueue(&original, &demo(&folder, "original.dem", 'a'))?);
    std::fs::rename(&folder, &parked)?;
    std::fs::create_dir(&folder)?;
    assert!(queue.allow(&folder).is_err());
    drop(queue);

    let mut queue = Queue::open(&database)?;
    assert_eq!(queue.permission()?.folder_id, original.folder_id);
    assert_eq!(queue.status()?.pending, 1);
    queue.revoke()?;
    queue.allow(&folder)?;
    assert_ne!(queue.permission()?.folder_id, original.folder_id);
    assert_eq!(queue.status()?.pending, 0);
    assert!(
        queue
            .enqueue(&original, &demo(&folder, "new.dem", 'b'))
            .is_err()
    );
    Ok(())
}

#[cfg(windows)]
#[test]
fn windows_queue_round_trips_unicode_folder_and_demo_paths() -> Result<()> {
    let directory = TempDir::new()?;
    let root = directory.path().canonicalize()?;
    let folder = root.join("Видеозаписи-é");
    std::fs::create_dir(&folder)?;
    let database = root.join("queue.sqlite3");
    let entry = demo(&folder, "Матч-🎮.dem", 'a');
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    assert!(queue.enqueue(&queue.permission()?, &entry)?);
    drop(queue);

    let mut queue = Queue::open(&database)?;
    assert_eq!(queue.permission()?.folder, folder);
    assert_eq!(queue.claim(100)?.expect("stored demo").path, entry.path);
    Ok(())
}

fn sample_summary(hash: char, highlights: u64) -> Summary {
    Summary {
        schema_version: "1".to_owned(),
        sha256: hash.to_string().repeat(64),
        file_size: 10,
        parser_version: "0.1.1".to_owned(),
        rounds: 12,
        highlights,
    }
}

#[test]
fn renewal_extends_only_a_live_lease_and_pause_invalidates_it() -> Result<()> {
    let directory = TempDir::new()?;
    let folder = directory.path().canonicalize()?;
    let database = folder.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    let permission = queue.permission()?;
    queue.enqueue(&permission, &demo(&folder, "match.dem", 'a'))?;
    let first = queue.claim(100)?.expect("queued task");
    assert!(queue.is_current(&permission, &first, 219)?);
    assert!(queue.renew(&first, 219)?);
    assert!(queue.is_current(&permission, &first, 338)?);
    assert!(!queue.renew(&first, 339)?);
    assert!(!queue.complete_with_summary(&first, 339, &sample_summary('a', 0))?);

    let second = queue.claim(339)?.expect("expired lease is recoverable");
    let mut controller = Queue::open(&database)?;
    controller.pause()?;
    controller.resume()?;
    assert!(!queue.is_current(&permission, &second, 340)?);
    assert!(!queue.renew(&second, 340)?);
    assert!(!queue.complete_with_summary(&second, 340, &sample_summary('a', 0))?);

    let third = queue.claim(340)?.expect("resumed task");
    assert!(!queue.is_current(&permission, &third, 340)?);
    assert!(queue.is_current(&queue.permission()?, &third, 340)?);
    assert!(queue.complete_with_summary(&third, 340, &sample_summary('a', 0))?);
    Ok(())
}

#[test]
fn summary_completion_rolls_back_on_failed_write_and_persists_only_valid_data() -> Result<()> {
    let directory = TempDir::new()?;
    let folder = directory.path().canonicalize()?;
    let database = folder.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    let permission = queue.permission()?;
    queue.enqueue(&permission, &demo(&folder, "first.dem", 'a'))?;
    queue.enqueue(&permission, &demo(&folder, "second.dem", 'b'))?;
    let first = queue.claim(100)?.expect("first queued task");
    assert!(
        queue
            .complete_with_summary(&first, 100, &sample_summary('b', 0))
            .is_err()
    );
    let mut invalid = sample_summary('a', 0);
    invalid.parser_version = "/private/parser".to_owned();
    assert!(queue.complete_with_summary(&first, 100, &invalid).is_err());
    assert!(queue.latest_summary()?.is_none());

    let raw = rusqlite::Connection::open(&database)?;
    raw.execute_batch(
        "CREATE TRIGGER deny_summary BEFORE INSERT ON summaries
         BEGIN SELECT RAISE(ABORT, 'test failure'); END;",
    )?;
    let summary = sample_summary('a', 2);
    assert!(queue.complete_with_summary(&first, 101, &summary).is_err());
    assert!(queue.is_current(&permission, &first, 101)?);
    assert!(queue.latest_summary()?.is_none());
    raw.execute_batch("DROP TRIGGER deny_summary")?;
    assert!(queue.complete_with_summary(&first, 101, &summary)?);
    assert!(!queue.complete_with_summary(&first, 101, &summary)?);
    assert_eq!(queue.latest_summary()?, Some(summary));

    let second = queue.claim(102)?.expect("second queued task");
    let latest = sample_summary('b', 4);
    assert!(queue.complete_with_summary(&second, 102, &latest)?);
    drop(queue);
    let mut queue = Queue::open(&database)?;
    assert_eq!(queue.latest_summary()?, Some(latest));
    queue.revoke()?;
    assert!(queue.latest_summary()?.is_none());
    let records: u64 = raw.query_row("SELECT count(*) FROM summaries", [], |row| row.get(0))?;
    assert_eq!(records, 0);
    Ok(())
}

#[test]
fn summary_json_rejects_extra_fields_and_validates_values() {
    let mut data = serde_json::json!({
        "schema_version": "1",
        "sha256": "a".repeat(64),
        "file_size": 10,
        "parser_version": "0.1.1",
        "rounds": 12,
        "highlights": 3
    });
    assert!(
        serde_json::from_value::<Summary>(data.clone())
            .unwrap()
            .validate()
            .is_ok()
    );
    for version in ["wrong", "0..1", "1.0.0<script>", "１.０.０"] {
        data["parser_version"] = version.into();
        assert!(
            serde_json::from_value::<Summary>(data.clone())
                .unwrap()
                .validate()
                .is_err()
        );
    }
    data["parser_version"] = "0.1.1".into();
    data["file_name"] = "private.dem".into();
    assert!(serde_json::from_value::<Summary>(data).is_err());
}

#[test]
fn adding_summaries_keeps_the_previous_queue_and_legacy_revoke_cleans_results() -> Result<()> {
    let directory = TempDir::new()?;
    let folder = directory.path().canonicalize()?;
    let database = folder.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    queue.allow(&folder)?;
    queue.enqueue(&queue.permission()?, &demo(&folder, "match.dem", 'a'))?;
    drop(queue);

    // Reproduce the previous on-disk schema while retaining its existing queue data.
    let legacy = rusqlite::Connection::open(&database)?;
    legacy.execute_batch(
        "DROP TRIGGER tasks_delete_summary; DROP TABLE summaries; PRAGMA user_version = 0;",
    )?;
    let mut queue = Queue::open(&database)?;
    assert_eq!(queue.status()?.pending, 1);
    let lease = queue.claim(100)?.expect("pre-upgrade queued task");
    assert!(queue.complete_with_summary(&lease, 101, &sample_summary('a', 0))?);

    // The previous binary revokes by deleting tasks and consent.
    legacy.execute_batch("BEGIN IMMEDIATE; DELETE FROM tasks; DELETE FROM consent; COMMIT;")?;
    let records: u64 = legacy.query_row("SELECT count(*) FROM summaries", [], |row| row.get(0))?;
    assert_eq!(records, 0);
    assert!(queue.status()?.folder.is_none());
    assert!(queue.latest_summary()?.is_none());
    Ok(())
}

#[test]
fn stale_grants_do_not_claim_or_recover_work_after_a_grant_change() -> Result<()> {
    let directory = TempDir::new()?;
    let folder = directory.path().canonicalize()?;
    let database = folder.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    let mut controller = Queue::open(&database)?;
    controller.allow(&folder)?;
    let first_grant = queue.permission()?;
    queue.enqueue(&first_grant, &demo(&folder, "match.dem", 'a'))?;
    let first = queue.claim_for(&first_grant, 100)?.expect("first claim");
    assert_eq!(first.attempt, 1);

    controller.pause()?;
    assert!(!queue.permission_current(&first_grant)?);
    assert!(queue.claim_for(&first_grant, 110)?.is_none());
    controller.resume()?;
    assert!(queue.claim_for(&first_grant, 110)?.is_none());
    let resumed = queue.permission()?;
    let lease = queue.claim_for(&resumed, 110)?.expect("resumed claim");
    assert_eq!(lease.attempt, 1);

    // A stale caller cannot recover or reclaim the current grant's expired lease.
    assert!(queue.claim_for(&first_grant, 230)?.is_none());
    let stored: (String, u32) = rusqlite::Connection::open(&database)?.query_row(
        "SELECT state, attempt FROM tasks WHERE id = ?1",
        [lease.id],
        |row| Ok((row.get(0)?, row.get(1)?)),
    )?;
    assert_eq!(stored, ("leased".to_owned(), 1));

    controller.revoke()?;
    controller.allow(&folder)?;
    let current = queue.permission()?;
    queue.enqueue(&current, &demo(&folder, "match.dem", 'a'))?;
    assert!(!queue.permission_current(&resumed)?);
    assert!(queue.claim_for(&resumed, 240)?.is_none());
    assert!(queue.permission_current(&current)?);
    let latest = queue.claim_for(&current, 240)?.expect("new grant claim");
    assert_eq!(latest.attempt, 1);
    Ok(())
}

#[test]
fn sync_candidate_requires_live_consent_and_compares_the_latest_summary() -> Result<()> {
    let directory = TempDir::new()?;
    let root = directory.path().canonicalize()?;
    let folder = root.join("demos");
    std::fs::create_dir(&folder)?;
    let database = root.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    let mut controller = Queue::open(&database)?;
    assert!(queue.sync_candidate().is_err());

    controller.allow(&folder)?;
    assert!(queue.sync_candidate().is_err());
    let grant = queue.permission()?;
    for (hash, name) in [('a', "first.dem"), ('b', "second.dem")] {
        assert!(queue.enqueue(&grant, &demo(&folder, name, hash))?);
    }
    let first = queue.claim(100)?.expect("first queued task");
    let first_summary = sample_summary('a', 1);
    assert!(queue.complete_with_summary(&first, 100, &first_summary)?);
    let confirmed = queue.sync_candidate()?;
    assert_eq!(confirmed.1, first_summary);

    let second = queue.claim(101)?.expect("second queued task");
    let second_summary = sample_summary('b', 2);
    assert!(queue.complete_with_summary(&second, 101, &second_summary)?);
    let latest = queue.sync_candidate()?;
    assert_eq!(confirmed.0, latest.0);
    assert_ne!(confirmed.1, latest.1);
    assert_eq!(latest.1, second_summary);

    controller.pause()?;
    assert!(queue.sync_candidate().is_err());
    controller.resume()?;
    assert_ne!(latest.0, queue.sync_candidate()?.0);

    controller.revoke()?;
    assert!(queue.sync_candidate().is_err());
    controller.allow(&folder)?;
    let replacement_grant = queue.permission()?;
    assert_ne!(latest.0, replacement_grant);
    assert!(queue.sync_candidate().is_err());
    assert!(queue.enqueue(&replacement_grant, &demo(&folder, "second.dem", 'b'))?);
    let replacement = queue.claim(102)?.expect("task under the new grant");
    assert!(queue.complete_with_summary(&replacement, 102, &second_summary)?);
    let under_new_grant = queue.sync_candidate()?;
    assert_eq!(latest.1, under_new_grant.1);
    assert_ne!(latest, under_new_grant);

    std::fs::rename(&folder, root.join("previous-demos"))?;
    std::fs::create_dir(&folder)?;
    assert!(queue.sync_candidate().is_err());
    Ok(())
}
