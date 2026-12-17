use std::path::Path;

use anyhow::Result;
use demolens_core::discovery::Demo;
use demolens_core::queue::Queue;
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
