/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { useVideoPlayer, VideoView } from "expo-video";
import { Play } from "lucide-react-native";
import { useState, type ReactNode } from "react";
import { Image, Modal, Pressable, StyleSheet, Text, View } from "react-native";
import { duration, isNewClip } from "./logic";
import { markSeen, useSeen } from "./seen";
import { c, F, s, Tag, useApp } from "./ui";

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

/** A large card for one video: picture with a play button and length, then title, tag, score, map and date. */
export function ClipCard({ id, url, poster, seconds, readyAt, title, tag, score, map, date, children }: {
  id: number; url: string; poster: string | null; seconds: number | null; readyAt: string | null; title: string; tag: string;
  score?: [number, number] | null; map?: string; date?: string; children?: ReactNode }) {
  const { api, t } = useApp();
  const seen = useSeen();
  const [open, setOpen] = useState(false);
  const fresh = isNewClip(id, readyAt, seen, Date.now());
  const full = (path: string) => new URL(path, api.base).toString();
  return (
    <View style={[s.card, { padding: 0, overflow: "hidden", gap: 0 }, fresh && { borderColor: c.primary }]}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${t("watch")}: ${title}`} onPress={() => { markSeen(id); setOpen(true); }}
        style={{ aspectRatio: 16 / 9, backgroundColor: c.elevated, alignItems: "center", justifyContent: "center" }}>
        {poster && <Image source={{ uri: full(poster) }} style={StyleSheet.absoluteFill} resizeMode="cover" />}
        <View style={v.play}><Play size={24} color="#fff" fill="#fff" /></View>
        {fresh && <Text style={[v.chip, v.fresh]}>{t("newClip")}</Text>}
        {!!seconds && <Text style={[v.chip, v.time]}>{duration(seconds)}</Text>}
      </Pressable>
      <View style={{ padding: 14, gap: 8 }}>
        <Text style={[s.bold, { fontSize: 16 }]}>{title}</Text>
        {!!tag && <View style={{ flexDirection: "row" }}><Tag label={tag} color={c.success} /></View>}
        {(score || map || date) && (
          <View style={[s.row, { borderTopWidth: 1, borderColor: c.line, paddingTop: 10 }]}>
            {score ? <Text style={[s.mono, { fontFamily: F.monoB, fontSize: 16, color: score[0] > score[1] ? c.success : score[0] < score[1] ? c.error : c.muted }]}>{score[0]}:{score[1]}</Text> : <View />}
            {!!map && <Text style={s.muted}>{map}</Text>}
            {!!date && <Text style={s.muted}>{date}</Text>}
          </View>
        )}
        {children}
      </View>
      {open && (
        <Modal visible animationType="fade" transparent supportedOrientations={["portrait", "landscape"]} onRequestClose={() => setOpen(false)}>
          <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.95)", justifyContent: "center", padding: 12, gap: 16 }}>
            <Player uri={full(url)} />
            <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignSelf: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 10 }}>
              <Text style={s.bold}>{t("close")}</Text>
            </Pressable>
          </View>
        </Modal>
      )}
    </View>
  );
}

const v = StyleSheet.create({
  play: { width: 58, height: 58, borderRadius: 29, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center", paddingLeft: 4 },
  chip: { position: "absolute", color: "#fff", fontSize: 12, fontFamily: F.b, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, overflow: "hidden" },
  fresh: { top: 10, left: 10, backgroundColor: c.primary },
  time: { bottom: 10, right: 10, backgroundColor: "rgba(0,0,0,0.75)", fontFamily: F.monoB },
});
