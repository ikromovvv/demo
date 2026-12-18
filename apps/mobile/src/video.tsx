/* Clips are streamed from the server (it answers byte ranges, which the iPhone player needs). */
import { useEvent } from "expo";
import { Directory, File, Paths } from "expo-file-system";
import * as MediaLibrary from "expo-media-library/legacy";
import * as ScreenOrientation from "expo-screen-orientation";
import { useVideoPlayer, VideoView } from "expo-video";
import { Download, Play, Share2 } from "lucide-react-native";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Image, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { duration, isNewClip } from "./logic";
import { createPlaybackSession, type Playback } from "./playback";
import { createVideoExport, type ExportStatus } from "./videoExport";
import { markSeen, useSeen } from "./seen";
import { Button, c, F, s, Tag, useApp } from "./ui";

const native = Platform.OS !== "web";
const { PORTRAIT_UP } = ScreenOrientation.OrientationLock;
let orientation = Promise.resolve();
let downloadNumber = 0;
const shareGrace = 10 * 60 * 1000;
const activeExports = new Set<string>();

function makeExportFile(): File {
  const dir = new Directory(Paths.cache, "demolens-video-exports");
  dir.create({ idempotent: true });
  for (const entry of dir.list()) {
    if (!(entry instanceof File) || activeExports.has(entry.uri) || !/^demolens-\d+-\d+\.mp4$/.test(entry.name)) continue;
    try {
      const lastWrite = entry.info().modificationTime;
      if (lastWrite !== undefined && lastWrite < Date.now() - shareGrace) entry.delete();
    } catch {}
  }
  const file = new File(dir, `demolens-${Date.now()}-${++downloadNumber}.mp4`);
  activeExports.add(file.uri);
  return file;
}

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
  uri: string; format: unknown;
  current: () => boolean;
  refresh: (signal: AbortSignal) => Promise<string>; retry: () => void; close: () => void;
};

function Player({ uri, format, current, refresh, retry, close }: PlayerProps) {
  const { t } = useApp();
  const { width, height } = useWindowDimensions();
  const player = useVideoPlayer(uri, (p) => { p.play(); });
  const { status, error } = useEvent(player, "statusChange", { status: player.status });
  const [exportStatus, setExportStatus] = useState<ExportStatus>({ phase: "idle" });
  const life = useRef(false);
  const [exporter] = useState(() => createVideoExport({
    current: () => life.current && current(),
    update: setExportStatus,
    refresh,
    makeFile() {
      const file = makeExportFile();
      return {
        uri: file.uri,
        remove() {
          activeExports.delete(file.uri);
          if (file.exists) file.delete();
        },
      };
    },
    async download(url, file, signal, progress) {
      const result = await File.downloadFileAsync(url, new File(file.uri), {
        signal, onProgress: ({ bytesWritten, totalBytes }) => progress(bytesWritten, totalBytes),
      });
      if (!result.size) throw new Error("Empty video download");
    },
    allowSave: async () => (await MediaLibrary.requestPermissionsAsync(true)).granted,
    allowShare: async () => {
      try { return await (await import("expo-sharing")).isAvailableAsync(); }
      catch { return false; }
    },
    save: (file) => MediaLibrary.saveToLibraryAsync(file.uri),
    share: async (file) => (await import("expo-sharing")).shareAsync(
      file.uri, { mimeType: "video/mp4", UTI: "public.mpeg-4" },
    ),
    cleanupShared(file) {
      const remove = () => { try { file.remove(); } catch {} };
      // Android's chooser can close before the receiving app opens the shared file.
      if (Platform.OS === "android") setTimeout(remove, shareGrace);
      else remove();
    },
  }));
  useLayoutEffect(() => {
    life.current = true;
    return () => { life.current = false; exporter.abort(); };
  }, [exporter]);

  const phase = exportStatus.phase;
  const canCancel = phase === "preparing" || phase === "downloading";
  const busy = canCancel || phase === "saving" || phase === "sharing" || phase === "cancelling";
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
        {native ? (
          <>
            <Pressable accessibilityRole="button" disabled={busy} accessibilityState={{ disabled: busy }}
              onPress={() => void exporter.start("save")} style={[v.button, { borderColor: c.primary }]}>
              <Download size={16} color="#fff" />
              <Text style={s.bold}>{t("saveGallery")}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" disabled={busy} accessibilityState={{ disabled: busy }}
              onPress={() => void exporter.start("share")} style={v.button}>
              <Share2 size={16} color="#fff" />
              <Text style={s.bold}>{t("shareVideo")}</Text>
            </Pressable>
          </>
        ) : <Text style={s.muted}>{t("videoExportNativeOnly")}</Text>}
        {canCancel && <Button title={t("cancel")} quiet onPress={exporter.cancel} />}
        <Pressable accessibilityRole="button" onPress={() => { exporter.abort(); close(); }} style={v.button}><Text style={s.bold}>{t("close")}</Text></Pressable>
        {exportStatus.phase === "downloading" && <Text accessibilityRole="progressbar"
          accessibilityValue={exportStatus.percent === null ? undefined : { min: 0, max: 100, now: exportStatus.percent }} style={s.muted}>
          {exportStatus.percent === null ? t("preparingVideoExport") : t("videoExportProgress", { percent: exportStatus.percent })}
        </Text>}
        {(phase === "preparing" || phase === "cancelling" || phase === "saving" || phase === "sharing" || phase === "saved") &&
          <Text accessibilityLiveRegion="polite" style={s.muted}>{t(
            phase === "preparing" ? "preparingVideoExport" : phase === "cancelling" ? "cancellingVideoExport" : phase === "sharing" ? "openingVideoShare" : phase
          )}</Text>}
        {(phase === "noGallery" || phase === "saveFailed" || phase === "shareFailed" || phase === "shareUnavailable") &&
          <Text accessibilityRole="alert" style={s.error}>{t(phase)}</Text>}
      </View>
    </View>
  );
}

function PlaybackModal({ url, format, matchId, clipId, close }: Playback & { close: () => void }) {
  const { api, t } = useApp();
  // A live list poll can change the ticket on the card while this player is open.
  const [session] = useState(() => ({
    api, token: api.token, refresh: createPlaybackSession(api, { url, format, matchId, clipId }),
  }));
  const currentApi = useRef(api);
  const closing = useRef(false);
  useLayoutEffect(() => { currentApi.current = api; }, [api]);
  const current = () => !closing.current && currentApi.current === session.api && session.api.isCurrentToken(session.token);
  const active = api === session.api && api.isCurrentToken(session.token);
  const { refresh } = session;
  const [source, setSource] = useState<Awaited<ReturnType<typeof refresh>> | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setSource(null); setAttempt((number) => number + 1); };

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    refresh(controller.signal).then((latest) => {
      if (!controller.signal.aborted) setSource(latest);
    }).catch(() => {
      if (!controller.signal.aborted) setSource({ uri: "", format: undefined });
    });
    return () => controller.abort();
  }, [active, attempt, refresh]);

  if (!active) return null;

  const closePlayer = () => { closing.current = true; close(); };
  const refreshForSave = async (signal: AbortSignal) => (await refresh(signal)).uri;

  return (
    <Modal visible animationType="fade" supportedOrientations={["portrait", "landscape"]} onRequestClose={closePlayer}>
      {source?.uri ? <Player {...source} current={current} refresh={refreshForSave} retry={retry} close={closePlayer} />
        : <View style={v.screen}>
          <View style={v.picture}>
            {source === null ? <Text style={s.muted}>{t("loadingVideo")}</Text> : <Button title={t("retry")} onPress={retry} />}
          </View>
          <View style={v.bar}>
            <Pressable accessibilityRole="button" onPress={closePlayer} style={v.button}><Text style={s.bold}>{t("close")}</Text></Pressable>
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
