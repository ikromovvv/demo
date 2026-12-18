use std::process::Command;

const CLIENT: &str = env!("CARGO_BIN_EXE_demolens-local");

#[test]
fn help_does_not_need_a_queue() {
    let result = Command::new(CLIENT).arg("--help").output().unwrap();
    assert!(result.status.success());
    let text = String::from_utf8(result.stdout).unwrap();
    assert!(text.contains("allow FOLDER"));
    assert!(text.contains("scan|retry-failed|status|pause|resume|revoke|parse-one PYTHON"));
    assert!(result.stderr.is_empty());
}

#[test]
fn rejected_arguments_do_not_echo_a_path() {
    let result = Command::new(CLIENT)
        .args(["--lang", "fr", "scan", "private match.dem"])
        .output()
        .unwrap();
    assert_eq!(result.status.code(), Some(2));
    assert!(result.stdout.is_empty());
    assert!(
        !String::from_utf8(result.stderr)
            .unwrap()
            .contains("private match")
    );
}

#[test]
fn parse_one_rejects_relative_python_without_echoing_it() {
    let result = Command::new(CLIENT)
        .args(["--lang", "fr", "parse-one", "private Python path"])
        .output()
        .unwrap();
    assert_eq!(result.status.code(), Some(2));
    assert!(result.stdout.is_empty());
    let text = String::from_utf8(result.stderr).unwrap();
    assert!(text.contains("chemin absolu"));
    assert!(!text.contains("private Python path"));
}

#[test]
fn credentials_are_never_accepted_as_cli_arguments() {
    for arg in ["whoami", "unlink", "forget-local"] {
        let output = Command::new(CLIENT)
            .args([arg, "private-token"])
            .output()
            .unwrap();
        assert_eq!(output.status.code(), Some(2));
        assert!(!String::from_utf8_lossy(&output.stderr).contains("private-token"));
    }
}

#[test]
fn sync_requires_an_interactive_terminal() {
    let output = Command::new(CLIENT)
        .args(["--lang", "uz", "sync-one"])
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&output.stderr).contains("Saqlash tasdiqlanmadi"));
    assert!(output.stdout.is_empty());
}
