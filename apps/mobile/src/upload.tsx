/* Send a .dem from the phone to the server and wait for the analysis. */
import * as DocumentPicker from "expo-document-picker";
import { File, FileMode, UploadType } from "expo-file-system";
import { Upload } from "lucide-react-native";
import { useLayoutEffect, useRef, useState } from "react";
import { Platform, Text, View } from "react-native";
import { hasDemoHeader, uploadDemoForSession, type UploadStatus } from "./uploadFlow";
import { Button, s, useApp } from "./ui";

export function UploadDemo({ done, accepted }: { done: () => void; accepted?: () => void }) {
  const { api, t, regional } = useApp();
  const token = api.token;
  const [status, setStatus] = useState<UploadStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  useLayoutEffect(() => {
    setBusy(false);
    setStatus(null);
    return () => {
      const previous = running.current;
      running.current = null;
      previous?.abort();
    };
  }, [api, token]);
  if (Platform.OS === "web") return null; // the website has its own drop zone
  const pick = async () => {
    if (running.current) return;
    if (!token) return setStatus({ key: "upSignIn" });
    if (!api.isCurrentToken(token)) return;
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
      const file = new File(asset.uri);
      const valid = await hasDemoHeader(() => file.open(FileMode.ReadOnly));
      if (!api.isCurrentToken(token, signal)) return;
      if (!valid) return setStatus({ key: "upInvalidDemo" });
      const complete = await uploadDemoForSession(
        api, token, signal,
        (authorization, transferSignal, onProgress) => file.upload(`${api.base}/demos/upload`, {
          uploadType: UploadType.MULTIPART,
          fieldName: "file",
          headers: { Authorization: authorization },
          signal: transferSignal,
          onProgress,
        }),
        setStatus,
        accepted,
      );
      if (complete && api.isCurrentToken(token, signal)) done();
    } catch {
      if (api.isCurrentToken(token, signal)) setStatus({ key: "upError" });
    } finally {
      if (running.current === controller) {
        running.current = null;
        setBusy(false);
      }
    }
  };
  const cancel = () => {
    const controller = running.current;
    if (!controller || !api.isCurrentToken(token)) return;
    controller.abort();
    setStatus({ key: "upStopped" });
  };
  const percent = status?.percent;
  return (
    <View style={{ gap: 6 }}>
      <Button title={t("upload")} onPress={pick} disabled={busy} icon={<Upload size={16} color="#fff" />} />
      {status && (percent === undefined
        ? <Text accessibilityLiveRegion="polite" style={s.muted}>{t(status.key)}{status.detail ? ` ${status.detail}` : ""}</Text>
        : <Text accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: 100, now: percent }} style={s.muted}>
          {t("upProgress", { n: regional.number(percent / 100, { style: "percent" }) })}
        </Text>)}
      {busy && status && status.key !== "upStopped" && (
        <Button quiet title={t(status.key === "uploading" ? "cancel" : "upStopWaiting")} onPress={cancel} />
      )}
    </View>
  );
}
