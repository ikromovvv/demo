use std::fs::{self, File};
use std::path::Path;
use std::time::{Duration, SystemTime};

use anyhow::Result;
use demolens_core::local::{Action, private_subdirectory, run_in};
use demolens_core::queue::{Queue, Summary};

#[test]
fn local_snapshot_shares_the_cli_queue_and_exposes_only_counts() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("private-demos");
    fs::create_dir(&folder)?;
    let demo = folder.join("private-match.dem");
    fs::write(&demo, b"PBDEMS2\x00test demo")?;
    File::options()
        .write(true)
        .open(&demo)?
        .set_modified(SystemTime::now() - Duration::from_secs(10))?;

    let empty = run_in(Action::Status, &state)?;
    assert!(!empty.granted);
    assert!(run_in(Action::Scan, &state).is_err());
    assert!(run_in(Action::Allow(root.clone()), &state).is_err());
    assert!(run_in(Action::Allow(folder.clone()), &state)?.granted);
    assert_eq!(run_in(Action::Scan, &state)?.added, Some(1));
    assert_eq!(run_in(Action::Scan, &state)?.added, Some(0));

    // Open the same queue the CLI parser uses and record a completed analysis.
    let mut parser_queue = Queue::open(&state.join("queue.sqlite3"))?;
    let lease = parser_queue.claim(1)?.expect("demo ready to parse");
    let summary = Summary {
        schema_version: "1".into(),
        sha256: lease.sha256.clone(),
        file_size: lease.size,
        parser_version: "0.1.0".into(),
        rounds: 24,
        highlights: 4,
    };
    assert!(parser_queue.complete_with_summary(&lease, 1, &summary)?);
    let status = run_in(Action::Status, &state)?;
    let grant = status.grant.clone().expect("live grant generation");
    assert_eq!(grant.len(), 32);
    assert_eq!(
        serde_json::to_value(status)?,
        serde_json::json!({
            "granted": true, "grant": grant, "paused": false, "pending": 0, "failed": 0,
            "progress": {"ready": 0, "delayed": 0, "active": 0, "expired": 0, "done": 1},
            "latest": {"rounds": 24, "highlights": 4},
            "added": null, "cancelled": false,
        }),
    );

    assert!(run_in(Action::Pause, &state)?.paused);
    assert!(run_in(Action::Scan, &state).is_err());
    assert!(!run_in(Action::Resume, &state)?.paused);

    let other = root.join("other");
    fs::create_dir(&other)?;
    assert!(run_in(Action::Allow(other.clone()), &state).is_err());
    let revoked = run_in(Action::Revoke, &state)?;
    assert!(!revoked.granted);
    assert!(revoked.latest.is_none());
    assert!(demo.exists());
    assert!(run_in(Action::Allow(other), &state)?.granted);
    Ok(())
}

#[test]
fn stale_desktop_revocation_keeps_the_replacement_grant_and_summary() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let first = root.join("first");
    let second = root.join("second");
    fs::create_dir(&first)?;
    fs::create_dir(&second)?;
    let grant = run_in(Action::Allow(first), &state)?.grant.unwrap();

    let mut other_process = Queue::open(&state.join("queue.sqlite3"))?;
    other_process.revoke()?;
    other_process.allow(&second)?;
    let demo = demolens_core::discovery::Demo {
        path: second.join("match.dem"),
        sha256: "a".repeat(64),
        size: 128,
    };
    let permission = other_process.permission()?;
    assert!(other_process.enqueue(&permission, &demo)?);
    let lease = other_process.claim(1)?.expect("queued demo");
    let summary = Summary {
        schema_version: "1".into(),
        sha256: demo.sha256,
        parser_version: "0.1.0".into(),
        file_size: demo.size,
        rounds: 9,
        highlights: 2,
    };
    assert!(other_process.complete_with_summary(&lease, 1, &summary)?);
    other_process.pause()?;

    assert!(run_in(Action::RevokeIf(grant), &state).is_err());
    let current = run_in(Action::Status, &state)?;
    assert!(current.paused);
    assert_eq!(current.latest.unwrap().rounds, 9);
    assert!(other_process.latest_summary()?.is_some());

    let revoked = run_in(Action::RevokeIf(current.grant.unwrap()), &state)?;
    assert!(!revoked.granted);
    assert!(revoked.grant.is_none());
    assert!(other_process.latest_summary()?.is_none());
    Ok(())
}

#[test]
fn cancellable_scan_rechecks_permission_before_finishing_a_large_demo() -> Result<()> {
    use demolens_core::discovery::{ScanEvent, scan_granted_cancellable};
    use std::io::Write;

    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("demos");
    fs::create_dir(&folder)?;
    let mut file = File::create(folder.join("large.dem"))?;
    file.write_all(b"PBDEMS2\0")?;
    file.set_len(3 * 1024 * 1024)?;
    file.set_modified(SystemTime::now() - Duration::from_secs(10))?;
    drop(file);

    let mut queue = Queue::open(&state.join("queue.sqlite3"))?;
    queue.allow(&folder)?;
    let permission = queue.permission()?;
    let mut checks = 0;
    let mut controller = Queue::open(&state.join("queue.sqlite3"))?;
    let result = scan_granted_cancellable(&permission, |event| {
        match event {
            ScanEvent::CheckPermission => {
                checks += 1;
                if checks == 3 {
                    controller.pause()?;
                }
                anyhow::ensure!(queue.permission_current(&permission)?, "grant removed");
            }
            ScanEvent::Demo(_) => panic!("cancelled read must not report a demo"),
        }
        Ok(())
    });
    assert_eq!(checks, 3);
    assert!(
        result
            .unwrap_err()
            .chain()
            .any(|error| error.to_string() == "grant removed")
    );
    Ok(())
}

#[test]
fn stale_desktop_actions_cannot_use_or_change_a_replacement_folder() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let first = root.join("first");
    let second = root.join("second");
    fs::create_dir(&first)?;
    fs::create_dir(&second)?;
    let old_grant = run_in(Action::Allow(first), &state)?.grant.unwrap();
    let mut other_process = Queue::open(&state.join("queue.sqlite3"))?;
    other_process.revoke()?;
    other_process.allow(&second)?;

    let demo = second.join("new-match.dem");
    fs::write(&demo, b"PBDEMS2\0new demo")?;
    File::options()
        .write(true)
        .open(&demo)?
        .set_modified(SystemTime::now() - Duration::from_secs(10))?;
    assert!(run_in(Action::ScanIf(old_grant.clone()), &state).is_err());
    let current = run_in(Action::Status, &state)?;
    assert_eq!(current.pending, 0);
    let current_grant = current.grant.unwrap();

    assert_eq!(
        run_in(Action::ScanIf(current_grant.clone()), &state)?.added,
        Some(1)
    );
    let lease = other_process.claim(1)?.expect("demo is leased");
    assert!(run_in(Action::PauseIf(old_grant.clone()), &state).is_err());
    assert!(!other_process.status()?.paused);
    assert!(other_process.is_current(&other_process.permission()?, &lease, 1)?);

    let paused = run_in(Action::PauseIf(current_grant), &state)?;
    assert!(paused.paused);
    assert!(run_in(Action::ResumeIf(old_grant), &state).is_err());
    assert!(other_process.status()?.paused);
    let resumed = run_in(Action::ResumeIf(paused.grant.unwrap()), &state)?;
    assert!(!resumed.paused);
    assert_eq!(resumed.pending, 1);
    Ok(())
}

#[test]
fn pause_and_resume_invalidate_a_delayed_scan_for_the_same_folder() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("demos");
    fs::create_dir(&folder)?;
    let original = run_in(Action::Allow(folder), &state)?.grant.unwrap();
    let mut other_process = Queue::open(&state.join("queue.sqlite3"))?;
    other_process.pause()?;
    assert!(run_in(Action::ScanIf(original.clone()), &state).is_err());
    assert!(run_in(Action::RetryFailedIf(original.clone()), &state).is_err());
    assert!(run_in(Action::RetryFailed, &state).is_err());
    other_process.resume()?;

    assert!(run_in(Action::RetryFailedIf(original.clone()), &state).is_err());
    assert!(run_in(Action::ScanIf(original), &state).is_err());
    assert!(run_in(Action::ScanIf("00".into()), &state).is_err());
    let current = run_in(Action::Status, &state)?.grant.unwrap();
    assert_eq!(run_in(Action::ScanIf(current), &state)?.added, Some(0));
    Ok(())
}

fn write_demo(path: &Path, label: &[u8]) -> Result<()> {
    use std::io::Write;

    let mut file = File::create(path)?;
    file.write_all(b"PBDEMS2\0")?;
    file.write_all(label)?;
    file.set_modified(SystemTime::now() - Duration::from_secs(10))?;
    Ok(())
}

#[test]
fn manual_retry_recovers_only_rediscovered_failed_demos() -> Result<()> {
    use demolens_core::discovery::Demo;
    use sha2::{Digest, Sha256};

    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("demos");
    fs::create_dir(&folder)?;
    let grant = run_in(Action::Allow(folder.clone()), &state)?
        .grant
        .unwrap();
    let database = state.join("queue.sqlite3");
    let mut queue = Queue::open(&database)?;
    let permission = queue.permission()?;
    let enqueue = |queue: &mut Queue, name: &str, label: &[u8]| -> Result<()> {
        let path = folder.join(name);
        write_demo(&path, label)?;
        let bytes = fs::read(&path)?;
        assert!(queue.enqueue(
            &permission,
            &Demo {
                path,
                size: bytes.len() as u64,
                sha256: hex::encode(Sha256::digest(&bytes)),
            },
        )?);
        Ok(())
    };

    enqueue(&mut queue, "done.dem", b"done")?;
    let lease = queue.claim(1)?.unwrap();
    let summary = Summary {
        schema_version: "1".into(),
        sha256: lease.sha256.clone(),
        file_size: lease.size,
        parser_version: "0.1.0".into(),
        rounds: 24,
        highlights: 4,
    };
    assert!(queue.complete_with_summary(&lease, 1, &summary)?);

    for (name, label) in [
        ("failed.dem", b"original".as_slice()),
        ("changed.dem", b"changed!"),
        ("missing.dem", b"missing!"),
    ] {
        enqueue(&mut queue, name, label)?;
        for now in [10, 25, 55, 115] {
            let lease = queue.claim(now)?.unwrap();
            assert_eq!(lease.path, folder.join(name));
            assert!(queue.retry(&lease, now)?);
        }
    }
    let renamed = folder.join("renamed.dem");
    fs::rename(folder.join("failed.dem"), &renamed)?;
    write_demo(&folder.join("duplicate.dem"), b"original")?;
    write_demo(&folder.join("changed.dem"), b"new-data")?;
    fs::remove_file(folder.join("missing.dem"))?;
    write_demo(&folder.join("unrelated.dem"), b"other")?;

    enqueue(&mut queue, "pending.dem", b"pending")?;
    let pending = queue.claim(120)?.unwrap();
    assert!(queue.retry(&pending, 120)?);
    enqueue(&mut queue, "leased.dem", b"leased")?;
    let leased = queue.claim(120)?.unwrap();

    let snapshot = run_in(Action::RetryFailedIf(grant.clone()), &state)?;
    assert_eq!(
        (snapshot.pending, snapshot.failed, snapshot.added),
        (3, 2, Some(1))
    );
    assert_eq!(snapshot.latest.unwrap().rounds, 24);
    assert_eq!(run_in(Action::RetryFailed, &state)?.added, Some(0));
    drop(queue);

    let mut reopened = Queue::open(&database)?;
    assert_eq!(reopened.latest_summary()?, Some(summary));
    assert!(reopened.is_current(&permission, &leased, 121)?);
    let recovered = reopened.claim(121)?.unwrap();
    assert_eq!(recovered.attempt, 1);
    assert!(recovered.path == renamed || recovered.path == folder.join("duplicate.dem"));
    assert!(reopened.claim(134)?.is_none());
    let backed_off = reopened.claim(135)?.unwrap();
    assert_eq!(backed_off.attempt, 2);
    assert_eq!(backed_off.path, pending.path);

    run_in(Action::Revoke, &state)?;
    run_in(Action::Allow(folder), &state)?;
    assert!(run_in(Action::RetryFailedIf(grant), &state).is_err());
    assert_eq!(run_in(Action::RetryFailed, &state)?.added, Some(0));
    Ok(())
}

#[test]
fn folder_watch_tracks_replacements_and_rejects_stopped_or_changed_grants() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("approved");
    fs::create_dir(&folder)?;
    let original = folder.join("match.dem");
    let replacement = folder.join("replacement.wait");
    let old = SystemTime::now() - Duration::from_secs(10);
    let prepare = |path: &Path, data: &[u8]| -> Result<()> {
        fs::write(path, data)?;
        File::options().write(true).open(path)?.set_modified(old)?;
        Ok(())
    };
    prepare(&original, b"PBDEMS2\0a")?;
    let grant = run_in(Action::Allow(folder.clone()), &state)?
        .grant
        .unwrap();
    let mut watch = demolens_core::local::FolderWatch::default();
    assert!(watch.scan_in(&grant, &state, || false).is_err());
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(1));
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(0));

    prepare(&replacement, b"PBDEMS2\0b")?;
    fs::remove_file(&original)?;
    fs::rename(replacement, &original)?;
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(1));
    run_in(Action::Pause, &state)?;
    assert!(watch.scan_in(&grant, &state, || true).is_err());
    let resumed = run_in(Action::Resume, &state)?.grant.unwrap();
    assert!(watch.scan_in(&grant, &state, || true).is_err());
    assert_eq!(watch.scan_in(&resumed, &state, || true)?.added, Some(0));
    run_in(Action::Revoke, &state)?;
    assert!(watch.scan_in(&resumed, &state, || true).is_err());
    Ok(())
}

#[test]
fn folder_watch_repairs_a_pending_path_after_a_duplicate_disappears() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("approved");
    fs::create_dir(&folder)?;
    let a = folder.join("a.dem");
    let b = folder.join("b.dem");
    fs::write(&a, b"PBDEMS2\0demo")?;
    File::options()
        .write(true)
        .open(&a)?
        .set_modified(SystemTime::now() - Duration::from_secs(10))?;
    let grant = run_in(Action::Allow(folder.clone()), &state)?
        .grant
        .unwrap();
    let mut watch = demolens_core::local::FolderWatch::default();
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(1));

    // A manual scan can leave another identical file as the pending path.
    fs::copy(&a, &b)?;
    File::options()
        .write(true)
        .open(&b)?
        .set_modified(SystemTime::now() - Duration::from_secs(10))?;
    let permission = Queue::open(&state.join("queue.sqlite3"))?.permission()?;
    let mut queue = Queue::open(&state.join("queue.sqlite3"))?;
    demolens_core::discovery::scan_granted(&folder, &permission.folder_id, |demo| {
        if demo.path == b {
            queue.enqueue(&permission, &demo)?;
        }
        Ok(())
    })?;
    let lease = queue.claim(100)?.unwrap();
    assert_eq!(lease.path, b);
    assert!(queue.retry(&lease, 100)?);
    fs::remove_file(&b)?;
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(0));
    assert_eq!(queue.claim(120)?.unwrap().path, a);
    Ok(())
}

#[test]
fn folder_watch_repairs_a_renamed_lease_after_it_returns_to_pending() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("approved");
    fs::create_dir(&folder)?;
    let a = folder.join("a.dem");
    let b = folder.join("b.dem");
    fs::write(&a, b"PBDEMS2\0demo")?;
    File::options()
        .write(true)
        .open(&a)?
        .set_modified(SystemTime::now() - Duration::from_secs(10))?;
    let grant = run_in(Action::Allow(folder), &state)?.grant.unwrap();
    let mut watch = demolens_core::local::FolderWatch::default();
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(1));
    let mut queue = Queue::open(&state.join("queue.sqlite3"))?;
    let lease = queue.claim(100)?.unwrap();
    assert_eq!(lease.path, a);
    fs::rename(a, &b)?;
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(0));
    assert!(queue.retry(&lease, 100)?);

    // The renamed file was cached while the old lease was active.
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(0));
    assert_eq!(queue.claim(120)?.unwrap().path, b);
    Ok(())
}

#[test]
fn stopping_folder_watch_during_hashing_leaves_no_task_or_completed_hint() -> Result<()> {
    let root = tempfile::tempdir()?;
    let root = root.path().canonicalize()?;
    let state = root.join("state");
    private_subdirectory(&state)?;
    let folder = root.join("approved");
    fs::create_dir(&folder)?;
    let path = folder.join("large.dem");
    fs::write(&path, b"PBDEMS2\0")?;
    let file = File::options().write(true).open(&path)?;
    file.set_len(3 * 1024 * 1024)?;
    file.set_modified(SystemTime::now() - Duration::from_secs(10))?;
    drop(file);
    let grant = run_in(Action::Allow(folder), &state)?.grant.unwrap();
    let checks = std::cell::Cell::new(0);
    let mut watch = demolens_core::local::FolderWatch::default();
    assert!(
        watch
            .scan_in(&grant, &state, || {
                checks.set(checks.get() + 1);
                checks.get() < 3
            })
            .is_err()
    );
    assert_eq!(checks.get(), 3);
    assert_eq!(run_in(Action::Status, &state)?.pending, 0);
    assert_eq!(watch.scan_in(&grant, &state, || true)?.added, Some(1));
    Ok(())
}
