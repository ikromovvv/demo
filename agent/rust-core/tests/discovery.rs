use std::fs::{self, File};
use std::io;
use std::path::{Component, MAIN_SEPARATOR_STR, Path, PathBuf};
use std::time::{Duration, SystemTime};

use demolens_core::discovery::{
    MAX_DEMO_BYTES, MIN_DEMO_AGE, approved_folder, copy_verified, folder_id, scan, scan_granted,
};
use demolens_core::queue::{Lease, Permission, Queue};
use tempfile::tempdir;

const BODY: &[u8] = b"PBDEMS2\0synthetic demo";

fn write_old(path: &Path, contents: &[u8]) {
    fs::write(path, contents).unwrap();
    mark_old(&File::options().write(true).open(path).unwrap());
}

fn mark_old(file: &File) {
    file.set_modified(SystemTime::now() - MIN_DEMO_AGE - Duration::from_secs(2))
        .unwrap();
}

// macOS temp directories can be reached through /var, a system symlink.
fn folder() -> (tempfile::TempDir, std::path::PathBuf) {
    let temp = tempdir().unwrap();
    let path = temp.path().canonicalize().unwrap();
    (temp, path)
}

#[test]
fn accepts_only_completed_cs2_demos_in_the_granted_directory() {
    let (_temp, path) = folder();
    write_old(&path.join("match.DEM"), BODY);
    write_old(&path.join("legacy.dem"), b"HL2DEMO\0synthetic demo");
    write_old(&path.join("empty.dem"), b"");
    write_old(&path.join("only-header.dem"), &BODY[..8]);
    write_old(&path.join("packed.dem.zst"), BODY);
    fs::write(path.join("still-writing.dem"), BODY).unwrap();
    fs::create_dir(path.join("sub.dem")).unwrap();
    write_old(&path.join("sub.dem").join("nested.dem"), BODY);
    let large = path.join("large.dem");
    fs::write(&large, BODY).unwrap();
    let file = File::options().write(true).open(&large).unwrap();
    file.set_len(MAX_DEMO_BYTES + 1).unwrap();
    mark_old(&file);
    drop(file);

    let mut found = Vec::new();
    scan(&approved_folder(&path).unwrap(), |demo| {
        found.push(demo);
        Ok(())
    })
    .unwrap();
    assert_eq!(found.len(), 1);
    let demo = &found[0];
    assert_eq!(demo.path, path.join("match.DEM"));
    assert_eq!(demo.size, BODY.len() as u64);
    assert_eq!(
        demo.sha256,
        "1ea24ed2bb09191bf2830b009febb8ed9dd0709e8bdc8f729c80bd0f611f95f3"
    );
}

#[test]
fn returns_callback_failure_immediately() {
    let (_temp, path) = folder();
    write_old(&path.join("match.dem"), BODY);
    write_old(&path.join("another.dem"), BODY);
    let mut calls = 0;
    let result = scan(&path, |_| {
        calls += 1;
        anyhow::bail!("grant revoked")
    });
    assert_eq!(calls, 1);
    assert_eq!(result.unwrap_err().to_string(), "grant revoked");
}

#[test]
fn rejects_parent_traversal_and_non_directories() {
    let (_temp, path) = folder();
    fs::create_dir(path.join("nested")).unwrap();
    write_old(&path.join("match.dem"), BODY);
    assert!(approved_folder(&path.join("match.dem")).is_err());
    for base in traversal_bases(&path) {
        // PathBuf::join normalizes Windows verbatim paths. Build the raw input
        // just as a caller can type it so the traversal reaches validation.
        let mut input = base.to_os_string();
        input.push(MAIN_SEPARATOR_STR);
        input.push("nested");
        input.push(MAIN_SEPARATOR_STR);
        input.push("..");
        let traversal = Path::new(&input);
        assert!(
            traversal
                .components()
                .any(|part| part == Component::ParentDir)
        );
        let error = approved_folder(traversal).unwrap_err();
        assert!(error.to_string().contains("Parent directory components"));
    }
    assert!(approved_folder(Path::new("")).is_err());
}

#[cfg(not(windows))]
fn traversal_bases(path: &Path) -> [&std::ffi::OsStr; 1] {
    [path.as_os_str()]
}

#[cfg(windows)]
fn traversal_bases(path: &Path) -> [&std::ffi::OsStr; 2] {
    let verbatim = path.to_str().expect("test temp path is Unicode");
    let ordinary = verbatim
        .strip_prefix(r"\\?\")
        .expect("canonical Windows temp directory uses a verbatim prefix");
    [path.as_os_str(), std::ffi::OsStr::new(ordinary)]
}

#[cfg(unix)]
#[test]
fn skips_symlink_candidates_and_rejects_symlink_components() {
    use std::os::unix::fs::symlink;

    let (_temp, path) = folder();
    let (_outside, outside) = folder();
    fs::create_dir(outside.join("nested")).unwrap();
    write_old(&outside.join("outside.dem"), BODY);
    symlink(outside.join("outside.dem"), path.join("linked.dem")).unwrap();
    symlink(&outside, path.join("redirect")).unwrap();
    assert!(approved_folder(&path.join("redirect")).is_err());
    assert!(approved_folder(&path.join("redirect/nested")).is_err());
    assert!(scan(&path.join("redirect"), |_| anyhow::bail!("escaped")).is_err());
    scan(&path, |_| anyhow::bail!("escaped")).unwrap();
}

#[cfg(unix)]
#[test]
fn stops_accepting_entries_if_the_granted_folder_is_replaced_during_scan() {
    use std::os::unix::fs::symlink;

    let (_temp, path) = folder();
    let original = path.join("approved");
    let moved = path.join("moved");
    let other = path.join("other");
    fs::create_dir(&original).unwrap();
    fs::create_dir(&other).unwrap();
    for name in ["first.dem", "second.dem", "third.dem"] {
        write_old(&original.join(name), BODY);
        write_old(&other.join(name), BODY);
    }

    let mut accepted = 0;
    scan(&original, |_| {
        accepted += 1;
        fs::rename(&original, &moved)?;
        symlink(&other, &original)?;
        Ok(())
    })
    .unwrap();
    assert_eq!(accepted, 1);
}

#[cfg(windows)]
#[test]
fn rejects_junctions_without_requiring_symlink_privileges() {
    use std::os::windows::process::CommandExt;
    use std::process::Command;

    let (_temp, path) = folder();
    let (_outside, outside) = folder();
    fs::create_dir(outside.join("nested")).unwrap();
    let link = path.join("redirect");
    // Strip the verbatim prefix for the Windows shell's mklink command.
    let link_arg = link.to_str().unwrap().trim_start_matches(r"\\?\");
    let target_arg = outside.to_str().unwrap().trim_start_matches(r"\\?\");
    let command = format!("mklink /J \"{link_arg}\" \"{target_arg}\"");
    let result = Command::new("cmd")
        .raw_arg("/D /S /C")
        .raw_arg(command)
        .output()
        .unwrap();
    assert!(result.status.success(), "{:?}", result);
    assert!(approved_folder(&link).is_err());
    assert!(approved_folder(&link.join("nested")).is_err());
    assert!(scan(&link, |_| anyhow::bail!("escaped")).is_err());
    fs::remove_dir(link).unwrap();
}

#[test]
fn grant_accepts_directory_updates_and_rejects_a_replacement_directory() {
    let (_temp, path) = folder();
    let approved = path.join("approved");
    let moved = path.join("moved");
    fs::create_dir(&approved).unwrap();
    let id = folder_id(&approved).unwrap();
    write_old(&approved.join("match.dem"), BODY);
    let mut calls = 0;
    scan_granted(&approved, &id, |_| {
        calls += 1;
        Ok(())
    })
    .unwrap();
    assert_eq!(calls, 1);

    fs::rename(&approved, &moved).unwrap();
    fs::create_dir(&approved).unwrap();
    write_old(&approved.join("new.dem"), BODY);
    assert_ne!(id, folder_id(&approved).unwrap());
    let result = scan_granted(&approved, &id, |_| {
        calls += 1;
        Ok(())
    });
    assert!(result.is_err());
    assert_eq!(calls, 1);
}

fn leased_file(base: &Path, body: &[u8]) -> (PathBuf, Permission, Lease) {
    let directory = base.join("approved");
    fs::create_dir(&directory).unwrap();
    let path = directory.join("match.dem");
    write_old(&path, body);
    let mut queue = Queue::open(&base.join("queue.sqlite3")).unwrap();
    queue.allow(&directory).unwrap();
    let permission = queue.permission().unwrap();
    scan_granted(&directory, &permission.folder_id, |demo| {
        assert!(queue.enqueue(&permission, &demo)?);
        Ok(())
    })
    .unwrap();
    let lease = queue.claim(1).unwrap().unwrap();
    (path, permission, lease)
}

#[test]
fn copies_the_leased_bytes_and_stops_after_cancellation() {
    let (_temp, base) = folder();
    let mut body = BODY.to_vec();
    body.resize(200_000, b'x');
    let (_, permission, lease) = leased_file(&base, &body);
    let mut output = Vec::new();
    copy_verified(&permission, &lease, &mut output, || Ok(())).unwrap();
    assert_eq!(output, body);

    output.clear();
    let mut checks = 0;
    let result = copy_verified(&permission, &lease, &mut output, || {
        checks += 1;
        anyhow::ensure!(checks < 4, "lease expired");
        Ok(())
    });
    assert_eq!(result.unwrap_err().to_string(), "lease expired");
    assert_eq!(checks, 4);
    assert_eq!(output, body[..(8 + 64 * 1024)]);
}

#[test]
fn rejects_changed_content_even_when_size_and_header_match() {
    let (_temp, base) = folder();
    let (path, permission, lease) = leased_file(&base, BODY);
    let mut replacement = BODY.to_vec();
    *replacement.last_mut().unwrap() = b'!';
    write_old(&path, &replacement);
    let error = copy_verified(&permission, &lease, &mut io::sink(), || Ok(())).unwrap_err();
    assert!(error.to_string().contains("digest changed"));

    replacement[0] = b'X';
    write_old(&path, &replacement);
    let mut output = Vec::new();
    assert!(copy_verified(&permission, &lease, &mut output, || Ok(())).is_err());
    assert!(output.is_empty());

    write_old(&path, &[BODY, b"added bytes"].concat());
    assert!(copy_verified(&permission, &lease, &mut output, || Ok(())).is_err());
    assert!(output.is_empty());
}

#[test]
fn rejects_a_replacement_directory_even_with_identical_demo_bytes() {
    let (_temp, base) = folder();
    let (path, permission, lease) = leased_file(&base, BODY);
    fs::rename(&permission.folder, base.join("moved")).unwrap();
    fs::create_dir(&permission.folder).unwrap();
    write_old(&path, BODY);
    let mut output = Vec::new();
    assert!(copy_verified(&permission, &lease, &mut output, || Ok(())).is_err());
    assert!(output.is_empty());
}

#[cfg(unix)]
#[test]
fn rejects_a_replacement_symlink_even_with_identical_demo_bytes() {
    let (_temp, base) = folder();
    let (path, permission, lease) = leased_file(&base, BODY);
    let outside = base.join("outside.dem");
    fs::rename(&path, &outside).unwrap();
    std::os::unix::fs::symlink(&outside, &path).unwrap();
    let mut output = Vec::new();
    assert!(copy_verified(&permission, &lease, &mut output, || Ok(())).is_err());
    assert!(output.is_empty());
}

#[cfg(unix)]
#[test]
fn rejects_a_demo_renamed_during_copy() {
    let (_temp, base) = folder();
    let (path, permission, lease) = leased_file(&base, BODY);
    let parked = base.join("moved.dem");
    let mut checks = 0;
    let result = copy_verified(&permission, &lease, &mut io::sink(), || {
        checks += 1;
        if checks == 2 {
            fs::rename(&path, &parked)?;
            write_old(&path, BODY);
        }
        Ok(())
    });
    assert!(result.unwrap_err().to_string().contains("changed"));
}
