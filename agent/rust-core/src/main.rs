use std::env;
use std::ffi::OsString;
use std::fs::{self, DirBuilder};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use anyhow::{Result, bail};
use demolens_core::discovery::{approved_folder, scan_granted};
use demolens_core::queue::Queue;

const HELP: &str = "demolens-local [--lang en|uz|ru|tr|es|pt|de|fr] <allow FOLDER|scan|status|pause|resume|revoke>";

struct Copy {
    ready: &'static str,
    revoked: &'static str,
    paused: &'static str,
    pending: &'static str,
    failed: &'static str,
    added: &'static str,
    error: &'static str,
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
    }
}

#[derive(Debug)]
enum UserError {
    MissingPermission,
    Paused,
    RevokeFirst,
}

impl std::fmt::Display for UserError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "{self:?}")
    }
}

impl std::error::Error for UserError {}

fn action_error(error: &UserError, language: &str) -> &'static str {
    let texts = match language {
        "uz" => [
            "Avval allow orqali papkani tanlang.",
            "Skanerdan oldin resume buyrug‘ini bajaring.",
            "Boshqa papka uchun avval revoke buyrug‘ini bajaring.",
        ],
        "ru" => [
            "Сначала выберите папку командой allow.",
            "Перед сканированием выполните resume.",
            "Перед выбором другой папки выполните revoke.",
        ],
        "tr" => [
            "Önce allow ile bir klasör seçin.",
            "Taramadan önce resume komutunu çalıştırın.",
            "Başka bir klasör seçmeden önce revoke komutunu çalıştırın.",
        ],
        "es" => [
            "Primero elige una carpeta con allow.",
            "Ejecuta resume antes de escanear.",
            "Ejecuta revoke antes de elegir otra carpeta.",
        ],
        "pt" => [
            "Primeiro, escolha uma pasta com allow.",
            "Execute resume antes de verificar.",
            "Execute revoke antes de escolher outra pasta.",
        ],
        "de" => [
            "Wählen Sie zuerst mit allow einen Ordner aus.",
            "Führen Sie vor dem Scan resume aus.",
            "Führen Sie vor der Ordnerauswahl revoke aus.",
        ],
        "fr" => [
            "Choisissez d’abord un dossier avec allow.",
            "Exécutez resume avant l’analyse.",
            "Exécutez revoke avant de choisir un autre dossier.",
        ],
        _ => [
            "Choose a folder with allow first.",
            "Run resume before scanning.",
            "Run revoke before choosing another folder.",
        ],
    };
    match error {
        UserError::MissingPermission => texts[0],
        UserError::Paused => texts[1],
        UserError::RevokeFirst => texts[2],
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
}

fn parse(args: &[OsString]) -> Option<Command> {
    Some(match args {
        [] => Command::Help,
        [cmd] if cmd == "--help" || cmd == "-h" => Command::Help,
        [cmd, path] if cmd == "allow" => Command::Allow(path.into()),
        [cmd] if cmd == "scan" => Command::Scan,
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

fn execute(command: Command, state: &Path, copy: &Copy) -> Result<String> {
    let database = state.join("queue.sqlite3");
    match fs::symlink_metadata(&database) {
        Ok(metadata) if !metadata.file_type().is_file() => bail!("invalid queue database"),
        Err(error) if error.kind() != std::io::ErrorKind::NotFound => return Err(error.into()),
        _ => {}
    }
    let mut queue = Queue::open(&database)?;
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
            let status = queue.status()?;
            if status.folder.is_none() {
                return Err(UserError::MissingPermission.into());
            }
            if status.paused {
                return Err(UserError::Paused.into());
            }
            let permission = queue.permission()?;
            let mut added = 0_u64;
            scan_granted(&permission.folder, &permission.folder_id, |demo| {
                added += u64::from(queue.enqueue(&permission, &demo)?);
                Ok(())
            })?;
            return Ok(format!("{} {}", copy.added, added));
        }
        Command::Status => {}
    }
    let status = queue.status()?;
    let access = if status.folder.is_none() {
        copy.revoked
    } else if status.paused {
        copy.paused
    } else {
        copy.ready
    };
    Ok(format!(
        "{}\n{} {}\n{} {}",
        access, copy.pending, status.pending, copy.failed, status.failed
    ))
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
    match parse(args) {
        Some(Command::Help) => println!("{HELP}"),
        Some(command) => {
            match default_state_directory().and_then(|state| execute(command, &state, &words)) {
                Ok(status) => println!("{status}"),
                Err(error) => {
                    let message = error
                        .downcast_ref::<UserError>()
                        .map(|error| action_error(error, lang))
                        .unwrap_or(words.error);
                    eprintln!("{message}");
                    return ExitCode::FAILURE;
                }
            }
        }
        None => {
            eprintln!("{HELP}");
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
