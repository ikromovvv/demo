import { Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, Line, Polyline } from "react-native-svg";
import type { Point } from "../api";
import { mapLabel, show, trend } from "../logic";
import { c, F, Page, s, Stat, useApp } from "../ui";

function Trend({ series, pick, label, digits = 2 }: { series: Point[]; pick: (p: Point) => number | null; label: string; digits?: number }) {
  const w = useWindowDimensions().width - 62;
  const pts = series.filter((p) => pick(p) !== null);
  if (pts.length < 2) return null;
  const values = pts.map((p) => pick(p) as number);
  const xy = trend(values, w, 100, 8);
  const avg = values.reduce((a, b) => a + b, 0) / values.length;
  const avgY = trend([...values, avg], w, 100, 8).at(-1)!.y;
  return (
    <View style={s.card}>
      <View style={s.row}><Text style={s.bold}>{label}</Text><Text style={[s.mono, { color: c.muted }]}>{Math.min(...values).toFixed(digits)} – {Math.max(...values).toFixed(digits)}</Text></View>
      <Svg width={w} height={100} accessibilityLabel={`${label}: ${values.map((v) => v.toFixed(digits)).join(", ")}`}>
        <Line x1={8} x2={w - 8} y1={avgY} y2={avgY} stroke={c.line} strokeDasharray="4 4" />
        <Polyline fill="none" stroke={c.primary} strokeWidth={2} points={xy.map((q) => `${q.x},${q.y}`).join(" ")} />
        {xy.map((q, i) => <Circle key={pts[i].match_id} cx={q.x} cy={q.y} r={4} fill={pts[i].result === "win" ? c.success : pts[i].result === "loss" ? c.error : c.muted} />)}
      </Svg>
    </View>
  );
}

function delta(now: number | null, prev: number | null | undefined) {
  if (now === null || prev === null || prev === undefined || Math.abs(now - prev) < 0.005) return null;
  return <Text style={{ fontSize: 11, color: now > prev ? c.success : c.error, fontFamily: F.r }}>  {now > prev ? "▲" : "▼"}{Math.abs(now - prev).toFixed(2)}</Text>;
}

const grid = { flexDirection: "row", flexWrap: "wrap", gap: 12 } as const;
const pct = (v: number | null) => (v === null ? "–" : `${show(v, 1)}%`);

export function Analytics() {
  const { api, t } = useApp();
  return (
    <Page get={api.analytics} deps={[api]}>
      {(d) => {
        if (!d.available) return <View style={s.card}><Text style={s.muted}>{t("noData")}</Text></View>;
        const { last5, previous5 } = d.form;
        return (
          <>
            <Text style={s.h1}>{t("analytics")}</Text>
            <Text style={s.h2}>{t("form")}</Text>
            <Text style={s.muted}>{t(previous5 ? "formHelp" : "formNone")}</Text>
            <View style={grid}>
              <Stat value={show(last5.rating, 2)} label={t("rating")} hint={delta(last5.rating, previous5?.rating)} />
              <Stat value={show(last5.kd, 2)} label="K/D" hint={delta(last5.kd, previous5?.kd)} />
              <Stat value={show(last5.adr, 1)} label="ADR" hint={delta(last5.adr, previous5?.adr)} />
              <Stat value={pct(last5.kast_pct)} label="KAST" />
            </View>
            <Text style={s.h2}>{t("trends")}</Text>
            <Trend series={d.series} pick={(p) => p.rating} label={t("rating")} />
            <Trend series={d.series} pick={(p) => p.adr} label="ADR" digits={1} />
            <Trend series={d.series} pick={(p) => p.kd} label="K/D" />
            <Trend series={d.series} pick={(p) => p.hs_pct} label="HS %" digits={1} />
            <Text style={s.muted}>{t("legend")}</Text>
            <Text style={s.h2}>{t("career")} · {d.career.matches}</Text>
            <View style={grid}>
              <Stat value={pct(d.career.entry_success_pct)} label={t("entry")} />
              <Stat value={`${d.career.clutch_wins}/${d.career.clutch_attempts}`} label={t("clutch")} />
              <Stat value={show(d.career.utility_damage_per_round, 1)} label={t("util")} />
              <Stat value={pct(d.career.hs_pct)} label="HS %" />
            </View>
            <Text style={s.h2}>{t("maps")}</Text>
            {d.maps.map((m) => (
              <View key={m.map} style={s.card}>
                <View style={s.row}><Text style={s.bold}>{mapLabel(m.map)}</Text><Text style={s.muted}>{m.matches} · {show(m.win_rate)}% {t("winRate")}</Text></View>
                <Text style={[s.mono, { color: c.muted }]}>{t("rating")} {show(m.rating, 2)} · K/D {show(m.kd, 2)} · ADR {show(m.adr, 1)}</Text>
              </View>
            ))}
          </>
        );
      }}
    </Page>
  );
}
