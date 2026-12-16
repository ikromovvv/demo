/* Send a .dem from the phone to the server and wait for the analysis. */
import * as DocumentPicker from "expo-document-picker";
import { File, UploadType } from "expo-file-system";
import { Upload } from "lucide-react-native";
import { useRef, useState } from "react";
import { Platform, Text, View } from "react-native";
import { ApiError, type Demo } from "./api";
import { demoState, waitForDemo } from "./demoStatus";
import type { Key } from "./i18n";
import { Button, s, useApp } from "./ui";

export function UploadDemo({ done }: { done: () => void }) {
  const { api, t } = useApp();
  const [status, setStatus] = useState<{ key: Key; detail?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  if (Platform.OS === "web") return null; // the website has its own drop zone
  const pick = async () => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    try {
      const picked = await DocumentPicker.getDocumentAsync({ type: "*/*", copyToCacheDirectory: true });
      const asset = picked.assets?.[0];
      if (picked.canceled || !asset) return;
      if (!asset.name.toLowerCase().endsWith(".dem")) return setStatus({ key: "notDem" });
      if (!api.token) return setStatus({ key: "upSignIn" });
      setStatus({ key: "uploading" });
      const res = await new File(asset.uri).upload(`${api.base}/demos/upload`, {
        uploadType: UploadType.MULTIPART,
        fieldName: "file",
        headers: { Authorization: `Token ${api.token}` },
      });
      if (res.status === 401) {
        api.onExpired();
        return;
      }
      if (res.status < 200 || res.status >= 300) {
        const body = parseResponse(res.body);
        return setStatus({ key: "upError", detail: body?.detail ?? body?.file });
      }
      const demo = await waitForDemo(
        JSON.parse(res.body) as Demo,
        (id, signal) => api.call<Demo>(`/demos/${id}`, undefined, undefined, signal),
        (current) => setStatus({ key: demoState(current).key }),
      );
      if (!demo) return setStatus({ key: "upTimeout" });
      setStatus({ key: demoState(demo).key, detail: demo.status === "failed" ? demo.error : undefined });
      if (demo.match_id && (demo.status === "analyzed" || demo.status === "ready")) done();
    } catch (e) {
      setStatus({ key: "upError", detail: e instanceof ApiError ? e.message : undefined });
    } finally {
      running.current = false;
      setBusy(false);
    }
  };
  return (
    <View style={{ gap: 6 }}>
      <Button title={t("upload")} onPress={pick} disabled={busy} icon={<Upload size={16} color="#fff" />} />
      {status && <Text accessibilityLiveRegion="polite" style={s.muted}>{t(status.key)}{status.detail ? ` ${status.detail}` : ""}</Text>}
    </View>
  );
}

function parseResponse(body: string): { detail?: string; file?: string } | null {
  try {
    const data = JSON.parse(body);
    return {
      detail: typeof data?.detail === "string" ? data.detail : undefined,
      file: typeof data?.file?.[0] === "string" && Array.isArray(data.file) ? data.file[0] : undefined,
    };
  } catch {
    return null;
  }
}
