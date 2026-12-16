/* Send a .dem from the phone to the server and wait for the analysis. */
import * as DocumentPicker from "expo-document-picker";
import { File, UploadType } from "expo-file-system";
import { Upload } from "lucide-react-native";
import { useState } from "react";
import { Platform, Text, View } from "react-native";
import type { Demo } from "./api";
import { Button, s, useApp } from "./ui";

export function UploadDemo({ done }: { done: () => void }) {
  const { api, t } = useApp();
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  if (Platform.OS === "web") return null; // the website has its own drop zone
  const pick = async () => {
    const picked = await DocumentPicker.getDocumentAsync({ type: "*/*", copyToCacheDirectory: true });
    const asset = picked.assets?.[0];
    if (picked.canceled || !asset) return;
    if (!asset.name.toLowerCase().endsWith(".dem")) return setStatus(t("notDem"));
    setBusy(true); setStatus(t("uploading"));
    try {
      const res = await new File(asset.uri).upload(`${api.base}/demos/upload`, { uploadType: UploadType.MULTIPART, fieldName: "file", headers: { Authorization: `Token ${api.token}` } });
      const body = JSON.parse(res.body) as Demo & { detail?: string };
      if (res.status >= 400) throw new Error(body.detail ?? `HTTP ${res.status}`);
      let demo: Demo = body;
      setStatus(t("parsing"));
      for (let i = 0; i < 90 && !["analyzed", "ready", "failed", "unavailable", "needs_attention"].includes(demo.status); i++) {
        await new Promise((r) => setTimeout(r, 2000));
        demo = await api.call<Demo>(`/demos/${demo.id}`);
      }
      setStatus(demo.status === "failed" ? t("upFailed", { e: demo.error }) : demo.match_id ? t("uploaded") : t("parsing"));
      done();
    } catch (e) {
      setStatus(t("upFailed", { e: e instanceof Error ? e.message : t("offline") }));
    } finally {
      setBusy(false);
    }
  };
  return (
    <View style={{ gap: 6 }}>
      <Button title={t("upload")} onPress={pick} disabled={busy} icon={<Upload size={16} color="#fff" />} />
      {!!status && <Text accessibilityLiveRegion="polite" style={s.muted}>{status}</Text>}
    </View>
  );
}
