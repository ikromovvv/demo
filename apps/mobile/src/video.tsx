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
import { createPlaybackSession, type Playback } from "./playback";
import { markSeen, useSeen } from "./seen";
import { Button, c, F, s, Tag, useApp } from "./ui";

const native = Platform.OS !== "web";
const { PORTRAIT_UP } = ScreenOrientation.OrientationLock;
let orientation = Promise.resolve();
let downloadNumber = 0;

function turn(apply: () => Promise<void>, active: () => boolean = () => true) {
  if (!native) return;
  // Serialize native calls so closing the player restores portrait after a pending unlock.
  orientation = orientation.then(async () => {
    if (active()) await apply();
  }).catch(() => {});
}

const portrait = () => ScreenOrientation.lockAsync(PORTRAIT_UP);
turn(portrait);

function aspect(format: unknown): number {
  return format === "9:16" ? 9 / 16 : format === "4:3" ? 4 / 3 : format === "1:1" ? 1 : 16 / 9;
}

type PlayerProps = {
  uri: string; format: unknown; clipId?: number;
  refresh: (signal: AbortSignal) => Promise<string>; retry: () => void; close: () => void;
};
type SaveStatus = "" | "saving" | "saved" | "noGallery" | "saveFailed";

function Player({ uri, format, clipId, refresh, retry, close }: PlayerProps) {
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
    turn(() => ScreenOrientation.unlockAsync(), () => active);
    return () => {
      active = false;
      turn(portrait);
    };
  }, []);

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

function PlaybackModal({ url, format, matchId, clipId, close }: Playback & { close: () => void }) {
  const { api, t } = useApp();
  // A live list poll can change the ticket on the card while this player is open.
  const [refresh] = useState(() => createPlaybackSession(api, { url, format, matchId, clipId }));
  const [source, setSource] = useState<Awaited<ReturnType<typeof refresh>> | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setSource(null); setAttempt((number) => number + 1); };

  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal).then((latest) => {
      if (!controller.signal.aborted) setSource(latest);
    }).catch(() => {
      if (!controller.signal.aborted) setSource({ uri: "", format: undefined });
    });
    return () => controller.abort();
  }, [attempt, refresh]);

  const refreshForSave = async (signal: AbortSignal) => (await refresh(signal)).uri;

  return (
    <Modal visible animationType="fade" supportedOrientations={["portrait", "landscape"]} onRequestClose={close}>
      {source?.uri ? <Player {...source} clipId={clipId} refresh={refreshForSave} retry={retry} close={close} />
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
export function ClipCard({ id, url, poster, seconds, readyAt, title, tag, score, map, date, matchId, format, children, onPlaybackChange }: {
  id: number; url: string; poster: string | null; seconds: number | null; readyAt: string | null; title: string; tag: string;
  score?: [number, number] | null; map?: string; date?: string; matchId?: number; format?: unknown; children?: ReactNode; onPlaybackChange?: (open: boolean) => void;
}) {
  const { api, t } = useApp();
  const seen = useSeen();
  const [open, setOpen] = useState(false);
  function changePlayback(value: boolean) {
    onPlaybackChange?.(value);
    setOpen(value);
  }

  const fresh = isNewClip(id, readyAt, seen, Date.now());
  const full = (path: string) => new URL(path, api.base).toString();
  return (
    <View style={[s.card, { padding: 0, overflow: "hidden", gap: 0 }, fresh && { borderColor: c.primary }]}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${t("watch")}: ${title}`} onPress={() => { changePlayback(true); markSeen(id); }}
        style={{ aspectRatio: format === "1:1" ? 1 : 16 / 9, backgroundColor: c.elevated, alignItems: "center", justifyContent: "center" }}>
        {poster && <Image source={{ uri: full(poster) }} style={StyleSheet.absoluteFill} resizeMode="cover" />}
        <View style={v.play}><Play size={24} color="#fff" fill="#fff" /></View>
        {fresh && <Text style={[v.chip, v.fresh]}>{t("newClip")}</Text>}
        {!!seconds && <Text style={[v.chip, v.time]}>{duration(seconds)}</Text>}
        {!!map && <Text style={[v.chip, v.map]}>{map}</Text>}
        {score && <Text style={[v.chip, v.score, { backgroundColor: score[0] > score[1] ? "rgba(16,185,129,0.9)" : score[0] < score[1] ? "rgba(239,68,68,0.9)" : "rgba(0,0,0,0.75)" }]}>{score[0]}:{score[1]}</Text>}
      </Pressable>
      <View style={{ padding: 14, gap: 10 }}>
        <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
          <Text numberOfLines={1} style={[s.bold, { fontSize: 17, flexShrink: 1 }]}>{title}</Text>
          {!!date && <Text style={s.muted}>{date}</Text>}
        </View>
        {!!tag && (
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
            {tag.split(", ").filter(Boolean).map((x, i) => <Tag key={`${x}-${i}`} label={x} color={c.success} />)}
          </View>
        )}
        {!!children && <View style={{ flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 12, borderTopWidth: 1, borderColor: c.line, paddingTop: 10 }}>{children}</View>}
      </View>
      {open && <PlaybackModal url={url} matchId={matchId} clipId={id} format={format} close={() => changePlayback(false)} />}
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
  map: { bottom: 10, left: 10, backgroundColor: "rgba(0,0,0,0.6)" },
  score: { top: 10, right: 10, fontFamily: F.monoB, fontSize: 13 },
});
