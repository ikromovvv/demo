/* Clips are downloaded to the app's cache and played from there: the development server cannot stream byte ranges, which the
   iPhone player needs. */
import { File, Paths } from "expo-file-system";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useState } from "react";
import { Modal, Platform, Pressable, Text, View } from "react-native";
import { Button, c, s, useApp } from "./ui";

function Player({ uri }: { uri: string }) {
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  return <VideoView player={player} style={{ width: "100%", aspectRatio: 16 / 9 }} contentFit="contain" nativeControls />;
}

export function Watch({ url, name }: { url: string; name: string }) {
  const { api, t } = useApp();
  const [uri, setUri] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const show = async () => {
    setOpen(true); setError("");
    try {
      const full = url.startsWith("http") ? url : new URL(url, api.base).toString();
      if (Platform.OS === "web") return setUri(full);
      const file = await File.downloadFileAsync(full, new File(Paths.cache, name), { idempotent: true });
      setUri(file.uri);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("offline"));
    }
  };
  return (
    <>
      <Button title={t("watch")} onPress={show} icon={<Play size={16} color="#fff" />} />
      <Modal visible={open} animationType="fade" transparent onRequestClose={() => setOpen(false)}>
        <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
          {error ? <Text style={s.error}>{error}</Text> : uri ? <Player uri={uri} /> : <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
          <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
            <Text style={s.bold}>{t("close")}</Text>
          </Pressable>
        </View>
      </Modal>
    </>
  );
}
