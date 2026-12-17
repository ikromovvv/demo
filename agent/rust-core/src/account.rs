pub mod sync;
use crate::account_text::Text;
use crate::credentials::{Record, Store, Vault};
use crate::device::{Client, Identity, Tokens};
use anyhow::{Context, Result, ensure};
use std::ffi::OsString;
use std::time::{SystemTime, UNIX_EPOCH};

pub enum Action<'a> {
    Link(&'a str),
    Who,
    Unlink,
    Forget,
}

pub fn action(args: &[OsString]) -> Option<Result<Action<'_>>> {
    Some(match args {
        [cmd, origin] if cmd == "link" => origin.to_str().context("origin").map(Action::Link),
        [cmd] if cmd == "whoami" => Ok(Action::Who),
        [cmd] if cmd == "unlink" => Ok(Action::Unlink),
        [cmd] if cmd == "forget-local" => Ok(Action::Forget),
        _ => return None,
    })
}

fn now() -> Result<u64> {
    Ok(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())
}

fn authenticated(
    vault: &impl Vault,
    record: &mut Record,
    refresh: impl FnOnce(&str) -> Result<Tokens>,
    identify: impl FnOnce(&str) -> Result<Identity>,
) -> Result<Identity> {
    let start = now()?;
    if record.expires_at <= start.saturating_add(30) {
        // Persist before sending. A lost response or process crash must never
        // cause the same refresh token to be replayed on restart.
        let secret = record.refresh.take().context("link again")?;
        vault.save(record)?;
        let rotated = refresh(&secret)?;
        record.access = rotated.access_token;
        record.refresh = Some(rotated.refresh_token);
        record.expires_at = start.checked_add(rotated.expires_in).context("expiry")?;
        vault.save(record)?;
    }
    let identity = identify(&record.access)?;
    ensure!(
        identity.device_id == record.device_id && identity.account_id == record.account_id,
        "device identity changed"
    );
    Ok(identity)
}

fn label(id: &Identity, origin: &str) -> String {
    let name: String = id
        .username
        .chars()
        .filter(|c| c.is_alphanumeric() || "-_.@+".contains(*c))
        .take(150)
        .collect();
    format!("{name} (#{} · {}) · {origin}", id.account_id, id.device_id)
}

fn persist_link(
    origin: &str,
    device_id: u64,
    tokens: Tokens,
    identity: Identity,
    save: impl FnOnce(&Record) -> Result<()>,
    unlink: impl FnOnce(&str) -> Result<()>,
) -> Result<String> {
    ensure!(identity.device_id == device_id, "wrong device");
    let record = Record {
        origin: origin.into(),
        device_id,
        account_id: identity.account_id,
        access: tokens.access_token,
        refresh: Some(tokens.refresh_token),
        expires_at: now()?.checked_add(tokens.expires_in).context("expiry")?,
    };
    if let Err(error) = save(&record) {
        let _ = unlink(&record.access);
        return Err(error);
    }
    Ok(label(&identity, origin))
}

pub fn run(action: Action<'_>, t: Text) -> Result<String> {
    let store = Store::open(&crate::default_state_directory()?)?;
    match action {
        Action::Forget => {
            store.clear()?;
            Ok(t.forgot.into())
        }
        Action::Link(origin) => {
            let client = Client::new(origin)?;
            ensure!(store.load()?.is_none(), "already linked");
            let (device_id, tokens) = client.link(|uri, code| {
                println!(
                    "{} {}\n{} {uri}\n{code}",
                    t.server,
                    client.origin(),
                    t.approve
                );
            })?;
            let identity = client.identify(&tokens.access_token)?;
            persist_link(
                client.origin(),
                device_id,
                tokens,
                identity,
                |record| store.save(record),
                |access| client.unlink(access),
            )
        }
        Action::Who | Action::Unlink => {
            let mut record = store.load()?.context("not linked")?;
            let client = Client::new(&record.origin)?;
            ensure!(client.origin() == record.origin, "invalid origin");
            let id = authenticated(
                &store,
                &mut record,
                |secret| client.refresh(secret),
                |access| client.identify(access),
            )?;
            if matches!(action, Action::Unlink) {
                client.unlink(&record.access)?;
                store.clear()?;
                Ok(t.unlinked.into())
            } else {
                Ok(label(&id, client.origin()))
            }
        }
    }
}

#[cfg(test)]
mod tests;
