/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { File, Paths } from "expo-file-system";
import * as MediaLibrary from "expo-media-library/legacy";
import * as ScreenOrientation from "expo-screen-orientation";
import { useVideoPlayer, VideoView } from "expo-video";
import { Download, Play } from "lucide-react-native";
import { useEffect, useState, type ReactNode } from "react";
import { Image, Modal, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { duration, isNewClip } from "./logic";
import { markSeen, useSeen } from "./seen";
import { c, F, s, Tag, useApp } from "./ui";

// The app stays upright; only a playing wide video turns the screen (even with the phone's rotation lock on).
const native = Platform.OS !== "web";
const turn = (lock: ScreenOrientation.OrientationLock) => { if (native) ScreenOrientation.lockAsync(lock).catch(() => {}); };
turn(ScreenOrientation.OrientationLock.PORTRAIT_UP);

/** Full-screen playback with "save to gallery" and close under the picture. */
function Player({ id, uri, poster, close }: { id: number; uri: string; poster: string | null; close: () => void }) {
  const { t } = useApp();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status, error } = useEvent(player, "statusChange", { status: player.status });
  const [save, setSave] = useState<"" | "saving" | "saved" | "noGallery" | "saveFailed">("");

  useEffect(() => {
    const wide = () => turn(ScreenOrientation.OrientationLock.LANDSCAPE);
    // the poster is a frame of the video, so it tells whether this one is vertical (9:16)
    if (poster) Image.getSize(poster, (w, h) => { if (w >= h) wide(); }, wide); else wide();
    return () => turn(ScreenOrientation.OrientationLock.PORTRAIT_UP);
  }, [poster]);

  const toGallery = async () => {
    setSave("saving");
    try {
      if (!(await MediaLibrary.requestPermissionsAsync(true)).granted) return setSave("noGallery");
      const file = await File.downloadFileAsync(uri, new File(Paths.cache, `demolens-${id}.mp4`), { idempotent: true });
      await MediaLibrary.saveToLibraryAsync(file.uri);
      file.delete();
      setSave("saved");
    } catch {
      setSave("saveFailed");
    }
  };

  return (
    <View style={v.screen}>
      <VideoView player={player} style={{ flex: 1 }} contentFit="contain" nativeControls />
      {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
      {status === "error" && <Text accessibilityRole="alert" style={[s.error, { textAlign: "center" }]}>{error?.message}</Text>}
      <View style={v.bar}>
        {native && (
          <Pressable accessibilityRole="button" disabled={save === "saving"} onPress={toGallery} style={[v.button, { borderColor: c.primary }]}>
            <Download size={16} color="#fff" />
            <Text style={s.bold}>{t(save === "saving" ? "saving" : save === "saved" ? "saved" : "saveGallery")}</Text>
          </Pressable>
        )}
        <Pressable accessibilityRole="button" onPress={close} style={v.button}><Text style={s.bold}>{t("close")}</Text></Pressable>
        {(save === "noGallery" || save === "saveFailed") && <Text accessibilityRole="alert" style={s.error}>{t(save)}</Text>}
      </View>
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
        <Modal visible animationType="fade" supportedOrientations={["portrait", "landscape"]} onRequestClose={() => setOpen(false)}>
          <Player id={id} uri={full(url)} poster={poster ? full(poster) : null} close={() => setOpen(false)} />
        </Modal>
      )}
    </View>
  );
}

const v = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#000", paddingTop: 8, paddingBottom: 14 },
  bar: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", alignItems: "center", gap: 12, paddingTop: 8 },
  button: { flexDirection: "row", gap: 8, alignItems: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 20, paddingVertical: 8 },
  play: { width: 58, height: 58, borderRadius: 29, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center", paddingLeft: 4 },
  chip: { position: "absolute", color: "#fff", fontSize: 12, fontFamily: F.b, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, overflow: "hidden" },
  fresh: { top: 10, left: 10, backgroundColor: c.primary },
  time: { bottom: 10, right: 10, backgroundColor: "rgba(0,0,0,0.75)", fontFamily: F.monoB },
});
