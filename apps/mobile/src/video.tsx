/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { File, Paths } from "expo-file-system";
import * as MediaLibrary from "expo-media-library/legacy";
import * as ScreenOrientation from "expo-screen-orientation";
import { useVideoPlayer, VideoView } from "expo-video";
import { Download, Play } from "lucide-react-native";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Image, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { duration, isNewClip } from "./logic";
import { resolvePlayback, type Playback } from "./playback";
import { markSeen, useSeen } from "./seen";
import { Button, c, F, s, Tag, useApp } from "./ui";

const native = Platform.OS !== "web";
const { LANDSCAPE, PORTRAIT_UP } = ScreenOrientation.OrientationLock;
let orientation = Promise.resolve();
let downloadNumber = 0;

function turn(lock: ScreenOrientation.OrientationLock, active: () => boolean = () => true) {
  if (!native) return;
  // Serialize native calls so closing the player restores portrait after a pending landscape lock.
  orientation = orientation.then(async () => {
    if (active()) await ScreenOrientation.lockAsync(lock);
  }).catch(() => {});
}

turn(PORTRAIT_UP);

function aspect(format: unknown): number {
  return format === "9:16" ? 9 / 16 : format === "4:3" ? 4 / 3 : 16 / 9;
}

type PlayerProps = {
  uri: string; format: unknown; poster: string | null; clipId?: number;
  refresh: (signal: AbortSignal) => Promise<string>; retry: () => void; close: () => void;
};
type SaveStatus = "" | "saving" | "saved" | "noGallery" | "saveFailed";

function Player({ uri, format, poster, clipId, refresh, retry, close }: PlayerProps) {
  const { t } = useApp();
  const { width, height } = useWindowDimensions();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status, error } = useEvent(player, "statusChange", { status: player.status });
  const [save, setSave] = useState<SaveStatus>("");
  const saving = useRef<AbortController | null>(null);
  const aspectRatio = aspect(format);
  const playerWidth = Math.min(Math.max(width - 24, 1), Math.max(height - 100, 1) * aspectRatio);

  useEffect(() => {
    let active = true;
    const wide = () => { if (active) turn(LANDSCAPE, () => active); };
    if (format == null && poster) Image.getSize(poster, (w, h) => { if (w >= h) wide(); }, wide);
    else if (aspect(format) > 1) wide();
    return () => {
      active = false;
      turn(PORTRAIT_UP);
    };
  }, [format, poster]);

  useEffect(() => () => saving.current?.abort(), []);

  const toGallery = async () => {
    if (saving.current) return;
    const request = new AbortController();
    saving.current = request;
    const show = (next: SaveStatus) => { if (!request.signal.aborted) setSave(next); };
    show("saving");
    let file: File | undefined;
    try {
      const permission = await MediaLibrary.requestPermissionsAsync(true);
      if (request.signal.aborted) return;
      if (!permission.granted) { show("noGallery"); return; }
      const fresh = await refresh(request.signal);
      if (request.signal.aborted) return;
      if (!fresh) throw new Error("Video is no longer available");
      file = new File(Paths.cache, `demolens-${clipId ?? "video"}-${Date.now()}-${++downloadNumber}.mp4`);
      await File.downloadFileAsync(fresh, file);
      await MediaLibrary.saveToLibraryAsync(file.uri);
      show("saved");
    } catch {
      show("saveFailed");
    } finally {
      try { if (file?.exists) file.delete(); } catch {}
      saving.current = null;
    }
  };

  return (
    <View style={v.screen}>
      <View style={v.picture}>
        <VideoView player={player} style={{ width: playerWidth, aspectRatio }} contentFit="contain" nativeControls />
        {status === "loading" && <Text style={[s.muted, { textAlign: "center" }]}>{t("loadingVideo")}</Text>}
        {status === "error" && <>
          {!!error?.message && <Text accessibilityRole="alert" style={[s.error, { textAlign: "center" }]}>{error.message}</Text>}
          <Button title={t("retry")} onPress={retry} />
        </>}
      </View>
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

function PlaybackModal({ url, format, poster, matchId, clipId, close }: Playback & { close: () => void }) {
  const { api, t } = useApp();
  const [source, setSource] = useState<Awaited<ReturnType<typeof resolvePlayback>> | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setSource(null); setAttempt((number) => number + 1); };

  useEffect(() => {
    const controller = new AbortController();
    resolvePlayback(api, { url, format, poster, matchId, clipId }, controller.signal).then((latest) => {
      if (!controller.signal.aborted) setSource(latest);
    }).catch(() => {
      if (!controller.signal.aborted) setSource({ uri: "", format, poster: null });
    });
    return () => controller.abort();
  }, [api, attempt, url, poster, matchId, clipId, format]);

  const refresh = async (signal: AbortSignal) =>
    (await resolvePlayback(api, { url, format, poster, matchId, clipId }, signal)).uri;

  return (
    <Modal visible animationType="fade" supportedOrientations={["portrait", "landscape"]} onRequestClose={close}>
      {source?.uri ? <Player {...source} clipId={clipId} refresh={refresh} retry={retry} close={close} />
        : <View style={v.screen}>
          <View style={v.picture}>
            {source === null ? <Text style={s.muted}>{t("loadingVideo")}</Text> : <Button title={t("retry")} onPress={retry} />}
          </View>
          <View style={v.bar}>
            <Pressable accessibilityRole="button" onPress={close} style={v.button}><Text style={s.bold}>{t("close")}</Text></Pressable>
          </View>
        </View>}
    </Modal>
  );
}

export function Watch(props: Playback) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button title={t("watch")} onPress={() => setOpen(true)} icon={<Play size={16} color="#fff" />} />
      {open && <PlaybackModal {...props} close={() => setOpen(false)} />}
    </>
  );
}

/** A video card with its poster, playback and match information. */
export function ClipCard({ id, url, poster, seconds, readyAt, title, tag, score, map, date, matchId, format, children }: {
  id: number; url: string; poster: string | null; seconds: number | null; readyAt: string | null; title: string; tag: string;
  score?: [number, number] | null; map?: string; date?: string; matchId?: number; format?: unknown; children?: ReactNode;
}) {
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
      {open && <PlaybackModal url={url} matchId={matchId} clipId={id} format={format} poster={poster} close={() => setOpen(false)} />}
    </View>
  );
}

const v = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#000", paddingTop: 8, paddingBottom: 14 },
  picture: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  bar: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", alignItems: "center", gap: 12, paddingTop: 8 },
  button: { flexDirection: "row", gap: 8, alignItems: "center", borderWidth: 1, borderColor: c.line, borderRadius: 12, paddingHorizontal: 20, paddingVertical: 8 },
  play: { width: 58, height: 58, borderRadius: 29, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center", paddingLeft: 4 },
  chip: { position: "absolute", color: "#fff", fontSize: 12, fontFamily: F.b, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, overflow: "hidden" },
  fresh: { top: 10, left: 10, backgroundColor: c.primary },
  time: { bottom: 10, right: 10, backgroundColor: "rgba(0,0,0,0.75)", fontFamily: F.monoB },
});
