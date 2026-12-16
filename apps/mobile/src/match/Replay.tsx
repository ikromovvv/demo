import { Pause, Play } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, Line, Rect, Text as SvgText } from "react-native-svg";
import type { Positions } from "../api";
import { projector, sampleAt } from "../logic";
import { Button, c, Pills, s, useApp } from "../ui";

const SIDE = { T: "#f59e0b", CT: "#22d3ee" };

export function Replay({ matchId, rounds, me }: { matchId: number; rounds: number; me: string | undefined }) {
  const { api, t } = useApp();
  const size = useWindowDimensions().width - 32;
  const [round, setRound] = useState("1");
  const [data, setData] = useState<Positions | null>(null);
  const [missing, setMissing] = useState(false);
  const [cur, setCur] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState("2");

  useEffect(() => {
    let dead = false;
    setData(null); setMissing(false); setCur(0); setPlaying(false);
    api.call<Positions>(`/matches/${matchId}/positions?round=${round}`).then((d) => { if (!dead) setData(d); }).catch(() => { if (!dead) setMissing(true); });
    return () => { dead = true; };
  }, [api, matchId, round]);

  const total = data?.t.length ? data.t[data.t.length - 1] - data.t[0] : 0;
  useEffect(() => {
    if (!playing || !data) return;
    const timer = setInterval(() => setCur((v) => Math.min(total, v + data.tickrate * Number(speed) * 0.1)), 100);
    return () => clearInterval(timer);
  }, [playing, data, speed, total]);
  useEffect(() => { if (cur >= total) setPlaying(false); }, [cur, total]);

  const picker = <Pills value={round} onChange={setRound} items={Array.from({ length: rounds }, (_, i) => ({ id: String(i + 1), label: String(i + 1) }))} />;
  if (missing || (data && !data.bounds)) return <>{picker}<Text style={s.muted}>{t("noReplay")}</Text></>;
  if (!data) return <>{picker}<Text style={s.muted}>…</Text></>;

  const P = projector(data.bounds!, size, 16);
  const scale = P(data.bounds![0] + 1, data.bounds![1])[0] - P(data.bounds![0], data.bounds![1])[0];
  const now = data.t[0] + cur;
  const hz = data.tickrate;
  const who = [...data.t_players, ...data.ct_players];
  const at = (id: string) => sampleAt(data.p[id] ?? [], cur, data.step);
  const clock = `${Math.floor(cur / hz / 60)}:${String(Math.floor((cur / hz) % 60)).padStart(2, "0")}`;
  return (
    <>
      {picker}
      <View style={{ borderRadius: 16, overflow: "hidden", borderWidth: 1, borderColor: c.line }}>
        <Svg width={size - 2} height={size - 2} viewBox={`0 0 ${size} ${size}`}>
          <Rect width={size} height={size} fill="#0b1020" />
          {[1, 2, 3, 4, 5, 6, 7].map((g) => <Line key={`v${g}`} x1={(size / 8) * g} y1={0} x2={(size / 8) * g} y2={size} stroke="#1f2a44" />)}
          {[1, 2, 3, 4, 5, 6, 7].map((g) => <Line key={`h${g}`} y1={(size / 8) * g} x1={0} y2={(size / 8) * g} x2={size} stroke="#1f2a44" />)}
          {data.events.map((e, i) => {
            const age = (now - e.tick) / hz;
            if (age < 0) return null;
            const [x, y] = P(e.x, e.y);
            if (e.kind === "smoke" && now <= (e.end ?? e.tick + 18 * hz)) return <Circle key={i} cx={x} cy={y} r={144 * scale} fill="rgba(200,205,215,0.35)" stroke="rgba(220,225,235,0.7)" />;
            if (e.kind === "fire" && now <= (e.end ?? e.tick + 7 * hz)) return <Circle key={i} cx={x} cy={y} r={110 * scale} fill="rgba(249,115,22,0.4)" />;
            if ((e.kind === "flash" || e.kind === "he") && age <= 0.8) return <Circle key={i} cx={x} cy={y} r={200 * scale} fill="none" stroke={e.kind === "he" ? c.error : "#fff"} strokeWidth={2} />;
            const over = data.events.some((o) => (o.kind === "defuse" || o.kind === "explode") && o.tick >= e.tick && o.tick <= now);
            if (e.kind === "plant" && !over) return <Rect key={i} x={x - 5} y={y - 5} width={10} height={10} fill={c.error} stroke="#fff" />;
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
        </Svg>
      </View>
      <View style={s.row}>
        <View style={{ flex: 1 }}><Button title={t(playing ? "pause" : "play")} onPress={() => { if (cur >= total) setCur(0); setPlaying(!playing); }} icon={playing ? <Pause size={16} color="#fff" /> : <Play size={16} color="#fff" />} /></View>
        <Text style={s.mono}>{clock}</Text>
      </View>
      <Pills value={speed} onChange={setSpeed} items={["1", "2", "4", "8"].map((v) => ({ id: v, label: `${v}×` }))} />
      <Pills value={String(Math.min(9, Math.round((cur / Math.max(total, 1)) * 9)))} onChange={(v) => { setPlaying(false); setCur((Number(v) / 9) * total); }}
        items={Array.from({ length: 10 }, (_, i) => ({ id: String(i), label: `${Math.round((i / 9) * 100)}%` }))} />
      <Text style={s.muted}>{t("noMapArt")}</Text>
    </>
  );
}
