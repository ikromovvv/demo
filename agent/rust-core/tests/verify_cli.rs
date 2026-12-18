use ring::rand::SystemRandom;
use ring::signature::{Ed25519KeyPair, KeyPair};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    fs,
    path::{Path, PathBuf},
    process::Command,
};

const ARTIFACT: &[u8] = b"unexecutable fixture";
const QUEUE: &[u8] = b"queue sentinel";

struct Fixture {
    _temp: tempfile::TempDir,
    root: PathBuf,
    public_key: String,
}

impl Fixture {
    fn new() -> Self {
        let temp = tempfile::tempdir().unwrap();
        // macOS commonly exposes the temporary directory through a symlinked ancestor.
        let root = temp.path().canonicalize().unwrap();
        let key = Ed25519KeyPair::from_pkcs8(
            Ed25519KeyPair::generate_pkcs8(&SystemRandom::new())
                .unwrap()
                .as_ref(),
        )
        .unwrap();
        let manifest = serde_json::to_vec(&json!({
            "schema": 1, "product": "render-agent", "target": "windows-x86_64", "channel": "stable",
            "version": "0.8.2", "expires_at": 4102444800_u64, "size_bytes": ARTIFACT.len(),
            "sha256": hex::encode(Sha256::digest(ARTIFACT))
        }))
        .unwrap();
        fs::write(root.join("release.json"), &manifest).unwrap();
        fs::write(root.join("release.sig"), key.sign(&manifest).as_ref()).unwrap();
        fs::write(root.join("package.zip"), ARTIFACT).unwrap();
        fs::write(root.join("queue.sqlite3"), QUEUE).unwrap();
        Self {
            _temp: temp,
            root,
            public_key: hex::encode(key.public_key().as_ref()),
        }
    }

    fn staging_directory(&self) -> PathBuf {
        let directory = self.root.join("stage");
        fs::create_dir(&directory).unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&directory, fs::Permissions::from_mode(0o700)).unwrap();
        }
        directory
    }

    fn run(&self, trusted: bool, version: &str, destination: Option<&Path>, expected: bool) {
        self.run_with_artifact(
            trusted,
            version,
            Path::new("package.zip"),
            destination,
            expected,
        );
    }

    fn run_with_artifact(
        &self,
        trusted: bool,
        version: &str,
        artifact: &Path,
        destination: Option<&Path>,
        expected: bool,
    ) {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_demolens-verify"));
        cmd.current_dir(&self.root)
            .env_remove("DEMOLENS_UPDATE_PUBLIC_KEY_HEX");
        if trusted {
            cmd.env("DEMOLENS_UPDATE_PUBLIC_KEY_HEX", &self.public_key);
        }
        cmd.args([
            "render-agent",
            "windows-x86_64",
            "stable",
            version,
            "release.json",
            "release.sig",
        ])
        .arg(artifact);
        if let Some(destination) = destination {
            cmd.arg("--stage").arg(destination);
        }
        let result = cmd.output().unwrap();
        let payload: Value = serde_json::from_slice(&result.stdout).unwrap();
        assert_eq!(result.status.success(), expected);
        assert!(result.stderr.is_empty());
        if expected {
            let mut output =
                json!({"verified":true, "version":"0.8.2", "size_bytes":ARTIFACT.len()});
            if destination.is_some() {
                output["staged"] = json!(true);
            }
            assert_eq!(payload, output);
        } else {
            assert_eq!(payload, json!({"verified":false}));
        }
        assert_eq!(fs::read(self.root.join("queue.sqlite3")).unwrap(), QUEUE);
    }
}

#[test]
fn offline_check_requires_independent_trust_and_never_changes_queue_or_artifact() {
    let fixture = Fixture::new();
    fixture.run(false, "0.8.1", None, false);
    fixture.run(true, "0.8.1", None, true);
    fixture.run(true, "0.8.2", None, false);
    let source = fixture.root.join("package.zip");
    assert_eq!(fs::read(&source).unwrap(), ARTIFACT);
    fs::write(&source, b"tampered").unwrap();
    fixture.run(true, "0.8.1", None, false);
    assert_eq!(fs::read(source).unwrap(), b"tampered");
    assert_eq!(fs::read_dir(&fixture.root).unwrap().count(), 4);
}

#[test]
fn stage_publishes_verified_bytes_and_refuses_to_overwrite() {
    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let destination = directory.join("verified.zip");
    let source = fixture.root.join("package.zip");

    fixture.run(true, "0.8.1", Some(Path::new("stage/verified.zip")), true);
    assert_eq!(fs::read(&destination).unwrap(), ARTIFACT);
    assert_eq!(fs::read(&source).unwrap(), ARTIFACT);

    fs::write(&destination, b"existing destination").unwrap();
    fixture.run(true, "0.8.1", Some(&destination), false);
    assert_eq!(fs::read(&destination).unwrap(), b"existing destination");
    assert_eq!(fs::read_dir(&directory).unwrap().count(), 1);

    let second_destination = directory.join("second.zip");
    fixture.run(true, "0.8.1", Some(&second_destination), true);
    fs::rename(&source, fixture.root.join("old-package.zip")).unwrap();
    fs::write(&source, b"replacement package").unwrap();
    assert_eq!(fs::read(second_destination).unwrap(), ARTIFACT);
    assert_eq!(fs::read(source).unwrap(), b"replacement package");
    assert_eq!(fs::read_dir(directory).unwrap().count(), 2);
}

#[test]
fn stage_rejects_bad_trust_and_artifact_without_leaving_files() {
    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let destination = directory.join("verified.zip");
    fixture.run(false, "0.8.1", Some(&destination), false);
    fixture.run(true, "0.8.2", Some(&destination), false);
    assert_eq!(fs::read_dir(&directory).unwrap().count(), 0);
    for candidate in [
        ARTIFACT[..ARTIFACT.len() - 1].to_vec(),
        [ARTIFACT, b"x"].concat(),
        vec![b'x'; ARTIFACT.len()],
    ] {
        let source = fixture.root.join("package.zip");
        fs::write(&source, &candidate).unwrap();
        fixture.run(true, "0.8.1", Some(&destination), false);
        assert_eq!(fs::read(source).unwrap(), candidate);
        assert_eq!(fs::read_dir(&directory).unwrap().count(), 0);
    }
    fs::write(fixture.root.join("package.zip"), ARTIFACT).unwrap();
    fs::write(fixture.root.join("release.sig"), [0; 64]).unwrap();
    fixture.run(true, "0.8.1", Some(&destination), false);
    assert_eq!(fs::read_dir(directory).unwrap().count(), 0);
}

#[cfg(unix)]
#[test]
fn stage_refuses_symlinked_directories_and_destinations() {
    use std::os::unix::fs::symlink;

    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let directory_link = fixture.root.join("stage-link");
    symlink(&directory, &directory_link).unwrap();
    fixture.run(
        true,
        "0.8.1",
        Some(&directory_link.join("verified.zip")),
        false,
    );
    assert_eq!(fs::read_dir(&directory).unwrap().count(), 0);

    let destination_link = directory.join("verified.zip");
    let missing_target = fixture.root.join("missing-target");
    symlink(&missing_target, &destination_link).unwrap();
    fixture.run(true, "0.8.1", Some(&destination_link), false);
    assert_eq!(fs::read_link(&destination_link).unwrap(), missing_target);
    assert!(!missing_target.exists());
    assert_eq!(fs::read_dir(directory).unwrap().count(), 1);
}

#[test]
fn stage_rejects_parent_components_and_stream_syntax() {
    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    for destination in ["stage/../stage/verified.zip", "stage/verified.zip:stream"] {
        fixture.run(true, "0.8.1", Some(Path::new(destination)), false);
        assert_eq!(fs::read_dir(&directory).unwrap().count(), 0);
    }
}

#[cfg(unix)]
#[test]
fn stage_rejects_a_directory_accessible_to_other_users() {
    use std::os::unix::fs::PermissionsExt;

    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    fs::set_permissions(&directory, fs::Permissions::from_mode(0o755)).unwrap();
    fixture.run(true, "0.8.1", Some(&directory.join("verified.zip")), false);
    assert_eq!(fs::read_dir(&directory).unwrap().count(), 0);
}

fn stage_workspace(parent: &Path, suffix: &str) -> PathBuf {
    let name = format!(".demolens-stage-{suffix}");
    let path = parent.join(&name);
    fs::create_dir(&path).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
    }
    fs::write(
        path.join(".demolens-owner"),
        format!("DemoLens update workspace v1 {name}\n"),
    )
    .unwrap();
    path
}

#[test]
fn stage_recovers_only_authenticated_inactive_workspaces_and_can_repeat() {
    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let abandoned = stage_workspace(&directory, "0000000000000001");
    fs::write(abandoned.join("partial"), b"abandoned bytes").unwrap();
    let published = directory.join("published.zip");
    fs::write(&published, ARTIFACT).unwrap();
    let after_publication = stage_workspace(&directory, "0000000000000002");
    #[cfg(unix)]
    fs::hard_link(&published, after_publication.join("partial")).unwrap();

    let active = stage_workspace(&directory, "0000000000000003");
    let lock = fs::File::options()
        .read(true)
        .write(true)
        .open(active.join(".demolens-owner"))
        .unwrap();
    lock.try_lock().unwrap();
    fs::write(active.join("partial"), b"active bytes").unwrap();
    let malformed = stage_workspace(&directory, "0000000000000004");
    fs::write(
        malformed.join(".demolens-owner"),
        "DemoLens update workspace v1 .demolens-stage-0000000000000003\n",
    )
    .unwrap();
    fs::write(malformed.join("partial"), b"keep malformed").unwrap();
    let unknown = stage_workspace(&directory, "0000000000000005");
    fs::write(unknown.join("file.txt"), b"keep unknown").unwrap();
    fs::write(unknown.join("partial"), b"keep partial too").unwrap();
    let legacy = directory.join(".demolens-stage-ABCDEFGHIJKLMNOP");
    fs::write(&legacy, b"keep legacy").unwrap();

    let destination = directory.join("verified.zip");
    fixture.run(false, "0.8.1", Some(&destination), false);
    fixture.run(true, "0.8.2", Some(&destination), false);
    fixture.run(true, "0.8.1", None, true);
    fixture.run(true, "0.8.1", Some(&abandoned), false);
    fixture.run(true, "0.8.1", Some(&abandoned.join("new.zip")), false);
    assert!(abandoned.exists());
    assert!(after_publication.exists());

    fixture.run(true, "0.8.1", Some(&destination), true);
    assert!(!abandoned.exists());
    assert!(!after_publication.exists());
    assert_eq!(fs::read(&published).unwrap(), ARTIFACT);
    assert_eq!(fs::read(active.join("partial")).unwrap(), b"active bytes");

    drop(lock);
    fixture.run(true, "0.8.1", Some(&destination), false);
    fixture.run(true, "0.8.1", Some(&destination), false);
    assert!(!active.exists());
    assert_eq!(fs::read(&destination).unwrap(), ARTIFACT);
    assert_eq!(fs::read(&published).unwrap(), ARTIFACT);
    assert_eq!(
        fs::read(malformed.join("partial")).unwrap(),
        b"keep malformed"
    );
    assert_eq!(fs::read(unknown.join("file.txt")).unwrap(), b"keep unknown");
    assert_eq!(
        fs::read(unknown.join("partial")).unwrap(),
        b"keep partial too"
    );
    assert_eq!(fs::read(legacy).unwrap(), b"keep legacy");
}

#[cfg(unix)]
#[test]
fn stage_recovery_leaves_linked_workspaces_markers_and_payloads_untouched() {
    use std::os::unix::fs::symlink;

    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let outside = stage_workspace(&fixture.root, "0000000000000001");
    fs::write(outside.join("partial"), b"outside bytes").unwrap();
    let workspace_link = directory.join(outside.file_name().unwrap());
    symlink(&outside, &workspace_link).unwrap();

    let marker_link = stage_workspace(&directory, "0000000000000002");
    let marker = marker_link.join(".demolens-owner");
    let outside_marker = fixture.root.join("marker");
    fs::rename(&marker, &outside_marker).unwrap();
    symlink(&outside_marker, &marker).unwrap();
    fs::write(marker_link.join("partial"), b"other bytes").unwrap();

    let payload_link = stage_workspace(&directory, "0000000000000003");
    symlink(outside.join("partial"), payload_link.join("partial")).unwrap();

    fixture.run(true, "0.8.1", Some(&directory.join("verified.zip")), true);
    assert!(workspace_link.is_symlink());
    assert!(marker.is_symlink());
    assert!(payload_link.join("partial").is_symlink());
    assert_eq!(
        fs::read(marker_link.join("partial")).unwrap(),
        b"other bytes"
    );
    assert_eq!(fs::read(outside.join("partial")).unwrap(), b"outside bytes");
}

#[test]
fn stage_refuses_reserved_inputs_and_leaves_standalone_verification_available() {
    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let workspace = stage_workspace(&directory, "0000000000000001");
    let partial = workspace.join("partial");
    fs::write(&partial, ARTIFACT).unwrap();
    let destination = directory.join("verified.zip");
    fixture.run_with_artifact(true, "0.8.1", &partial, None, true);
    fixture.run_with_artifact(true, "0.8.1", &partial, Some(&destination), false);
    assert_eq!(fs::read(&partial).unwrap(), ARTIFACT);
    assert!(!destination.exists());

    #[cfg(unix)]
    {
        let alias = fixture.root.join("workspace-alias");
        std::os::unix::fs::symlink(&workspace, &alias).unwrap();
        fixture.run_with_artifact(
            true,
            "0.8.1",
            &alias.join("partial"),
            Some(&destination),
            false,
        );
        assert_eq!(fs::read(&partial).unwrap(), ARTIFACT);
        assert!(!destination.exists());
    }
}

#[cfg(windows)]
#[test]
fn stage_recovery_skips_workspace_junctions_and_rejects_linked_input_ancestors() {
    use std::os::windows::process::CommandExt;

    let fixture = Fixture::new();
    let directory = fixture.staging_directory();
    let outside = stage_workspace(&fixture.root, "0000000000000001");
    let partial = outside.join("partial");
    fs::write(&partial, ARTIFACT).unwrap();
    let link = directory.join(outside.file_name().unwrap());
    let alias = fixture.root.join("workspace-alias");
    for junction in [&link, &alias] {
        let command = format!(
            r#"mklink /J "{}" "{}""#,
            junction.display(),
            outside.display()
        );
        let output = Command::new("cmd")
            .raw_arg("/D /S /C")
            .raw_arg(command)
            .output()
            .unwrap();
        assert!(output.status.success(), "{output:?}");
    }
    let destination = directory.join("verified.zip");
    fixture.run_with_artifact(
        true,
        "0.8.1",
        &alias.join("partial"),
        Some(&destination),
        false,
    );
    fixture.run(true, "0.8.1", Some(&destination), true);
    assert_eq!(fs::read(link.join("partial")).unwrap(), ARTIFACT);
    assert_eq!(fs::read(&partial).unwrap(), ARTIFACT);
    fs::remove_dir(link).unwrap();
    fs::remove_dir(alias).unwrap();
}
