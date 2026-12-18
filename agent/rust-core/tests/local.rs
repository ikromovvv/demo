use std::fs::{self, File};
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
    other_process.resume()?;

    assert!(run_in(Action::ScanIf(original), &state).is_err());
    assert!(run_in(Action::ScanIf("00".into()), &state).is_err());
    let current = run_in(Action::Status, &state)?.grant.unwrap();
    assert_eq!(run_in(Action::ScanIf(current), &state)?.added, Some(0));
    Ok(())
}
