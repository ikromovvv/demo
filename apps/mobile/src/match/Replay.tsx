import { Pause, Play } from "lucide-react-native";
import { useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from "react";
import { AppState, Image, Pressable, StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Line, Rect, Text as SvgText } from "react-native-svg";
import { ApiError } from "../api";
import { killTimeline, lastBombEnd, loadRoundReplay, replayClock, replaySeek, type RoundData, type RoundResult } from "../roundReplay";
import { projector, sampleAt } from "../logic";
import { heatmapCells, heatmapPath, radarDirectory, radarFor, radarProjection, type Bounds, type Heatmap, type HeatSide, type Projection, type Radar } from "../replayData";
import { Button, c, Pills, s, useApp } from "../ui";
import { replayStrings } from "./replayStrings";
import { replayStorageErrorKey, type ReplayStorageErrorKey } from "../replayStorage";

const SIDE = { T: "#f59e0b", CT: "#22d3ee" };

type ReplayProps = { matchId: number; rounds: number; me: string | undefined };
type MapProps = { map: string; bounds: Bounds; label: string; children: (P: Projection) => ReactNode };
const SIZE = 400;

function RadarCanvas({ map, bounds, label, children }: MapProps) {
  const { lang } = useApp();
  const strings = replayStrings[lang];
  const directory = radarDirectory(process.env.EXPO_PUBLIC_RADAR_URL ?? "");
  const [radar, setRadar] = useState<Radar | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (!directory || !map) return;
    const controller = new AbortController();
    fetch(`${directory}/manifest.json`, { signal: controller.signal })
      .then((r) => r.ok ? r.json() : null)
      .then((manifest: unknown) => {
        const candidate = radarFor(manifest, map, directory);
        if (!candidate || controller.signal.aborted) return;
        Image.getSize(candidate.uri, (width, height) => {
          if (!controller.signal.aborted && width > 0 && width === height) setRadar(candidate);
        }, () => {});
      })
      .catch(() => {});
    return () => controller.abort();
  }, [directory, map]);

  const showRadar = !!radar && loaded;
  const P = showRadar ? radarProjection(radar, SIZE) : projector(bounds, SIZE, 16);
  return (
    <>
      <View accessible accessibilityRole="image" accessibilityLabel={label} style={styles.canvas}>
        {radar && (
          <Image source={{ uri: radar.uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"
            onLoad={() => setLoaded(true)}
            onError={() => { setLoaded(false); setRadar(null); }} />
        )}
        <Svg width="100%" height="100%" viewBox={`0 0 ${SIZE} ${SIZE}`}>
          {!showRadar && <>
            <Rect width={SIZE} height={SIZE} fill="#0b1020" />
            {[1, 2, 3, 4, 5, 6, 7].map((g) => <Line key={`v${g}`} x1={(SIZE / 8) * g} y1={0} x2={(SIZE / 8) * g} y2={SIZE} stroke="#1f2a44" />)}
            {[1, 2, 3, 4, 5, 6, 7].map((g) => <Line key={`h${g}`} y1={(SIZE / 8) * g} x1={0} y2={(SIZE / 8) * g} x2={SIZE} stroke="#1f2a44" />)}
          </>}
          {children(P)}
        </Svg>
      </View>
      {!showRadar && <Text style={s.muted}>{radar ? strings.loadingMap : strings.grid}</Text>}
    </>
  );
}

function MatchHeatmap({ matchId, me }: Pick<ReplayProps, "matchId" | "me">) {
  const { api, lang, t, regional } = useApp();
  const strings = replayStrings[lang];
  const [player, setPlayer] = useState<"all" | "mine">("all");
  const [side, setSide] = useState<HeatSide>("all");
  const [attempt, setAttempt] = useState(0);
  const path = heatmapPath(matchId, side, player === "mine" ? me : undefined);
  const [result, setResult] = useState<{ path: string; attempt: number; data?: Heatmap; error?: "missing" | "failed" | ReplayStorageErrorKey } | null>(null);
  const current = result?.path === path && result.attempt === attempt ? result : null;
  useEffect(() => {
    const controller = new AbortController();
    api.call<Heatmap>(path, undefined, undefined, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setResult({ path, attempt, data }); })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setResult({ path, attempt, error: replayStorageErrorKey(error) ?? (error instanceof ApiError && error.status === 404 ? "missing" : "failed") });
        }
      });
    return () => controller.abort();
  }, [api, path, attempt]);
  const heat = current?.data;
  return (
    <>
      <Text style={s.muted}>{strings.scope}</Text>
      {me && <Pills value={player} onChange={setPlayer} items={[{ id: "all", label: strings.all }, { id: "mine", label: strings.mine }]} />}
      <Pills value={side} onChange={setSide} items={[{ id: "all", label: strings.both }, { id: "T", label: "T" }, { id: "CT", label: "CT" }]} />
      {!current && <Text style={s.muted}>{strings.loading}</Text>}
      {(current?.error === "replayStorage.full" || current?.error === "replayStorage.unknown") &&
        <Text accessibilityRole="alert" style={s.error}>{t(current.error)}</Text>}
      {current?.error === "missing" && <Text style={s.muted}>{strings.missing}</Text>}
      {current?.error === "failed" && <>
        <Text accessibilityRole="alert" style={s.error}>{strings.error}</Text>
        <Button title={t("retry")} onPress={() => setAttempt((n) => n + 1)} />
      </>}
      {heat && heat.samples === 0 && <Text style={s.muted}>{strings.empty}</Text>}
      {heat && heat.samples > 0 && <>
        <RadarCanvas key={heat.map} map={heat.map} bounds={heat.bounds} label={strings.heatLabel}>
          {(project) => heatmapCells(heat, project).map(({ key, ...cell }) => <Rect key={key} {...cell} fill="#fb553b" />)}
        </RadarCanvas>
        <Text style={s.muted}>{strings.density}</Text>
        <Text style={s.mono}>{strings.samples} · {regional.number(heat.samples)}</Text>
      </>}
    </>
  );
}

export function Replay(props: ReplayProps) {
  const { lang } = useApp();
  const strings = replayStrings[lang];
  const [mode, setMode] = useState<"replay" | "heat">("replay");
  return (
    <>
      <Pills value={mode} onChange={setMode} items={[{ id: "replay", label: strings.replay }, { id: "heat", label: strings.heat }]} />
      {mode === "replay" ? <RoundReplay key={props.matchId} {...props} /> : <MatchHeatmap key={props.matchId} {...props} />}
    </>
  );
}

function RoundReplay({ matchId, rounds, me }: ReplayProps) {
  const { api, lang, t } = useApp();
  const strings = replayStrings[lang];
  const token = api.token;
  const [round, setRound] = useState("1");
  const [attempt, setAttempt] = useState(0);
  const scope = useMemo(() => ({ api, token, matchId, round, attempt }), [api, token, matchId, round, attempt]);
  const [loaded, setLoaded] = useState<{ scope: typeof scope; result: RoundResult } | null>(null);
  const result = loaded?.scope === scope && api.isCurrentToken(token) ? loaded.result : null;

  useLayoutEffect(() => loadRoundReplay(api, matchId, round, (result) => setLoaded({ scope, result })),
    [scope, api, matchId, round]);

  const picker = <Pills value={round} onChange={setRound} items={Array.from({ length: rounds }, (_, i) => ({ id: String(i + 1), label: String(i + 1) }))} />;
  return <>
    {picker}
    {!result && <Text style={s.muted}>{strings.loadingRound}</Text>}
    {result && "error" in result && <>
      {result.error === "missing" ? <Text style={s.muted}>{t("noReplay")}</Text>
        : result.error === "failed" ? <>
          <Text accessibilityRole="alert" style={s.error}>{strings.roundError}</Text>
          <Button title={t("retry")} onPress={() => setAttempt((n) => n + 1)} />
        </> : <Text accessibilityRole="alert" style={s.error}>{t(result.error)}</Text>}
    </>}
    {result && "data" in result && <RoundPlayback data={result.data} me={me} />}
  </>;
}

function RoundPlayback({ data, me }: { data: RoundData; me: ReplayProps["me"] }) {
  const { lang, t } = useApp();
  const strings = replayStrings[lang];
  const [cur, setCur] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState("2");
  const timeline = useMemo(() => killTimeline(data, strings.unknown), [data, strings.unknown]);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (state) => {
      if (state !== "active") setPlaying(false);
    });
    return () => subscription.remove();
  }, []);

  const total = Math.max(0, data.t[data.t.length - 1] - data.t[0]);
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      if (AppState.currentState === "active" || AppState.currentState === null) {
        setCur((v) => Math.min(total, v + data.tickrate * Number(speed) * 0.1));
      }
    }, 100);
    return () => clearInterval(timer);
  }, [playing, data, speed, total]);
  useEffect(() => { if (cur >= total) setPlaying(false); }, [cur, total]);

  const now = data.t[0] + cur;
  const hz = data.tickrate;
  const who = [...data.t_players, ...data.ct_players];
  const at = (id: string) => sampleAt(data.p[id] ?? [], cur, data.step);
  const clock = replayClock(cur, hz);
  const bombEnd = lastBombEnd(data.events, now);
  return (
    <>
      <RadarCanvas key={data.map} map={data.map} bounds={data.bounds!} label={replayStrings[lang].mapLabel}>
        {(P) => {
          const scale = P(1, 0)[0] - P(0, 0)[0];
          return <>
            {data.events.map((e, i) => {
              const age = (now - e.tick) / hz;
              if (age < 0) return null;
              const [x, y] = P(e.x, e.y);
              if (e.kind === "smoke" && now <= (e.end ?? e.tick + 18 * hz)) return <Circle key={i} cx={x} cy={y} r={144 * scale} fill="rgba(200,205,215,0.35)" stroke="rgba(220,225,235,0.7)" />;
              if (e.kind === "fire" && now <= (e.end ?? e.tick + 7 * hz)) return <Circle key={i} cx={x} cy={y} r={110 * scale} fill="rgba(249,115,22,0.4)" />;
              if ((e.kind === "flash" || e.kind === "he") && age <= 0.8) return <Circle key={i} cx={x} cy={y} r={200 * scale} fill="none" stroke={e.kind === "he" ? c.error : "#fff"} strokeWidth={2} />;
              if (e.kind === "plant" && e.tick > bombEnd) return <Rect key={i} x={x - 5} y={y - 5} width={10} height={10} fill={c.error} stroke="#fff" />;
              return null;
            })}
            {data.kills.map((k, i) => {
              const age = (now - k.tick) / hz;
              const a = k.attacker ? at(k.attacker) : null, v = at(k.victim);
              if (age < 0 || age > 1.5 || !a || !v) return null;
              const [x1, y1] = P(a[0], a[1]), [x2, y2] = P(v[0], v[1]);
              return <Line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke={c.error} strokeWidth={2} opacity={1 - age / 1.5} />;
            })}
            {who.map((id) => {
              const p = at(id);
              if (!p) return null;
              const [x, y] = P(p[0], p[1]);
              const color = data.t_players.includes(id) ? SIDE.T : SIDE.CT;
              const dead = p[3] <= 0;
              const yaw = (p[2] * Math.PI) / 180;
              return dead ? <SvgText key={id} x={x} y={y + 4} textAnchor="middle" fill={c.muted} fontSize={12}>×</SvgText> : [
                <Line key={`${id}d`} x1={x} y1={y} x2={x + 11 * Math.cos(yaw)} y2={y - 11 * Math.sin(yaw)} stroke={color} strokeWidth={2} />,
                <Circle key={id} cx={x} cy={y} r={6} fill={color} stroke={id === me ? "#fff" : "#0b1020"} strokeWidth={id === me ? 2.5 : 1} />,
                <SvgText key={`${id}n`} x={x} y={y - 10} textAnchor="middle" fill="#fff" fontSize={9}>{(data.names[id] ?? "").slice(0, 10)}</SvgText>,
              ];
            })}
          </>;
        }}
      </RadarCanvas>
      <View style={s.row}>
        <View style={{ flex: 1 }}><Button title={t(playing ? "pause" : "play")} onPress={() => { if (cur >= total) setCur(0); setPlaying(!playing); }} icon={playing ? <Pause size={16} color="#fff" /> : <Play size={16} color="#fff" />} /></View>
        <Text style={s.mono}>{clock}</Text>
      </View>
      <Pills value={speed} onChange={setSpeed} items={["1", "2", "4", "8"].map((v) => ({ id: v, label: `${v}×` }))} />
      <Pills value={String(Math.min(9, Math.round((cur / Math.max(total, 1)) * 9)))} onChange={(v) => { setPlaying(false); setCur((Number(v) / 9) * total); }}
        items={Array.from({ length: 10 }, (_, i) => ({ id: String(i), label: `${Math.round((i / 9) * 100)}%` }))} />
      {timeline.length > 0 && <View style={s.card}>
        <Text accessibilityRole="header" style={s.bold}>{strings.killTimeline}</Text>
        {timeline.map((kill, index) => <Pressable key={`${kill.tick}-${index}`} accessibilityRole="button"
          accessibilityLabel={`${kill.time} · ${kill.description}`} accessibilityHint={strings.seekKill}
          onPress={() => { setPlaying(false); setCur(replaySeek(kill.tick, data.t[0], total, hz)); }}
          style={({ pressed }) => [styles.timelineRow, pressed && { backgroundColor: c.elevated }]}>
          <Text style={s.mono}>{kill.time}</Text>
          <Text style={[s.text, { flex: 1 }]}>{kill.description}</Text>
        </Pressable>)}
      </View>}
    </>
  );
}

const styles = StyleSheet.create({
  timelineRow: { minHeight: 48, flexDirection: "row", alignItems: "center", paddingHorizontal: 8, gap: 12 },
  canvas: {
    width: "100%",
    maxWidth: 560,
    aspectRatio: 1,
    alignSelf: "center",
    borderRadius: 16,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: c.line,
    backgroundColor: "#0b1020",
  },
});
