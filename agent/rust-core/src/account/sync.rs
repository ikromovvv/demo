//! One explicit disclosure. Neither consent nor a pending request survives this command.
use super::{authenticated, label};
use crate::credentials::{Store, Vault};
use crate::device::Client;
use crate::parser_text::ParserText;
use anyhow::{Context, Result, ensure};
use demolens_core::queue::{Permission, Summary};
use std::io::{self, BufRead, IsTerminal, Read, Write};
use std::path::Path;
use std::process::ExitCode;

#[derive(PartialEq, Eq)]
struct Disclosure {
    origin: String,
    account: u64,
    device: u64,
    permission: Permission,
    summary: Summary,
}

fn confirmed(input: impl Read) -> Result<bool> {
    let mut line = String::new();
    io::BufReader::new(input.take(8)).read_line(&mut line)?;
    Ok(matches!(line.as_str(), "SEND\n" | "SEND\r\n"))
}

fn session<T>(
    state: &Path,
    f: impl FnOnce(Disclosure, &Client, &str, &str) -> Result<T>,
) -> Result<T> {
    let vault = Store::open(state)?;
    let mut record = vault.load()?.context("not linked")?;
    let client = Client::new(&record.origin)?;
    ensure!(client.origin() == record.origin, "invalid origin");
    let identity = authenticated(
        &vault,
        &mut record,
        |s| client.refresh(s),
        |s| client.identify(s),
    )?;
    let (permission, summary) = crate::open_queue(state)?.sync_candidate()?;
    let name = label(&identity, &record.origin);
    f(
        Disclosure {
            origin: record.origin,
            account: identity.account_id,
            device: identity.device_id,
            permission,
            summary,
        },
        &client,
        &record.access,
        &name,
    )
}

fn send(
    expected: &Disclosure,
    actual: &Disclosure,
    post: impl FnOnce(&Summary) -> Result<u64>,
) -> Result<u64> {
    ensure!(expected == actual, "selection changed");
    post(&actual.summary)
}

fn execute(t: [&str; 5], p: &ParserText) -> Result<String> {
    ensure!(
        io::stdin().is_terminal() && io::stdout().is_terminal(),
        "interactive terminal required"
    );
    let state = crate::default_state_directory()?;
    let (expected, preview) = session(&state, |choice, _, _, name| {
        let s = &choice.summary;
        let text = format!(
            "{name}\n{}\nSHA-256 {}\n{} {}\n{}\n{}",
            t[0],
            s.sha256,
            t[1],
            s.file_size,
            crate::summary_counts(
                &format!("v{} · parser {}", s.schema_version, s.parser_version),
                p,
                s
            ),
            t[2]
        );
        Ok((choice, text))
    })?;
    // The credential lock and database connection are released while the user decides.
    println!("{preview}");
    io::stdout().flush()?;
    if !confirmed(io::stdin().lock())? {
        return Ok(t[3].into());
    }

    session(&state, |choice, client, access, _| {
        let id = send(&expected, &choice, |s| client.sync_one(access, s))?;
        Ok(format!("{} #{id}", t[4]))
    })
}

pub fn run(lang: &str, p: &ParserText) -> ExitCode {
    let [title, bytes, confirm, cancel, ok, error] = match lang {
        "uz" => [
            "Shaxsiy xulosa · tekshirilmagan",
            "Bayt",
            "Faqat shu xulosani yuborish uchun SEND yozing. Demo yuborilmaydi. Qurilmani uzish xulosani o‘chirmaydi.",
            "Bekor qilindi.",
            "Xulosa saqlandi.",
            "Saqlash tasdiqlanmadi. Terminal, akkaunt, papka ruxsati va tayyor xulosani tekshiring.",
        ],
        "ru" => [
            "Личная сводка · не проверена",
            "Байт",
            "Введите SEND, чтобы отправить только эту сводку. Демо останется на ПК. Отключение устройства не удалит сводку.",
            "Отменено.",
            "Сводка сохранена.",
            "Сохранение не подтверждено. Проверьте терминал, аккаунт, доступ к папке и сводку.",
        ],
        "tr" => [
            "Özel özet · doğrulanmadı",
            "Bayt",
            "Yalnızca bu özeti göndermek için SEND yazın. Demo bilgisayarda kalır. Cihazı kaldırmak özeti silmez.",
            "İptal edildi.",
            "Özet kaydedildi.",
            "Kayıt doğrulanmadı. Terminali, hesabı, klasör iznini ve özeti kontrol edin.",
        ],
        "es" => [
            "Resumen privado · sin verificar",
            "Bytes",
            "Escribe SEND para enviar solo este resumen. La demo se queda en el PC. Desvincular el dispositivo no borra el resumen.",
            "Cancelado.",
            "Resumen guardado.",
            "No se confirmó el guardado. Revisa la terminal, la cuenta, el permiso de carpeta y el resumen.",
        ],
        "pt" => [
            "Resumo privado · não verificado",
            "Bytes",
            "Digite SEND para enviar apenas este resumo. A demo fica no PC. Desconectar o dispositivo não apaga o resumo.",
            "Cancelado.",
            "Resumo salvo.",
            "Gravação não confirmada. Verifique o terminal, a conta, a permissão da pasta e o resumo.",
        ],
        "fr" => [
            "Résumé privé · non vérifié",
            "Octets",
            "Tapez SEND pour envoyer uniquement ce résumé. La démo reste sur le PC. Dissocier l’appareil ne supprime pas le résumé.",
            "Annulé.",
            "Résumé enregistré.",
            "Enregistrement non confirmé. Vérifiez le terminal, le compte, les droits du dossier et le résumé.",
        ],
        "de" => [
            "Private Zusammenfassung · ungeprüft",
            "Bytes",
            "SEND eingeben, um nur diese Zusammenfassung zu senden. Die Demo bleibt auf dem PC. Das Trennen des Geräts löscht die Zusammenfassung nicht.",
            "Abgebrochen.",
            "Zusammenfassung gespeichert.",
            "Speicherung unbestätigt. Terminal, Konto, Ordnerzugriff und Zusammenfassung prüfen.",
        ],
        _ => [
            "Private summary · unverified",
            "Bytes",
            "Type SEND to send only this summary. The demo stays on your PC. Unlinking does not delete the summary.",
            "Cancelled.",
            "Summary saved.",
            "Save unconfirmed. Check the terminal, account, folder permission and completed summary.",
        ],
    };
    match execute([title, bytes, confirm, cancel, ok], p) {
        Ok(message) => {
            println!("{message}");
            ExitCode::SUCCESS
        }
        Err(_) => {
            eprintln!("{error}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use demolens_core::queue::Queue;

    #[test]
    fn exact_confirmation_requires_a_complete_line() -> Result<()> {
        for line in ["SEND\n", "SEND\r\n"] {
            assert!(confirmed(line.as_bytes())?);
        }
        for line in ["", "y\n", "send\n", "SEND", "SEND x\n", "\n", " SEND\n"] {
            assert!(!confirmed(line.as_bytes())?);
        }
        Ok(())
    }

    #[test]
    fn selection_cannot_follow_a_new_account_or_permission() -> Result<()> {
        let root = tempfile::tempdir()?;
        let folder = root.path().canonicalize()?.join("demos");
        std::fs::create_dir(&folder)?;
        let mut queue = Queue::open(&root.path().join("q.db"))?;
        queue.allow(&folder)?;
        let selection = |q: &Queue| -> Result<Disclosure> {
            Ok(Disclosure {
                origin: "https://example.org".into(),
                account: 3,
                device: 7,
                permission: q.permission()?,
                summary: Summary {
                    schema_version: "1".into(),
                    sha256: "a".repeat(64),
                    file_size: 1024,
                    parser_version: "1.0".into(),
                    rounds: 20,
                    highlights: 2,
                },
            })
        };
        let expected = selection(&queue)?;
        assert_eq!(send(&expected, &selection(&queue)?, |_| Ok(1))?, 1);
        for change in 0..5 {
            let mut changed = selection(&queue)?;
            match change {
                0 => changed.origin = "https://other.example.org".into(),
                1 => changed.account = 9,
                2 => changed.device = 10,
                3 => changed.summary.rounds += 1,
                _ => {
                    queue.pause()?;
                    queue.resume()?;
                    changed.permission = queue.permission()?;
                }
            }
            assert!(send(&expected, &changed, |_| unreachable!()).is_err());
        }
        Ok(())
    }
}
