"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import { downloadTicketFile, type TicketAttachment } from "@/lib/support-files";

const strings = {
  en: {
    label: "Attachments",
    help: "Up to 3 PNG, JPEG, TXT, or LOG files, 2 MiB each.",
    download: "Download",
    error: "Could not download the file.",
  },
  uz: {
    label: "Biriktirmalar",
    help: "3 tagacha PNG, JPEG, TXT yoki LOG fayl. Har biri 2 MiB gacha.",
    download: "Yuklab olish",
    error: "Faylni yuklab olib boʻlmadi.",
  },
  ru: {
    label: "Вложения",
    help: "До 3 файлов PNG, JPEG, TXT или LOG. Максимум 2 МиБ на файл.",
    download: "Скачать",
    error: "Не удалось скачать файл.",
  },
  tr: {
    label: "Ekler",
    help: "En fazla 3 PNG, JPEG, TXT veya LOG dosyası ekleyebilirsiniz. Her dosya en fazla 2 MiB olabilir.",
    download: "İndir",
    error: "Dosya indirilemedi.",
  },
  es: {
    label: "Archivos adjuntos",
    help: "Adjunta hasta 3 archivos PNG, JPEG, TXT o LOG. El límite es de 2 MiB por archivo.",
    download: "Descargar",
    error: "No se pudo descargar el archivo.",
  },
  pt: {
    label: "Anexos",
    help: "Anexe até 3 arquivos PNG, JPEG, TXT ou LOG. O limite é de 2 MiB por arquivo.",
    download: "Baixar",
    error: "Não foi possível baixar o arquivo.",
  },
  de: {
    label: "Anhänge",
    help: "Hänge bis zu 3 PNG-, JPEG-, TXT- oder LOG-Dateien an. Maximal 2 MiB pro Datei.",
    download: "Herunterladen",
    error: "Die Datei konnte nicht heruntergeladen werden.",
  },
  fr: {
    label: "Pièces jointes",
    help: "Joignez jusqu’à 3 fichiers PNG, JPEG, TXT ou LOG. Maximum 2 Mio par fichier.",
    download: "Télécharger",
    error: "Impossible de télécharger le fichier.",
  },
};

export function SupportFilePicker({ disabled }: { disabled?: boolean }) {
  const { lang } = useI18n();
  const text = strings[lang];
  return (
    <label className="block space-y-1 text-sm">
      <span className="block">{text.label}</span>
      <input className="block w-full text-xs" name="attachments" type="file" multiple disabled={disabled}
        accept=".png,.jpg,.jpeg,.txt,.log" />
      <span className="block text-xs text-muted">{text.help}</span>
    </label>
  );
}

export function SupportFiles({ files, ticketId, staff }: { files?: TicketAttachment[]; ticketId: number; staff?: boolean }) {
  const { lang } = useI18n();
  const text = strings[lang];
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!files?.length) return null;
  const download = async (file: TicketAttachment) => {
    setBusy(true);
    setFailed(false);
    try {
      await downloadTicketFile(ticketId, file, staff);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-2">
      <ul className="space-y-1" aria-label={text.label}>
        {files.map((file) => (
          <li key={file.id}>
            <button type="button" disabled={busy} onClick={() => void download(file)}
              aria-label={`${text.download} ${file.filename}`} className="break-all text-left text-primary hover:underline">
              {file.filename}
            </button>
          </li>
        ))}
      </ul>
      {failed && <p role="alert" className="text-xs text-error">{text.error}</p>}
    </div>
  );
}
