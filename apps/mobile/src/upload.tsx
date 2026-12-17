/* Send a .dem from the phone to the server and wait for the analysis. */
import * as DocumentPicker from "expo-document-picker";
import { File, UploadType } from "expo-file-system";
import { Upload } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Platform, Text, View } from "react-native";
import { uploadDemoForSession, type UploadStatus } from "./uploadFlow";
import { Button, s, useApp } from "./ui";

export function UploadDemo({ done }: { done: () => void }) {
  const { api, t } = useApp();
  const [status, setStatus] = useState<UploadStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  useEffect(() => () => running.current?.abort(), []);
  if (Platform.OS === "web") return null; // the website has its own drop zone
  const pick = async () => {
    if (running.current) return;
    const token = api.token;
    if (!token) return setStatus({ key: "upSignIn" });
    const controller = new AbortController();
    const { signal } = controller;
    running.current = controller;
    setBusy(true);
    setStatus(null);
    try {
      const picked = await DocumentPicker.getDocumentAsync({ type: "*/*", copyToCacheDirectory: true });
      if (!api.isCurrentToken(token, signal)) return;
      const asset = picked.assets?.[0];
      if (picked.canceled || !asset) return;
      if (!asset.name.toLowerCase().endsWith(".dem")) return setStatus({ key: "notDem" });
      const complete = await uploadDemoForSession(
        api, token, signal,
        (authorization) => new File(asset.uri).upload(`${api.base}/demos/upload`, {
          uploadType: UploadType.MULTIPART,
          fieldName: "file",
          headers: { Authorization: authorization },
        }),
        setStatus,
      );
      if (complete && api.isCurrentToken(token, signal)) done();
    } catch {
      if (api.isCurrentToken(token, signal)) setStatus({ key: "upError" });
    } finally {
      running.current = null;
      if (!signal.aborted) setBusy(false);
    }
  };
  return (
    <View style={{ gap: 6 }}>
      <Button title={t("upload")} onPress={pick} disabled={busy} icon={<Upload size={16} color="#fff" />} />
      {status && <Text accessibilityLiveRegion="polite" style={s.muted}>{t(status.key)}{status.detail ? ` ${status.detail}` : ""}</Text>}
    </View>
  );
}
