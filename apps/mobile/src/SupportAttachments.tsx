import * as DocumentPicker from "expo-document-picker";
import { Directory, File, Paths } from "expo-file-system";
import { useEffect, useState } from "react";
import { Platform, Text, View } from "react-native";
import { getSupportAttachment, isSupportPickerCopy, validSupportSelection, type SupportAttachment, type SupportUpload } from "./supportFiles";
import { Button, s, useApp } from "./ui";

const strings = {
  en: {
    pick: "Choose attachments", clear: "Remove attachments", help: "Up to 3 PNG, JPEG, TXT, or LOG files, 2 MiB each.",
    pickError: "Could not select files.", download: "Save", saved: "File saved.", downloadError: "Could not save the file.",
  },
  uz: {
    pick: "Biriktirma tanlash", clear: "Biriktirmalarni olib tashlash", help: "3 tagacha PNG, JPEG, TXT yoki LOG fayl. Har biri 2 MiB gacha.",
    pickError: "Fayllarni tanlab boʻlmadi.", download: "Saqlash", saved: "Fayl saqlandi.", downloadError: "Faylni saqlab boʻlmadi.",
  },
  es: {
    pick: "Elegir archivos adjuntos", clear: "Quitar adjuntos", help: "Hasta 3 archivos PNG, JPEG, TXT o LOG de hasta 2 MiB cada uno.",
    pickError: "No se pudieron elegir los archivos.", download: "Guardar", saved: "Archivo guardado.", downloadError: "No se pudo guardar el archivo."
  },
  tr: {
    pick: "Ek dosya seçin", clear: "Ekleri kaldır", help: "En fazla 3 PNG, JPEG, TXT veya LOG dosyası. Dosya başına en fazla 2 MiB.",
    pickError: "Dosyalar seçilemedi.", download: "Kaydet", saved: "Dosya kaydedildi.", downloadError: "Dosya kaydedilemedi."
  },
  ru: {
    pick: "Выбрать вложения", clear: "Убрать вложения", help: "До 3 файлов PNG, JPEG, TXT или LOG. Размер каждого — до 2 МиБ.",
    pickError: "Не удалось выбрать файлы.", download: "Сохранить", saved: "Файл сохранён.", downloadError: "Не удалось сохранить файл.",
  },
  pt: {
    pick: "Selecionar anexos", clear: "Remover anexos", help: "Até 3 arquivos PNG, JPEG, TXT ou LOG, de até 2 MiB cada.",
    pickError: "Não foi possível selecionar os arquivos.", download: "Salvar", saved: "Arquivo salvo.", downloadError: "Não foi possível salvar o arquivo.",
  },
  de: {
    pick: "Anhänge auswählen", clear: "Anhänge entfernen", help: "Bis zu 3 Dateien im Format PNG, JPEG, TXT oder LOG mit jeweils bis zu 2 MiB.",
    pickError: "Die Dateien konnten nicht ausgewählt werden.", download: "Speichern", saved: "Datei gespeichert.", downloadError: "Die Datei konnte nicht gespeichert werden.",
  },
  fr: {
    pick: "Choisir des pièces jointes", clear: "Retirer les pièces jointes", help: "Jusqu’à 3 fichiers PNG, JPEG, TXT ou LOG de 2 Mio maximum chacun.",
    pickError: "Impossible de sélectionner les fichiers.", download: "Enregistrer", saved: "Fichier enregistré.", downloadError: "Impossible d’enregistrer le fichier.",
  },
};

function release(files: SupportUpload[]) {
  if (Platform.OS === "web") return;
  for (const { uri } of files) {
    try {
      if (!isSupportPickerCopy(uri, new Directory(Paths.cache, "DocumentPicker").uri)) continue;
      const file = new File(uri);
      if (file.exists) file.delete();
    } catch {
      // Cache cleanup is best effort. Never remove files outside the picker cache.
    }
  }
}

export function useSupportFiles() {
  const { lang } = useApp();
  const text = strings[lang];
  const [files, setFiles] = useState<SupportUpload[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => () => release(files), [files]);
  const clear = () => { setFiles([]); setError(""); };
  const pick = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await DocumentPicker.getDocumentAsync({
        multiple: true, type: ["image/png", "image/jpeg", "text/plain", "application/octet-stream"], copyToCacheDirectory: true,
      });
      if (!result.canceled) {
        if (validSupportSelection(result.assets)) {
          setFiles(result.assets.map((asset) => ({
            ...asset, ...(Platform.OS !== "web" ? { bytes: () => new File(asset.uri).bytes() } : {}),
          })));
        }
        else {
          release(result.assets);
          setError(text.help);
        }
      }
    } catch {
      setError(text.pickError);
    } finally {
      setBusy(false);
    }
  };
  return { files, clear, error, busy, pick };
}

export function SupportFilePicker({ selection, disabled }: { selection: ReturnType<typeof useSupportFiles>; disabled?: boolean }) {
  const { lang } = useApp();
  const text = strings[lang];
  return (
    <View style={{ gap: 6 }}>
      <Button quiet title={text.pick} disabled={disabled || selection.busy} onPress={selection.pick} />
      <Text style={s.muted}>{text.help}</Text>
      {selection.files.map((file) => <Text key={file.uri} style={s.text}>{file.name}</Text>)}
      {selection.files.length > 0 && <Button quiet title={text.clear} disabled={disabled || selection.busy} onPress={selection.clear} />}
      {selection.error ? <Text accessibilityLiveRegion="polite" style={s.muted}>{selection.error}</Text> : null}
    </View>
  );
}

export function SupportFiles({ id, files }: { id: number; files?: SupportAttachment[] }) {
  const { api, lang } = useApp();
  const text = strings[lang];
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  if (!files?.length) return null;
  const save = async (attachment: SupportAttachment) => {
    setBusy(true);
    setStatus("");
    try {
      const name = attachment.filename.replace(/[^\p{L}\p{N}_.-]/gu, "_");
      if (!/\.(png|jpe?g|txt|log)$/i.test(name)) throw new Error("Invalid filename.");
      if (Platform.OS === "web") {
        const data = await getSupportAttachment(api, id, attachment);
        const url = URL.createObjectURL(new Blob([data], { type: "application/octet-stream" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        const directory = await Directory.pickDirectoryAsync();
        const data = await getSupportAttachment(api, id, attachment);
        const file = directory.createFile(name, "application/octet-stream");
        try { file.write(data); } catch (e) { file.delete(); throw e; }
        setStatus(text.saved);
      }
    } catch {
      setStatus(text.downloadError);
    } finally {
      setBusy(false);
    }
  };
  return (
    <View style={{ gap: 6 }}>
      {files.map((file) => (
        <Button key={file.id} quiet disabled={busy} title={`${text.download} ${file.filename}`} onPress={() => void save(file)} />
      ))}
      {status ? <Text accessibilityLiveRegion="polite" style={s.muted}>{status}</Text> : null}
    </View>
  );
}
