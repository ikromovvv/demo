use super::*;
use std::cell::RefCell;

#[derive(Default)]
struct Fake(RefCell<Vec<Option<String>>>);
impl Vault for Fake {
    fn load(&self) -> Result<Option<Record>> {
        unreachable!()
    }
    fn save(&self, r: &Record) -> Result<()> {
        self.0.borrow_mut().push(r.refresh.clone());
        Ok(())
    }
    fn clear(&self) -> Result<()> {
        unreachable!()
    }
}

fn record() -> Record {
    Record {
        origin: "https://example.org".into(),
        device_id: 2,
        account_id: 1,
        access: "old".into(),
        refresh: Some("initial".into()),
        expires_at: 0,
    }
}
fn identity() -> Identity {
    Identity {
        device_id: 2,
        account_id: 1,
        username: "player".into(),
    }
}

#[test]
fn never_replays_after_unknown_rotation() {
    let vault = Fake::default();
    let mut r = record();
    assert!(
        authenticated(
            &vault,
            &mut r,
            |s| {
                assert_eq!(s, "initial");
                assert_eq!(*vault.0.borrow(), vec![None]);
                anyhow::bail!("timeout")
            },
            |_| unreachable!()
        )
        .is_err()
    );
    assert!(authenticated(&vault, &mut r, |_| unreachable!(), |_| unreachable!()).is_err());
}

#[test]
fn rotation_persists_before_identification() -> Result<()> {
    let vault = Fake::default();
    let mut r = record();
    authenticated(
        &vault,
        &mut r,
        |_| {
            Ok(Tokens {
                access_token: "fresh".into(),
                refresh_token: "next".into(),
                expires_in: 3600,
            })
        },
        |s| {
            assert_eq!(s, "fresh");
            assert_eq!(*vault.0.borrow(), vec![None, Some("next".into())]);
            Ok(identity())
        },
    )?;
    assert!(r.expires_at > now()?);
    Ok(())
}

#[test]
fn wrong_device_or_account_is_rejected() {
    let vault = Fake::default();
    let mut r = record();
    r.expires_at = u64::MAX;
    for other in [
        Identity {
            device_id: 3,
            ..identity()
        },
        Identity {
            account_id: 4,
            ..identity()
        },
    ] {
        assert!(authenticated(&vault, &mut r, |_| unreachable!(), |_| Ok(other)).is_err());
    }
    assert!(vault.0.borrow().is_empty());
}

#[test]
fn labels_cannot_inject_terminal_control_characters() {
    let id = Identity {
        username: "abc\n\x1b[31m\u{202e}".into(),
        ..identity()
    };
    assert_eq!(
        label(&id, "https://example.org"),
        "abc31m (#1 · 2) · https://example.org"
    );
}

#[test]
fn only_revoke_confirmed_device_when_saving_fails() {
    let tokens = || Tokens {
        access_token: "new-access".into(),
        refresh_token: "new-refresh".into(),
        expires_in: 3600,
    };
    assert!(
        persist_link(
            "https://example.org",
            3,
            tokens(),
            identity(),
            |_| unreachable!(),
            |_| unreachable!()
        )
        .is_err()
    );
    let mut revoked = false;
    assert!(
        persist_link(
            "https://example.org",
            2,
            tokens(),
            identity(),
            |_| anyhow::bail!("store offline"),
            |access| {
                assert_eq!(access, "new-access");
                revoked = true;
                Ok(())
            }
        )
        .is_err()
    );
    assert!(revoked);
}
