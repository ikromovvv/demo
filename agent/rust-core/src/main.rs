mod account;
mod account_text;
mod credentials;
mod device;
use std::env;
use std::ffi::OsString;
#[cfg(test)]
use std::fs;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::Duration;

use anyhow::Result;
use demolens_core::local::{
    self, Action, LocalError, default_state_directory, open_queue, require_grant,
};
use demolens_core::queue::Summary;
#[cfg(test)]
use demolens_core::{local::private_subdirectory, queue::Queue, scratch};
use parser_text::{ParserText, parser_text};

mod handoff;
mod parser_text;

const HELP: &str = "demolens-local [--lang en|uz|ru|tr|es|pt|de|fr] <allow FOLDER|scan|retry-failed|status|pause|resume|revoke|parse-one PYTHON|link HTTPS_ORIGIN|whoami|unlink|forget-local|sync-one>";

struct Copy {
    ready: &'static str,
    revoked: &'static str,
    paused: &'static str,
    pending: &'static str,
    failed: &'static str,
    added: &'static str,
    error: &'static str,
    parser: ParserText,
}

fn copy(language: &str) -> Copy {
    let words = match language {
        "uz" => [
            "Ruxsat faol",
            "Ruxsat yo‘q",
            "To‘xtatilgan",
            "Navbatda",
            "Xatolar",
            "Navbatga qo‘shildi",
            "Amal bajarilmadi. Papka ruxsati va lokal saqlash joyini tekshiring.",
        ],
        "ru" => [
            "Доступ разрешён",
            "Нет доступа",
            "Приостановлено",
            "В очереди",
            "Ошибки",
            "Добавлено в очередь",
            "Операция не выполнена. Проверьте доступ к папке и локальное хранилище.",
        ],
        "tr" => [
            "Erişim açık",
            "Erişim yok",
            "Duraklatıldı",
            "Kuyrukta",
            "Başarısız",
            "Kuyruğa eklendi",
            "İşlem başarısız. Klasör iznini ve yerel depolamayı kontrol edin.",
        ],
        "es" => [
            "Acceso concedido",
            "Sin acceso",
            "En pausa",
            "En cola",
            "Fallidos",
            "Añadidos a la cola",
            "La operación falló. Revisa el permiso de la carpeta y el almacenamiento local.",
        ],
        "pt" => [
            "Acesso concedido",
            "Sem acesso",
            "Pausado",
            "Na fila",
            "Falhas",
            "Adicionados à fila",
            "A operação falhou. Verifique a permissão da pasta e o armazenamento local.",
        ],
        "de" => [
            "Zugriff erlaubt",
            "Kein Zugriff",
            "Pausiert",
            "In der Warteschlange",
            "Fehlgeschlagen",
            "Zur Warteschlange hinzugefügt",
            "Der Vorgang ist fehlgeschlagen. Prüfen Sie den Ordnerzugriff und den lokalen Speicher.",
        ],
        "fr" => [
            "Accès autorisé",
            "Aucun accès",
            "En pause",
            "En file d’attente",
            "Échecs",
            "Ajoutés à la file",
            "L’opération a échoué. Vérifiez l’accès au dossier et le stockage local.",
        ],
        _ => [
            "Access granted",
            "No access",
            "Paused",
            "Queued",
            "Failed",
            "Added to queue",
            "Operation failed. Check the folder permission and local storage.",
        ],
    };
    let [ready, revoked, paused, pending, failed, added, error] = words;
    Copy {
        ready,
        revoked,
        paused,
        pending,
        failed,
        added,
        error,
        parser: parser_text(language),
    }
}

#[derive(Debug)]
enum UserError {
    Local(LocalError),
    Parser(handoff::Failure),
}

impl std::fmt::Display for UserError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "{self:?}")
    }
}

impl std::error::Error for UserError {}

fn action_error(error: &UserError, language: &str, copy: &Copy) -> &'static str {
    let texts = match language {
        "uz" => [
            "Avval allow orqali papkani tanlang.",
            "Davom etish uchun resume buyrug‘ini bajaring.",
            "Boshqa papka uchun avval revoke buyrug‘ini bajaring.",
        ],
        "ru" => [
            "Сначала выберите папку командой allow.",
            "Для продолжения выполните resume.",
            "Перед выбором другой папки выполните revoke.",
        ],
        "tr" => [
            "Önce allow ile bir klasör seçin.",
            "Devam etmek için resume komutunu çalıştırın.",
            "Başka bir klasör seçmeden önce revoke komutunu çalıştırın.",
        ],
        "es" => [
            "Primero elige una carpeta con allow.",
            "Ejecuta resume para continuar.",
            "Ejecuta revoke antes de elegir otra carpeta.",
        ],
        "pt" => [
            "Primeiro, escolha uma pasta com allow.",
            "Execute resume para continuar.",
            "Execute revoke antes de escolher outra pasta.",
        ],
        "de" => [
            "Wählen Sie zuerst mit allow einen Ordner aus.",
            "Führen Sie resume aus, um fortzufahren.",
            "Führen Sie vor der Ordnerauswahl revoke aus.",
        ],
        "fr" => [
            "Choisissez d’abord un dossier avec allow.",
            "Exécutez resume pour continuer.",
            "Exécutez revoke avant de choisir un autre dossier.",
        ],
        _ => [
            "Choose a folder with allow first.",
            "Run resume to continue.",
            "Run revoke before choosing another folder.",
        ],
    };
    match error {
        UserError::Local(LocalError::MissingPermission) => texts[0],
        UserError::Local(LocalError::Paused) => texts[1],
        UserError::Local(LocalError::RevokeFirst) => texts[2],
        UserError::Parser(handoff::Failure::Busy) => copy.parser.busy,
        UserError::Parser(handoff::Failure::Runtime) => copy.parser.runtime,
        UserError::Parser(handoff::Failure::Processing) => copy.parser.processing,
    }
}

fn language(value: &str) -> &str {
    value
        .trim()
        .split(['-', '_', '.', '@'])
        .next()
        .unwrap_or("en")
}

enum Command {
    Help,
    Allow(PathBuf),
    Scan,
    RetryFailed,
    Status,
    Pause,
    Resume,
    Revoke,
    ParseOne(PathBuf),
}

fn parse(args: &[OsString]) -> Option<Command> {
    Some(match args {
        [] => Command::Help,
        [cmd] if cmd == "--help" || cmd == "-h" => Command::Help,
        [cmd, path] if cmd == "allow" => Command::Allow(path.into()),
        [cmd] if cmd == "scan" => Command::Scan,
        [cmd] if cmd == "retry-failed" => Command::RetryFailed,
        [cmd, python] if cmd == "parse-one" => Command::ParseOne(python.into()),
        [cmd] if cmd == "status" => Command::Status,
        [cmd] if cmd == "pause" => Command::Pause,
        [cmd] if cmd == "resume" => Command::Resume,
        [cmd] if cmd == "revoke" => Command::Revoke,
        _ => return None,
    })
}

fn summary_counts(title: &str, text: &ParserText, summary: &Summary) -> String {
    format!(
        "{title}\n{} {}\n{} {}",
        text.rounds, summary.rounds, text.highlights, summary.highlights
    )
}

fn local_error(error: anyhow::Error) -> anyhow::Error {
    match error.downcast::<LocalError>() {
        Ok(error) => UserError::Local(error).into(),
        Err(error) => error,
    }
}

fn execute(command: Command, state: &Path, copy: &Copy) -> Result<String> {
    let show_summary = matches!(command, Command::Status);
    let action = match command {
        Command::Help => return Ok(HELP.to_owned()),
        Command::Allow(folder) => Action::Allow(folder),
        Command::Scan => Action::Scan,
        Command::RetryFailed => Action::RetryFailed,
        Command::Status => Action::Status,
        Command::Pause => Action::Pause,
        Command::Resume => Action::Resume,
        Command::Revoke => Action::Revoke,
        Command::ParseOne(python) => {
            if !python.is_absolute() {
                return Err(UserError::Parser(handoff::Failure::Runtime).into());
            }
            let mut queue = open_queue(state)?;
            require_grant(&queue.status()?).map_err(local_error)?;
            let result = handoff::parse_one(&mut queue, state, &python, Duration::from_secs(300))
                .map_err(UserError::Parser)?;
            return Ok(match result {
                Some(summary) => summary_counts(copy.parser.parsed, &copy.parser, &summary),
                None => copy.parser.empty.to_owned(),
            });
        }
    };
    let snapshot = local::run_in(action, state).map_err(local_error)?;
    if let Some(added) = snapshot.added {
        return Ok(format!("{} {added}", copy.added));
    }
    let access = if !snapshot.granted {
        copy.revoked
    } else if snapshot.paused {
        copy.paused
    } else {
        copy.ready
    };
    let mut output = format!(
        "{}\n{} {}\n{} {}",
        access, copy.pending, snapshot.pending, copy.failed, snapshot.failed
    );
    if show_summary && let Some(summary) = snapshot.latest {
        output.push_str(&format!(
            "\n{}\n{} {}\n{} {}",
            copy.parser.latest,
            copy.parser.rounds,
            summary.rounds,
            copy.parser.highlights,
            summary.highlights
        ));
    }
    Ok(output)
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let (explicit, args) = match args.as_slice() {
        [flag, code, remaining @ ..] if flag == "--lang" => (code.to_str(), remaining),
        args => (None, args),
    };
    let locale = explicit
        .map(str::to_owned)
        .or_else(|| env::var("DEMOLENS_LANG").ok())
        .or_else(sys_locale::get_locale)
        .unwrap_or_default()
        .to_ascii_lowercase();
    let lang = language(&locale);
    let words = copy(lang);
    if matches!(args,[command] if command=="sync-one") {
        return account::sync::run(lang, &words.parser);
    }
    if let Some(action) = account::action(args) {
        let text = account_text::words(lang);
        return match action.and_then(|a| account::run(a, text)) {
            Ok(message) => {
                println!("{message}");
                ExitCode::SUCCESS
            }
            Err(_) => {
                eprintln!("{}", text.error);
                ExitCode::FAILURE
            }
        };
    }
    match parse(args) {
        Some(Command::Help) => println!("{HELP}\n{}", words.parser.help),
        Some(Command::ParseOne(python)) if !python.is_absolute() => {
            eprintln!("{}", words.parser.runtime);
            return ExitCode::from(2);
        }
        Some(command) => {
            if matches!(&command, Command::ParseOne(_)) && handoff::install_interrupt().is_err() {
                eprintln!("{}", words.parser.processing);
                return ExitCode::FAILURE;
            }
            match default_state_directory().and_then(|state| execute(command, &state, &words)) {
                Ok(status) => println!("{status}"),
                Err(error) => {
                    let message = error
                        .downcast_ref::<UserError>()
                        .map(|error| action_error(error, lang, &words))
                        .unwrap_or(words.error);
                    eprintln!("{message}");
                    return ExitCode::FAILURE;
                }
            }
        }
        None => {
            eprintln!("{HELP}\n{}", words.parser.help);
            return ExitCode::from(2);
        }
    }
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, SystemTime};

    #[test]
    #[ignore = "requires the pinned public CS2 demo and an installed DemoLens Python parser"]
    fn native_real_replay_acceptance() -> Result<()> {
        use anyhow::Context;
        use sha2::{Digest, Sha256};
        use std::io::{self, Read};

        const FIXTURE_SHA: &str =
            "84a1a4191302bdd2a3bbb5a727842093744b1fb1a228aeec630369e44b622cb2";

        fn digest(path: &Path) -> Result<String> {
            let mut file = fs::File::open(path)?;
            let mut digest = Sha256::new();
            let mut buffer = [0; 64 * 1024];
            loop {
                let read = file.read(&mut buffer)?;
                if read == 0 {
                    break;
                }
                digest.update(&buffer[..read]);
            }
            Ok(hex::encode(digest.finalize()))
        }

        let fixture = PathBuf::from(
            env::var_os("DEMOLENS_NATIVE_REAL_DEMO")
                .context("Set DEMOLENS_NATIVE_REAL_DEMO to the pinned public replay")?,
        );
        let python = PathBuf::from(
            env::var_os("DEMOLENS_NATIVE_REAL_PYTHON")
                .context("Set DEMOLENS_NATIVE_REAL_PYTHON to the parser interpreter")?,
        );
        assert!(
            python.is_absolute() && python.is_file(),
            "Expected an absolute Python executable"
        );
        assert_eq!(
            digest(&fixture)?,
            FIXTURE_SHA,
            "Unexpected public replay fixture"
        );
        let size = fixture.metadata()?.len();

        let temp = tempfile::tempdir()?;
        let root = temp.path().canonicalize()?;
        let state = root.join("state");
        private_subdirectory(&state)?;
        let approved = root.join("approved");
        fs::create_dir(&approved)?;
        let copies = [approved.join("fixture.dem"), approved.join("duplicate.dem")];
        for path in &copies {
            let mut destination = fs::File::create_new(path)?;
            assert_eq!(
                io::copy(&mut fs::File::open(&fixture)?, &mut destination)?,
                size
            );
            destination.set_modified(SystemTime::now() - Duration::from_secs(10))?;
        }

        let words = copy("en");
        let run = |command| execute(command, &state, &words);
        assert!(run(Command::Allow(approved))?.starts_with(words.ready));
        assert_eq!(run(Command::Scan)?, "Added to queue 1");
        assert_eq!(run(Command::Scan)?, "Added to queue 0");
        assert!(run(Command::Pause)?.starts_with(words.paused));
        assert!(matches!(
            run(Command::Scan).unwrap_err().downcast_ref(),
            Some(UserError::Local(LocalError::Paused))
        ));
        assert!(matches!(
            run(Command::ParseOne(python.clone()))
                .unwrap_err()
                .downcast_ref(),
            Some(UserError::Local(LocalError::Paused))
        ));
        assert!(run(Command::Status)?.contains("Queued 1"));
        assert!(run(Command::Resume)?.starts_with(words.ready));

        let parsed = run(Command::ParseOne(python.clone()))?;
        assert!(parsed.starts_with(words.parser.parsed));
        assert!(parsed.contains("Rounds 9\nHighlights 28"));
        assert!(run(Command::Status)?.contains("Latest analysis\nRounds 9\nHighlights 28"));
        {
            let queue = open_queue(&state)?;
            let summary = queue
                .latest_summary()?
                .context("Missing persisted analysis")?;
            assert_eq!(
                (summary.sha256.as_str(), summary.file_size),
                (FIXTURE_SHA, size)
            );
            assert_eq!(queue.status()?.progress.done, 1);
        }
        assert_eq!(run(Command::Scan)?, "Added to queue 0");
        assert_eq!(run(Command::ParseOne(python))?, words.parser.empty);

        assert!(run(Command::Revoke)?.starts_with(words.revoked));
        assert!(!run(Command::Status)?.contains(words.parser.latest));
        assert!(matches!(
            run(Command::Scan).unwrap_err().downcast_ref(),
            Some(UserError::Local(LocalError::MissingPermission))
        ));
        for path in copies.iter().chain(std::iter::once(&fixture)) {
            assert_eq!(
                digest(path)?,
                FIXTURE_SHA,
                "Replay bytes changed during the local lifecycle"
            );
        }
        Ok(())
    }

    #[test]
    fn parse_one_checks_local_consent_and_status_renders_only_summary_counts() -> Result<()> {
        use demolens_core::discovery::Demo;

        let temp = tempfile::tempdir()?;
        let root = temp.path().canonicalize()?;
        let state = root.join("state");
        private_subdirectory(&state)?;
        let chosen = root.join("chosen");
        fs::create_dir(&chosen)?;
        let words = copy("en");
        let python = root.join("missing-python.exe");
        let parse = || execute(Command::ParseOne(python.clone()), &state, &words);
        assert!(matches!(
            parse().unwrap_err().downcast_ref(),
            Some(UserError::Local(LocalError::MissingPermission))
        ));
        execute(Command::Allow(chosen.clone()), &state, &words)?;
        execute(Command::Pause, &state, &words)?;
        assert!(matches!(
            parse().unwrap_err().downcast_ref(),
            Some(UserError::Local(LocalError::Paused))
        ));
        execute(Command::Resume, &state, &words)?;

        let mut queue = Queue::open(&state.join("queue.sqlite3"))?;
        let permission = queue.permission()?;
        let sha256 = "a".repeat(64);
        queue.enqueue(
            &permission,
            &Demo {
                path: chosen.join("private demo.dem"),
                sha256: sha256.clone(),
                size: 100,
            },
        )?;
        assert!(matches!(
            parse().unwrap_err().downcast_ref(),
            Some(UserError::Parser(handoff::Failure::Runtime))
        ));
        let lease = queue
            .claim(1)?
            .expect("runtime failure preserves the queued demo");
        assert_eq!(lease.attempt, 1);
        let summary = Summary {
            schema_version: "1".into(),
            parser_version: "0.1.1".into(),
            sha256: sha256.clone(),
            file_size: lease.size,
            rounds: 14,
            highlights: 3,
        };
        assert!(queue.complete_with_summary(&lease, 1, &summary)?);
        let status = execute(Command::Status, &state, &words)?;
        assert!(status.contains("Latest analysis\nRounds 14\nHighlights 3"));
        assert!(!status.contains(&sha256));
        assert!(!status.contains("private demo"));
        execute(Command::Revoke, &state, &words)?;
        assert!(!execute(Command::Status, &state, &words)?.contains("Latest analysis"));
        Ok(())
    }

    #[test]
    fn a_replacement_folder_requires_a_new_grant() -> Result<()> {
        let temp = tempfile::tempdir()?;
        let root = temp.path().canonicalize()?;
        let state = root.join("state");
        private_subdirectory(&state)?;
        let chosen = root.join("chosen");
        fs::create_dir(&chosen)?;
        let words = copy("en");
        execute(Command::Allow(chosen.clone()), &state, &words)?;
        fs::rename(&chosen, root.join("moved"))?;
        fs::create_dir(&chosen)?;
        assert!(execute(Command::Scan, &state, &words).is_err());
        assert!(execute(Command::Allow(chosen.clone()), &state, &words).is_err());
        execute(Command::Revoke, &state, &words)?;
        execute(Command::Allow(chosen), &state, &words)?;
        assert_eq!(execute(Command::Scan, &state, &words)?, "Added to queue 0");
        Ok(())
    }

    #[test]
    fn offline_lifecycle_redacts_paths_and_keeps_queue_between_invocations() -> Result<()> {
        let root = tempfile::tempdir()?;
        let root = root.path().canonicalize()?;
        let state = root.join("state");
        private_subdirectory(&state)?;
        let first = root.join("first folder");
        let second = root.join("second folder");
        fs::create_dir(&first)?;
        fs::create_dir(&second)?;
        let file_path = first.join("private match name.dem");
        fs::write(&file_path, b"PBDEMS2\x00fake demo payload")?;
        fs::OpenOptions::new()
            .write(true)
            .open(file_path)?
            .set_modified(SystemTime::now() - Duration::from_secs(10))?;
        let words = copy("ru");

        assert!(execute(Command::Allow(root.clone()), &state, &words).is_err());
        let scan_error = execute(Command::Scan, &state, &words).unwrap_err();
        assert!(matches!(
            scan_error.downcast_ref(),
            Some(UserError::Local(LocalError::MissingPermission))
        ));
        let allowed = execute(Command::Allow(first.clone()), &state, &words)?;
        assert!(allowed.starts_with(words.ready));
        assert!(!allowed.contains("first folder"));
        let allow_error = execute(Command::Allow(second.clone()), &state, &words).unwrap_err();
        assert!(matches!(
            allow_error.downcast_ref(),
            Some(UserError::Local(LocalError::RevokeFirst))
        ));
        assert_eq!(
            execute(Command::Scan, &state, &words)?,
            format!("{} 1", words.added)
        );
        assert_eq!(
            execute(Command::Scan, &state, &words)?,
            format!("{} 0", words.added)
        );
        let abandoned = scratch::create(&state)?;
        let snapshot = abandoned.path().join("input.dem");
        fs::write(&snapshot, b"synthetic copy")?;
        std::mem::forget(abandoned);
        execute(Command::Scan, &state, &words)?;
        assert!(!snapshot.exists());
        let paused = execute(Command::Pause, &state, &words)?;
        assert!(paused.starts_with(words.paused));
        assert!(paused.contains(&format!("{} 1", words.pending)));
        let scan_error = execute(Command::Scan, &state, &words).unwrap_err();
        assert!(matches!(
            scan_error.downcast_ref(),
            Some(UserError::Local(LocalError::Paused))
        ));
        assert!(execute(Command::Resume, &state, &words)?.starts_with(words.ready));
        let revoked = execute(Command::Revoke, &state, &words)?;
        assert!(revoked.starts_with(words.revoked));
        assert!(revoked.contains(&format!("{} 0", words.pending)));
        assert!(execute(Command::Scan, &state, &words).is_err());
        assert!(execute(Command::Allow(second), &state, &words)?.starts_with(words.ready));
        Ok(())
    }
}
