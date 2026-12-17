use ring::rand::SystemRandom;
use ring::signature::{Ed25519KeyPair, KeyPair};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{fs, process::Command};

#[test]
fn offline_check_requires_independent_trust_and_never_changes_queue_or_artifact() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path();
    let key = Ed25519KeyPair::from_pkcs8(
        Ed25519KeyPair::generate_pkcs8(&SystemRandom::new())
            .unwrap()
            .as_ref(),
    )
    .unwrap();
    let artifact = b"unexecutable fixture";
    let manifest = serde_json::to_vec(&json!({
        "schema": 1, "product": "render-agent", "target": "windows-x86_64", "channel": "stable",
        "version": "0.8.2", "expires_at": 4102444800_u64, "size_bytes": artifact.len(),
        "sha256": hex::encode(Sha256::digest(artifact))
    }))
    .unwrap();
    fs::write(root.join("release.json"), &manifest).unwrap();
    fs::write(root.join("release.sig"), key.sign(&manifest).as_ref()).unwrap();
    fs::write(root.join("package.zip"), artifact).unwrap();
    fs::write(root.join("queue.sqlite3"), b"queue sentinel").unwrap();
    let run = |trusted: bool, version: &str, expected: bool| {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_demolens-verify"));
        cmd.current_dir(root)
            .env_remove("DEMOLENS_UPDATE_PUBLIC_KEY_HEX");
        if trusted {
            cmd.env(
                "DEMOLENS_UPDATE_PUBLIC_KEY_HEX",
                hex::encode(key.public_key().as_ref()),
            );
        }
        let result = cmd
            .args([
                "render-agent",
                "windows-x86_64",
                "stable",
                version,
                "release.json",
                "release.sig",
                "package.zip",
            ])
            .output()
            .unwrap();
        let payload: Value = serde_json::from_slice(&result.stdout).unwrap();
        assert_eq!(result.status.success(), expected);
        assert_eq!(payload["verified"], expected);
        if !expected {
            assert_eq!(payload, json!({"verified":false}));
        }
        assert!(result.stderr.is_empty());
        assert_eq!(
            fs::read(root.join("queue.sqlite3")).unwrap(),
            b"queue sentinel"
        );
        assert_eq!(fs::read_dir(root).unwrap().count(), 4);
    };
    run(false, "0.8.1", false);
    run(true, "0.8.1", true);
    run(true, "0.8.2", false);
    assert_eq!(fs::read(root.join("package.zip")).unwrap(), artifact);
    fs::write(root.join("package.zip"), b"tampered").unwrap();
    run(true, "0.8.1", false);
    assert_eq!(fs::read(root.join("package.zip")).unwrap(), b"tampered");
}
