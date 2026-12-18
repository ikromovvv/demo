#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

#[cfg(all(not(debug_assertions), not(feature = "custom-protocol")))]
compile_error!("Release builds must enable the custom-protocol feature to bundle the local UI.");

use std::sync::{
    Mutex,
    atomic::{AtomicBool, Ordering},
};

use demolens_core::local::{self, Action, Snapshot};
use tauri::{Manager, State, Url, WebviewWindow, WebviewWindowBuilder};

type Response = Result<Snapshot, &'static str>;
const FAILED: &str = "offline_queue_unavailable";
const BUSY: &str = "offline_queue_busy";
const CHANGED: &str = "offline_queue_changed";
const DEV_SERVER: bool = cfg!(all(debug_assertions, not(feature = "custom-protocol")));

#[derive(Default)]
struct Operations {
    generation: Mutex<u64>,
    scan_open: AtomicBool,
    picker_open: AtomicBool,
}

struct BusyGuard<'a>(&'a AtomicBool);

impl<'a> BusyGuard<'a> {
    fn acquire(active: &'a AtomicBool) -> Result<Self, &'static str> {
        active
            .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
            .map_err(|_| BUSY)?;
        Ok(Self(active))
    }
}

impl Drop for BusyGuard<'_> {
    fn drop(&mut self) {
        self.0.store(false, Ordering::Release);
    }
}

impl Operations {
    fn generation(&self) -> Result<u64, &'static str> {
        Ok(*self.generation.lock().map_err(|_| FAILED)?)
    }

    fn mutate(&self, expected: Option<u64>, apply: impl FnOnce() -> Response) -> Response {
        let mut generation = self.generation.lock().map_err(|_| FAILED)?;
        if expected.is_some_and(|expected| expected != *generation) {
            return Err(CHANGED);
        }
        *generation = generation.checked_add(1).ok_or(FAILED)?;
        apply()
    }

    fn finish_scan(&self, before: u64, snapshot: Snapshot) -> Response {
        let generation = self.generation.lock().map_err(|_| FAILED)?;
        if before != *generation {
            // A newer command changed the grant or queue state during this scan.
            return run(Action::Status);
        }
        Ok(snapshot)
    }
}

fn run(action: Action) -> Response {
    local::run(action).map_err(|_| FAILED)
}

async fn queue_action(window: WebviewWindow, action: Action) -> Response {
    tauri::async_runtime::spawn_blocking(move || {
        let operations = window.state::<Operations>();
        match action {
            Action::Status => run(action),
            Action::ScanIf(_) | Action::RetryFailedIf(_) => {
                let _guard = BusyGuard::acquire(&operations.scan_open)?;
                let before = operations.generation()?;
                let snapshot = run(action)?;
                operations.finish_scan(before, snapshot)
            }
            _ => operations.mutate(None, || run(action)),
        }
    })
    .await
    .map_err(|_| FAILED)?
}

#[tauri::command]
async fn status(window: WebviewWindow) -> Response {
    queue_action(window, Action::Status).await
}

#[tauri::command]
async fn scan(window: WebviewWindow, grant: String) -> Response {
    queue_action(window, Action::ScanIf(grant)).await
}

#[tauri::command]
async fn retry_failed(window: WebviewWindow, grant: String) -> Response {
    queue_action(window, Action::RetryFailedIf(grant)).await
}

#[tauri::command]
async fn pause(window: WebviewWindow, grant: String) -> Response {
    queue_action(window, Action::PauseIf(grant)).await
}

#[tauri::command]
async fn resume(window: WebviewWindow, grant: String) -> Response {
    queue_action(window, Action::ResumeIf(grant)).await
}

#[tauri::command]
async fn revoke(window: WebviewWindow, grant: String) -> Response {
    queue_action(window, Action::RevokeIf(grant)).await
}

#[tauri::command]
async fn choose_folder(window: WebviewWindow, operations: State<'_, Operations>) -> Response {
    let _guard = BusyGuard::acquire(&operations.picker_open)?;
    let before = operations.generation()?;
    let chosen = rfd::AsyncFileDialog::new()
        .set_parent(&window)
        .pick_folder()
        .await
        .map(|folder| folder.path().to_path_buf());
    tauri::async_runtime::spawn_blocking(move || {
        let Some(folder) = chosen else {
            let mut snapshot = run(Action::Status)?;
            snapshot.cancelled = true;
            return Ok(snapshot);
        };
        window
            .state::<Operations>()
            .mutate(Some(before), || run(Action::Allow(folder)))
    })
    .await
    .map_err(|_| FAILED)?
}

fn allow_navigation(url: &Url, development: bool) -> bool {
    if !url.username().is_empty()
        || url.password().is_some()
        || !matches!(url.path(), "/" | "/index.html")
    {
        return false;
    }
    match (url.scheme(), url.host_str(), url.port()) {
        ("http", Some("127.0.0.1"), Some(1420)) => development,
        ("tauri", Some("localhost"), None) => true,
        ("http" | "https", Some("tauri.localhost"), None) => true,
        _ => false,
    }
}

fn main() {
    tauri::Builder::default()
        .manage(Operations::default())
        .setup(|app| {
            let config = app
                .config()
                .app
                .windows
                .iter()
                .find(|window| window.label == "main")
                .ok_or("missing main window configuration")?;
            WebviewWindowBuilder::from_config(app, config)?
                .on_navigation(|url| allow_navigation(url, DEV_SERVER))
                .build()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            status,
            choose_folder,
            scan,
            retry_failed,
            pause,
            resume,
            revoke
        ])
        .run(tauri::generate_context!())
        .expect("run the DemoLens desktop window");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_local_application_documents_can_navigate() {
        for url in [
            "tauri://localhost/",
            "tauri://localhost/index.html",
            "http://tauri.localhost/",
        ] {
            assert!(allow_navigation(&Url::parse(url).unwrap(), false));
        }
        for url in [
            "https://example.org/",
            "http://tauri.localhost.example.org/",
            "http://user@tauri.localhost/",
            "http://tauri.localhost:8080/",
            "tauri://localhost/remote.html",
            "file:///index.html",
        ] {
            assert!(!allow_navigation(&Url::parse(url).unwrap(), true), "{url}");
        }
        let dev = Url::parse("http://127.0.0.1:1420/").unwrap();
        assert!(allow_navigation(&dev, true));
        assert!(!allow_navigation(&dev, false));
    }

    #[test]
    fn bundled_webview_does_not_allow_the_dev_server() {
        let dev = Url::parse("http://127.0.0.1:1420/").unwrap();
        #[cfg(all(debug_assertions, not(feature = "custom-protocol")))]
        assert!(allow_navigation(&dev, DEV_SERVER));
        #[cfg(any(not(debug_assertions), feature = "custom-protocol"))]
        assert!(!allow_navigation(&dev, DEV_SERVER));
    }

    #[test]
    fn busy_guard_blocks_a_second_scan_and_releases_on_drop() {
        let operations = Operations::default();
        let guard = BusyGuard::acquire(&operations.scan_open).unwrap();
        assert!(matches!(
            BusyGuard::acquire(&operations.scan_open),
            Err(BUSY)
        ));
        drop(guard);
        assert!(BusyGuard::acquire(&operations.scan_open).is_ok());
    }

    #[test]
    fn selection_cannot_cross_a_newer_mutation() {
        let operations = Operations::default();
        let before = operations.generation().unwrap();
        assert!(matches!(
            operations.mutate(None, || Err(FAILED)),
            Err(FAILED)
        ));
        assert!(matches!(
            operations.mutate(Some(before), || unreachable!()),
            Err(CHANGED)
        ));
    }
}
