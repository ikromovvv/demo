/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { Button, c, s, useApp } from "./ui";

function Player({ uri }: { uri: string }) {
  const { t } = useApp();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status, error } = useEvent(player, "statusChange", { status: player.status });
  return (
    <View style={{ gap: 10 }}>
      <VideoView player={player} style={{ width: "100%", aspectRatio: 16 / 9 }} contentFit="contain" nativeControls />
      {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
      {status === "error" && <Text accessibilityRole="alert" style={[s.error, { textAlign: "center" }]}>{error?.message}</Text>}
    </View>
  );
}

export function Watch({ url }: { url: string }) {
  const { api, t } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button title={t("watch")} onPress={() => setOpen(true)} icon={<Play size={16} color="#fff" />} />
      {open && (
        <Modal visible animationType="fade" transparent supportedOrientations={["portrait", "landscape"]} onRequestClose={() => setOpen(false)}>
          <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
            <Player uri={new URL(url, api.base).toString()} />
            <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
              <Text style={s.bold}>{t("close")}</Text>
            </Pressable>
          </View>
        </Modal>
      )}
    </>
  );
}
