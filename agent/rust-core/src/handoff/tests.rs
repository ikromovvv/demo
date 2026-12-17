use super::*;
use demolens_core::discovery::scan_granted;
use std::path::PathBuf;
use tempfile::TempDir;

// An installed, offline Python module exercises the exact -I -m process boundary.
// It has no dependencies and deliberately cannot see the original demo path.
fn interpreter() -> (TempDir, PathBuf) {
    let env = tempfile::tempdir().unwrap();
    let python = if cfg!(windows) { "python" } else { "python3" };
    let venv = env.path().join("local python");
    assert!(
        Command::new(python)
            .args(["-I", "-m", "venv", "--without-pip"])
            .arg(&venv)
            .status()
            .unwrap()
            .success()
    );
    let exe = venv.join(if cfg!(windows) {
        "Scripts/python.exe"
    } else {
        "bin/python"
    });
    let install = "import sysconfig, pathlib, sys; (pathlib.Path(sysconfig.get_path('purelib')) / 'demolens_parser.py').write_text(sys.argv[1], encoding='utf-8')";
    assert!(
        Command::new(&exe)
            .args(["-I", "-c", install, include_str!("fixture.py")])
            .status()
            .unwrap()
            .success()
    );
    (env, exe)
}

struct Fixture {
    _dir: TempDir,
    state: PathBuf,
    queue: Queue,
    demo: PathBuf,
}

impl Fixture {
    fn new(mode: &str) -> Result<Self> {
        let dir = tempfile::tempdir()?;
        let root = dir.path().canonicalize()?;
        let state = root.join("state");
        let folder = root.join("private folder");
        fs::create_dir(&state)?;
        fs::create_dir(&folder)?;
        let demo = folder.join("sensitive player.dem");
        fs::write(&demo, format!("PBDEMS2\0{mode}"))?;
        File::options()
            .write(true)
            .open(&demo)?
            .set_modified(SystemTime::now() - Duration::from_secs(60))?;
        let mut queue = Queue::open(&state.join("queue.sqlite3"))?;
        queue.allow(&folder)?;
        let permission = queue.permission()?;
        scan_granted(&folder, &permission.folder_id, |item| {
            queue.enqueue(&permission, &item)?;
            Ok(())
        })?;
        ensure!(queue.status()?.pending == 1);
        Ok(Self {
            _dir: dir,
            state,
            queue,
            demo,
        })
    }

    fn clean(&self) -> Result<()> {
        for entry in fs::read_dir(&self.state)? {
            ensure!(!entry?.file_name().to_string_lossy().starts_with("parse-"));
        }
        ensure!(self.demo.is_file());
        Ok(())
    }
}

#[test]
fn parser_and_lock_are_checked_before_spending_an_attempt() -> Result<()> {
    let (_venv, python) = interpreter();
    let mut fixture = Fixture::new("ok")?;
    let state = &fixture.state;
    let limit = Duration::from_secs(10);
    let queue = &mut fixture.queue;
    assert!(matches!(
        parse_one(queue, state, Path::new("python"), limit),
        Err(Failure::Runtime)
    ));
    // Simulate a stale installation which exits 0 but has no compatible protocol.
    let probe = Command::new(&python)
        .args(["-I", "-c", "import pathlib, sysconfig; (pathlib.Path(sysconfig.get_path('purelib'))/'missing').touch()"])
        .status()?;
    assert!(probe.success());
    assert!(matches!(
        parse_one(queue, state, &python, limit),
        Err(Failure::Runtime)
    ));
    let lock = File::create(state.join("parser.lock"))?;
    lock.lock()?;
    assert!(matches!(
        parse_one(queue, state, &python, limit),
        Err(Failure::Busy)
    ));
    drop(lock);
    assert_eq!(queue.claim(now()?)?.unwrap().attempt, 1);
    fixture.clean()
}

#[test]
fn parses_one_verified_snapshot_and_revokes_the_summary() -> Result<()> {
    let (_venv, python) = interpreter();
    let mut f = Fixture::new("ok")?;
    let result = parse_one(&mut f.queue, &f.state, &python, Duration::from_secs(10))
        .unwrap()
        .unwrap();
    assert_eq!((result.rounds, result.highlights), (9, 2));
    assert_eq!(f.queue.latest_summary()?, Some(result));
    assert_eq!(f.queue.status()?.pending, 0);
    f.queue.revoke()?;
    assert!(f.queue.latest_summary()?.is_none());
    f.clean()
}

#[test]
fn failures_leave_no_partial_result_or_snapshot() -> Result<()> {
    let (_venv, python) = interpreter();
    for mode in [
        "bad", "mismatch", "large", "extra", "crash", "changed", "timeout",
    ] {
        let mut f = Fixture::new(mode)?;
        if mode == "changed" {
            fs::write(&f.demo, b"PBDEMS2\0altered")?;
        }
        let limit = if mode == "timeout" {
            Duration::from_millis(500)
        } else {
            Duration::from_secs(10)
        };
        assert!(
            matches!(
                parse_one(&mut f.queue, &f.state, &python, limit),
                Err(Failure::Processing)
            ),
            "{mode}"
        );
        assert!(f.queue.latest_summary()?.is_none());
        assert!(f.queue.claim(now()?)?.is_none());
        assert_eq!(f.queue.status()?.pending, 1);
        f.clean()?;
    }
    Ok(())
}

#[test]
fn pause_or_revoke_stops_a_running_parser() -> Result<()> {
    let (_venv, python) = interpreter();
    for revoke in [false, true] {
        let mut f = Fixture::new("timeout")?;
        let state = f.state.clone();
        let control = thread::spawn(move || -> Result<()> {
            let mut other = Queue::open(&state.join("queue.sqlite3"))?;
            for _ in 0..200 {
                if fs::read_dir(&state)?
                    .flatten()
                    .any(|entry| entry.path().join("started").is_file())
                {
                    return if revoke {
                        other.revoke()
                    } else {
                        other.pause()
                    };
                }
                thread::sleep(Duration::from_millis(50));
            }
            anyhow::bail!("parser did not start")
        });
        assert!(matches!(
            parse_one(&mut f.queue, &f.state, &python, Duration::from_secs(15)),
            Err(Failure::Processing)
        ));
        control.join().unwrap()?;
        assert!(f.queue.latest_summary()?.is_none());
        assert_eq!(f.queue.status()?.pending, u64::from(!revoke));
        f.clean()?;
    }
    Ok(())
}

#[test]
fn grant_changed_during_readiness_does_not_consume_new_work() -> Result<()> {
    let (_venv, python) = interpreter();
    assert!(Command::new(&python)
        .args(["-I", "-c", "import pathlib, sysconfig; (pathlib.Path(sysconfig.get_path('purelib'))/'delay').touch()"])
        .status()?.success());
    let mut f = Fixture::new("ok")?;
    let state = f.state.clone();
    let folder = f.demo.parent().unwrap().to_owned();
    let control = thread::spawn(move || -> Result<()> {
        let mut q = Queue::open(&state.join("queue.sqlite3"))?;
        for _ in 0..200 {
            if fs::read_dir(&state)?
                .flatten()
                .any(|entry| entry.path().join("probing").is_file())
            {
                q.revoke()?;
                q.allow(&folder)?;
                let grant = q.permission()?;
                return scan_granted(&folder, &grant.folder_id, |item| {
                    q.enqueue(&grant, &item)?;
                    Ok(())
                });
            }
            thread::sleep(Duration::from_millis(50));
        }
        anyhow::bail!("probe did not start")
    });
    assert!(parse_one(&mut f.queue, &f.state, &python, Duration::from_secs(10)).is_err());
    control.join().unwrap()?;
    assert_eq!(f.queue.claim(now()?)?.unwrap().attempt, 1);
    f.clean()
}
