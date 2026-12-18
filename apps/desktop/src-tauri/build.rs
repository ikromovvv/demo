fn main() {
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "status",
            "choose_folder",
            "scan",
            "retry_failed",
            "pause",
            "resume",
            "revoke",
        ]),
    ))
    .expect("configure desktop capabilities");
}
