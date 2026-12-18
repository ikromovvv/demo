use std::fs;
use std::sync::Barrier;
use std::thread;
use std::time::{SystemTime, UNIX_EPOCH};

use anyhow::Result;
use demolens_core::discovery::Demo;
use demolens_core::queue::{Queue, Summary, TaskProgress};
use rusqlite::{Connection, params};
use tempfile::TempDir;

fn version(connection: &Connection) -> Result<i32> {
    Ok(connection.pragma_query_value(None, "user_version", |row| row.get(0))?)
}

#[test]
fn upgrades_both_unversioned_layouts_and_preserves_grant_and_tasks() -> Result<()> {
    for has_summaries in [false, true] {
        let directory = TempDir::new()?;
        let folder = directory.path().canonicalize()?;
        let path = folder.join("queue.sqlite3");
        let mut queue = Queue::open(&path)?;
        queue.allow(&folder)?;
        let permission = queue.permission()?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
        for hash in ['a', 'b', 'c', 'd', 'e'] {
            queue.enqueue(
                &permission,
                &Demo {
                    path: folder.join(format!("{hash}.dem")),
                    sha256: hash.to_string().repeat(64),
                    size: 100,
                },
            )?;
        }
        let done = queue.claim(now)?.unwrap();
        let summary = Summary {
            schema_version: "1".to_owned(),
            sha256: done.sha256.clone(),
            file_size: done.size,
            parser_version: "1.2.3".to_owned(),
            rounds: 3,
            highlights: 5,
        };
        assert!(queue.complete_with_summary(&done, now, &summary)?);
        let delayed = queue.claim(now)?.unwrap();
        assert!(queue.retry(&delayed, now)?);
        let active = queue.claim(now)?.unwrap();
        drop(queue);

        let legacy = Connection::open(&path)?;
        legacy.execute(
            "UPDATE tasks SET state = 'failed', attempt = 4 WHERE sha256 = ?1",
            ["d".repeat(64)],
        )?;
        legacy.execute(
            "UPDATE tasks SET ready_at = ?1 WHERE id = ?2",
            params![now + 3600, delayed.id],
        )?;
        legacy.execute(
            "UPDATE tasks SET lease_until = ?1 WHERE id = ?2",
            params![now + 3600, active.id],
        )?;
        if !has_summaries {
            legacy.execute_batch("DROP TRIGGER tasks_delete_summary; DROP TABLE summaries;")?;
        }
        legacy.pragma_update(None, "user_version", 0)?;

        let mut queue = Queue::open(&path)?;
        assert_eq!(version(&legacy)?, 1);
        assert_eq!(queue.permission()?, permission);
        let status = queue.status()?;
        assert_eq!(status.folder.as_deref(), Some(folder.as_path()));
        assert_eq!(status.pending, 3);
        assert_eq!(status.failed, 1);
        assert_eq!(
            status.progress,
            TaskProgress {
                ready: 1,
                delayed: 1,
                active: 1,
                expired: 0,
                done: 1,
            }
        );
        assert_eq!(queue.latest_summary()?, has_summaries.then_some(summary));
        assert!(queue.complete(&active, now)?);

        // A subsequent open and migration of the paused legacy grant preserve state.
        queue.pause()?;
        let generation = || {
            legacy.query_row("SELECT generation FROM consent", [], |row| {
                row.get::<_, Vec<u8>>(0)
            })
        };
        let paused_generation = generation()?;
        drop(queue);
        legacy.pragma_update(None, "user_version", 0)?;
        for _ in 0..2 {
            let queue = Queue::open(&path)?;
            assert!(queue.status()?.paused);
            assert_eq!(generation()?, paused_generation);
            assert_eq!(queue.status()?.progress.done, 2);
            assert_eq!(version(&legacy)?, 1);
        }
    }
    Ok(())
}

#[test]
fn failed_initialization_rolls_back_created_tables_and_version() -> Result<()> {
    let directory = TempDir::new()?;
    let path = directory.path().join("queue.sqlite3");
    let connection = Connection::open(&path)?;
    // Force an error after several DDL statements have run.
    connection.execute_batch("CREATE TABLE tasks_leased (marker TEXT);")?;
    assert!(Queue::open(&path).is_err());
    assert_eq!(version(&connection)?, 0);
    let objects: Vec<String> = connection
        .prepare("SELECT name FROM sqlite_master ORDER BY name")?
        .query_map([], |row| row.get(0))?
        .collect::<rusqlite::Result<_>>()?;
    assert_eq!(objects, ["tasks_leased"]);

    connection.execute_batch("DROP TABLE tasks_leased;")?;
    assert!(Queue::open(&path)?.status()?.folder.is_none());
    assert_eq!(version(&connection)?, 1);
    Ok(())
}

#[test]
fn future_version_is_rejected_without_writing_to_database() -> Result<()> {
    let directory = TempDir::new()?;
    let path = directory.path().join("queue.sqlite3");
    let future = Connection::open(&path)?;
    future
        .execute_batch("CREATE TABLE future (marker TEXT); INSERT INTO future VALUES ('kept');")?;
    future.pragma_update(None, "user_version", 2)?;
    drop(future);
    let before = fs::read(&path)?;

    let Err(error) = Queue::open(&path) else {
        panic!("a future schema must fail to open");
    };
    assert!(
        error
            .to_string()
            .contains("unsupported queue schema version 2")
    );
    assert_eq!(fs::read(&path)?, before);
    Ok(())
}

#[test]
fn concurrent_first_open_initializes_once() -> Result<()> {
    let directory = TempDir::new()?;
    let path = directory.path().join("queue.sqlite3");
    let barrier = Barrier::new(8);
    thread::scope(|scope| -> Result<()> {
        let workers: Vec<_> = (0..8)
            .map(|_| {
                scope.spawn(|| -> Result<()> {
                    barrier.wait();
                    assert!(Queue::open(&path)?.status()?.folder.is_none());
                    Ok(())
                })
            })
            .collect();
        for worker in workers {
            worker.join().expect("queue opener panicked")?;
        }
        Ok(())
    })?;
    assert_eq!(version(&Connection::open(&path)?)?, 1);
    Ok(())
}
