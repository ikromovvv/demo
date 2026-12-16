/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useState } from "react";
import { Modal, Pressable, Text, useWindowDimensions, View } from "react-native";
import { Button, c, s, useApp } from "./ui";

function Player({ uri, portrait }: { uri: string; portrait: boolean }) {
  const { t } = useApp();
  const { width, height } = useWindowDimensions();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status, error } = useEvent(player, "statusChange", { status: player.status });
  const aspectRatio = portrait ? 9 / 16 : 16 / 9;
  const playerWidth = Math.min(Math.max(width - 24, 1), Math.max(height - 100, 1) * aspectRatio);
  return (
    <View style={{ gap: 10 }}>
      <VideoView player={player} style={{ width: playerWidth, aspectRatio, alignSelf: "center" }} contentFit="contain" nativeControls />
      {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
      {status === "error" && <Text accessibilityRole="alert" style={[s.error, { textAlign: "center" }]}>{error?.message}</Text>}
    </View>
  );
}

export function Watch({ url, portrait = false }: { url: string; portrait?: boolean }) {
  const { api, t } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button title={t("watch")} onPress={() => setOpen(true)} icon={<Play size={16} color="#fff" />} />
      {open && (
        <Modal visible animationType="fade" transparent supportedOrientations={["portrait", "landscape"]} onRequestClose={() => setOpen(false)}>
          <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
            <Player uri={new URL(url, api.base).toString()} portrait={portrait} />
            <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
              <Text style={s.bold}>{t("close")}</Text>
            </Pressable>
          </View>
        </Modal>
      )}
    </>
  );
}
