use super::*;

fn private_dir() -> Result<tempfile::TempDir> {
    let mut builder = tempfile::Builder::new();
    builder.prefix("demolens-vault-");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        builder.permissions(fs::Permissions::from_mode(0o700));
    }
    Ok(builder.tempdir()?)
}

fn record() -> Record {
    Record {
        origin: "https://example.invalid".to_owned(),
        device_id: 2,
        account_id: 42,
        access: "synthetic-access".to_owned(),
        refresh: Some("synthetic-refresh".to_owned()),
        expires_at: 60,
    }
}

#[test]
fn credential_record_round_trips_with_uncertain_refresh() -> Result<()> {
    let mut expected = record();
    let actual = decode(&encode(&expected)?)?;
    assert_eq!(actual.origin, expected.origin);
    assert_eq!(actual.device_id, expected.device_id);
    assert_eq!(actual.account_id, expected.account_id);
    assert_eq!(actual.access, expected.access);
    assert_eq!(actual.refresh, expected.refresh);
    assert_eq!(actual.expires_at, expected.expires_at);
    expected.refresh = None;
    assert!(decode(&encode(&expected)?)?.refresh.is_none());
    Ok(())
}

#[test]
fn invalid_or_oversized_credentials_report_only_generic_errors() {
    let mut expected = record();
    expected.access = "synthetic-secret".repeat(RECORD_LIMIT);
    assert_eq!(
        encode(&expected).unwrap_err().to_string(),
        "invalid device credential record"
    );
    for invalid in [b"synthetic-secret".as_slice(), expected.access.as_bytes()] {
        assert_eq!(
            decode(invalid).err().unwrap().to_string(),
            "invalid device credential record"
        );
    }
}

#[test]
fn lock_rejects_parallel_use_and_is_released_without_leaving_tokens() -> Result<()> {
    let root = private_dir()?;
    let (lock, profile) = lock_profile(root.path())?;
    assert!(lock_profile(root.path()).is_err());
    assert_eq!(fs::metadata(root.path().join(LOCK_NAME))?.len(), 0);
    drop(lock);
    let (_lock, same_profile) = lock_profile(root.path())?;
    assert_eq!(same_profile, profile);
    let another = private_dir()?;
    let (_other_lock, another_profile) = lock_profile(another.path())?;
    assert_ne!(another_profile, profile);
    Ok(())
}

#[cfg(unix)]
#[test]
fn drop_releases_lock_even_if_the_descriptor_was_inherited() -> Result<()> {
    let root = private_dir()?;
    let (lock, _) = lock_profile(root.path())?;
    // The duplicate shares the same open file description, as it would after fork.
    let inherited = lock.0.try_clone()?;
    drop(lock);
    let (_next_lock, _) = lock_profile(root.path())?;
    drop(inherited);
    Ok(())
}

#[cfg(unix)]
#[test]
fn redirected_or_non_private_state_and_lock_are_rejected() -> Result<()> {
    use std::os::unix::fs::{PermissionsExt, symlink};

    let root = private_dir()?;
    let alias = root.path().join("alias");
    symlink(root.path(), &alias)?;
    assert!(lock_profile(&alias).is_err());

    fs::set_permissions(root.path(), fs::Permissions::from_mode(0o755))?;
    assert!(lock_profile(root.path()).is_err());
    fs::set_permissions(root.path(), fs::Permissions::from_mode(0o700))?;
    let lock = root.path().join(LOCK_NAME);
    symlink(root.path().join("unrelated"), &lock)?;
    assert!(lock_profile(root.path()).is_err());
    assert!(!root.path().join("unrelated").exists());
    fs::remove_file(&lock)?;

    let (opened, _) = lock_profile(root.path())?;
    drop(opened);
    fs::hard_link(&lock, root.path().join("another-lock-link"))?;
    assert!(lock_profile(root.path()).is_err());
    Ok(())
}

#[test]
fn new_installation_at_same_profile_path_uses_a_different_key() -> Result<()> {
    let root = private_dir()?;
    let (lock, first_key) = lock_profile(root.path())?;
    let installation = root.path().join(INSTALLATION_NAME);
    let first_id = fs::read(&installation)?;
    assert_eq!(first_id.len(), INSTALLATION_LEN);
    drop(lock);

    fs::remove_file(&installation)?;
    let (_lock, second_key) = lock_profile(root.path())?;
    assert_ne!(second_key, first_key);
    assert_ne!(fs::read(installation)?, first_id);
    Ok(())
}

#[test]
fn corrupt_installation_identity_is_rejected_and_preserved() -> Result<()> {
    let root = private_dir()?;
    let (lock, _) = lock_profile(root.path())?;
    drop(lock);

    let installation = root.path().join(INSTALLATION_NAME);
    let mut invalid = fs::read(&installation)?;
    invalid.push(0);
    fs::write(&installation, &invalid)?;
    assert!(lock_profile(root.path()).is_err());
    assert_eq!(fs::read(installation)?, invalid);
    Ok(())
}
