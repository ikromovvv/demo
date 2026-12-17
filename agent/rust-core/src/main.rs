mod account;
mod account_text;
mod credentials;
mod device;
use std::env;
use std::ffi::OsString;
use std::fs::{self, DirBuilder};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::Duration;

use anyhow::{Result, bail};
use demolens_core::discovery::{approved_folder, scan_granted};
use demolens_core::queue::{Queue, Status, Summary};
use parser_text::{ParserText, parser_text};

mod handoff;
mod parser_text;
mod scratch;

const HELP: &str = "demolens-local [--lang en|uz|ru|tr|es|pt|de|fr] <allow FOLDER|scan|status|pause|resume|revoke|parse-one PYTHON|link HTTPS_ORIGIN|whoami|unlink|forget-local|sync-one>";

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
    MissingPermission,
    Paused,
    RevokeFirst,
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
        UserError::MissingPermission => texts[0],
        UserError::Paused => texts[1],
        UserError::RevokeFirst => texts[2],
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
        [cmd, python] if cmd == "parse-one" => Command::ParseOne(python.into()),
        [cmd] if cmd == "status" => Command::Status,
        [cmd] if cmd == "pause" => Command::Pause,
        [cmd] if cmd == "resume" => Command::Resume,
        [cmd] if cmd == "revoke" => Command::Revoke,
        _ => return None,
    })
}

fn private_subdirectory(path: &Path) -> Result<()> {
    #[cfg(unix)]
    let created = {
        use std::os::unix::fs::DirBuilderExt;
        DirBuilder::new().mode(0o700).create(path)
    };
    #[cfg(not(unix))]
    let created = DirBuilder::new().create(path);
    match created {
        Ok(()) => {}
        Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => {}
        Err(error) => return Err(error.into()),
    }
    let metadata = fs::symlink_metadata(path)?;
    if !metadata.is_dir() || metadata.file_type().is_symlink() {
        bail!("invalid state directory");
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if metadata.file_attributes() & 0x400 != 0 {
            bail!("redirected state directory");
        }
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if metadata.mode() & 0o077 != 0 || metadata.uid() != unsafe { libc::geteuid() } {
            bail!("state directory must be private");
        }
    }
    Ok(())
}

fn default_state_directory() -> Result<PathBuf> {
    let base =
        dirs::data_local_dir().ok_or_else(|| anyhow::anyhow!("missing user data directory"))?;
    fs::create_dir_all(&base)?;
    let root = base.join("DemoLens");
    private_subdirectory(&root)?;
    let state = root.join("LocalQueue");
    private_subdirectory(&state)?;
    Ok(state.canonicalize()?)
}

fn overlaps(left: &Path, right: &Path) -> bool {
    // Both paths are canonical. Windows folders can be addressed with case variants.
    #[cfg(windows)]
    let left_lower = PathBuf::from(left.to_string_lossy().to_lowercase());
    #[cfg(windows)]
    let right_lower = PathBuf::from(right.to_string_lossy().to_lowercase());
    #[cfg(windows)]
    let (left, right) = (left_lower.as_path(), right_lower.as_path());
    left.starts_with(right) || right.starts_with(left)
}

fn require_grant(status: &Status) -> Result<()> {
    if status.folder.is_none() {
        return Err(UserError::MissingPermission.into());
    }
    if status.paused {
        return Err(UserError::Paused.into());
    }
    Ok(())
}

fn summary_counts(title: &str, text: &ParserText, summary: &Summary) -> String {
    format!(
        "{title}\n{} {}\n{} {}",
        text.rounds, summary.rounds, text.highlights, summary.highlights
    )
}

fn open_queue(state: &Path) -> Result<Queue> {
    let database = state.join("queue.sqlite3");
    match fs::symlink_metadata(&database) {
        Ok(metadata) if !metadata.file_type().is_file() => bail!("invalid queue database"),
        Err(error) if error.kind() != std::io::ErrorKind::NotFound => return Err(error.into()),
        _ => {}
    }
    Queue::open(&database)
}

fn execute(command: Command, state: &Path, copy: &Copy) -> Result<String> {
    if matches!(&command, Command::ParseOne(python) if !python.is_absolute()) {
        return Err(UserError::Parser(handoff::Failure::Runtime).into());
    }
    let show_summary = matches!(&command, Command::Status);
    let mut queue = open_queue(state)?;
    match command {
        Command::Help => return Ok(HELP.to_owned()),
        Command::Allow(folder) => {
            let folder = approved_folder(&folder)?;
            let resolved = folder.canonicalize()?;
            if overlaps(&resolved, state) {
                bail!("discovery folder overlaps queue storage");
            }
            if queue
                .status()?
                .folder
                .is_some_and(|previous| previous != folder)
            {
                return Err(UserError::RevokeFirst.into());
            }
            queue.allow(&folder)?;
        }
        Command::Pause => queue.pause()?,
        Command::Resume => queue.resume()?,
        Command::Revoke => queue.revoke()?,
        Command::Scan => {
            handoff::recover_idle(state)?;
            require_grant(&queue.status()?)?;
            let permission = queue.permission()?;
            let mut added = 0_u64;
            scan_granted(&permission.folder, &permission.folder_id, |demo| {
                added += u64::from(queue.enqueue(&permission, &demo)?);
                Ok(())
            })?;
            return Ok(format!("{} {}", copy.added, added));
        }
        Command::ParseOne(python) => {
            require_grant(&queue.status()?)?;
            let result = handoff::parse_one(&mut queue, state, &python, Duration::from_secs(300))
                .map_err(UserError::Parser)?;
            return Ok(match result {
                Some(summary) => summary_counts(copy.parser.parsed, &copy.parser, &summary),
                None => copy.parser.empty.to_owned(),
            });
        }
        Command::Status => {}
    }
    handoff::recover_idle(state)?;
    let status = queue.status()?;
    let access = if status.folder.is_none() {
        copy.revoked
    } else if status.paused {
        copy.paused
    } else {
        copy.ready
    };
    let mut output = format!(
        "{}\n{} {}\n{} {}",
        access, copy.pending, status.pending, copy.failed, status.failed
    );
    if show_summary && let Some(summary) = queue.latest_summary()? {
        output.push('\n');
        output.push_str(&summary_counts(copy.parser.latest, &copy.parser, &summary));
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
            Some(UserError::MissingPermission)
        ));
        execute(Command::Allow(chosen.clone()), &state, &words)?;
        execute(Command::Pause, &state, &words)?;
        assert!(matches!(
            parse().unwrap_err().downcast_ref(),
            Some(UserError::Paused)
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
            Some(UserError::MissingPermission)
        ));
        let allowed = execute(Command::Allow(first.clone()), &state, &words)?;
        assert!(allowed.starts_with(words.ready));
        assert!(!allowed.contains("first folder"));
        let allow_error = execute(Command::Allow(second.clone()), &state, &words).unwrap_err();
        assert!(matches!(
            allow_error.downcast_ref(),
            Some(UserError::RevokeFirst)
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
        assert!(matches!(scan_error.downcast_ref(), Some(UserError::Paused)));
        assert!(execute(Command::Resume, &state, &words)?.starts_with(words.ready));
        let revoked = execute(Command::Revoke, &state, &words)?;
        assert!(revoked.starts_with(words.revoked));
        assert!(revoked.contains(&format!("{} 0", words.pending)));
        assert!(execute(Command::Scan, &state, &words).is_err());
        assert!(execute(Command::Allow(second), &state, &words)?.starts_with(words.ready));
        Ok(())
    }
}
