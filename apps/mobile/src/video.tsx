/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Modal, Pressable, Text, useWindowDimensions, View } from "react-native";
import { Button, c, s, useApp } from "./ui";

function Player({ uri, portrait, retry }: { uri: string; portrait: boolean; retry: () => void }) {
  const { t } = useApp();
  const { width, height } = useWindowDimensions();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status } = useEvent(player, "statusChange", { status: player.status });
  const aspectRatio = portrait ? 9 / 16 : 16 / 9;
  const playerWidth = Math.min(Math.max(width - 24, 1), Math.max(height - 100, 1) * aspectRatio);
  return (
    <View style={{ gap: 10 }}>
      <VideoView player={player} style={{ width: playerWidth, aspectRatio, alignSelf: "center" }} contentFit="contain" nativeControls />
      {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
      {status === "error" && <Button title={t("retry")} onPress={retry} />}
    </View>
  );
}

export function Watch({ url, portrait = false, matchId, clipId }: {
  url: string; portrait?: boolean; matchId?: number; clipId?: number;
}) {
  const { api, t } = useApp();
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setSource(null); setAttempt((n) => n + 1); };
  const close = () => { setOpen(false); setSource(null); };
  // Parent polling renews tickets frequently. Keep playback stable until a deliberate reopen.
  const [initial, setInitial] = useState(url);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const load = async () => {
      const fresh = matchId && clipId
        ? (await api.clips(matchId, controller.signal)).find((clip) => clip.id === clipId)?.url
        : initial;
      if (!controller.signal.aborted) setSource(fresh ? new URL(fresh, api.base).toString() : "");
    };
    load().catch(() => { if (!controller.signal.aborted) setSource(""); });
    return () => controller.abort();
  }, [open, api, attempt, initial, matchId, clipId]);
  return (
    <>
      <Button title={t("watch")} onPress={() => { setInitial(url); setOpen(true); }} icon={<Play size={16} color="#fff" />} />
      {open && (
        <Modal visible animationType="fade" transparent supportedOrientations={["portrait", "landscape"]} onRequestClose={close}>
          <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
            {source === null ? <Text style={s.muted}>{t("loadingVideo")}</Text>
              : source ? <Player uri={source} portrait={portrait} retry={() => { setInitial(url); retry(); }} />
              : <Button title={t("retry")} onPress={() => { setInitial(url); retry(); }} />}
            <Pressable accessibilityRole="button" onPress={close} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
              <Text style={s.bold}>{t("close")}</Text>
            </Pressable>
          </View>
        </Modal>
      )}
    </>
  );
}
