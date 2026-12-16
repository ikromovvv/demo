import { Text, View } from "react-native";
import Svg, { Defs, Line, LinearGradient, Polygon, Stop, Text as SvgText } from "react-native-svg";
import { radar, takeaways, type PlayerNumbers } from "./logic";
import { c, F, s, useApp } from "./ui";

export function Profile({ player, lobby }: { player: PlayerNumbers; lobby: PlayerNumbers[] }) {
  const { t } = useApp();
  const axes = radar(player);
  const cx = 150, cy = 115, R = 82;
  const pt = (i: number, r: number): [number, number] => { const a = -Math.PI / 2 + (i * 2 * Math.PI) / axes.length; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; };
  const poly = (r: (i: number) => number) => axes.map((_, i) => pt(i, r(i)).join(",")).join(" ");
  const found = takeaways(player, lobby);
  return (
    <>
      <View style={s.card}>
        <Text style={s.bold}>{t("performance")}</Text>
        <Svg width="100%" height={230} viewBox="0 0 300 230">
          <Defs><LinearGradient id="radar" x1="0" y1="0" x2="1" y2="1"><Stop offset="0" stopColor="#22D3EE" stopOpacity="0.55" /><Stop offset="1" stopColor="#855CFF" stopOpacity="0.55" /></LinearGradient></Defs>
          {[0.25, 0.5, 0.75, 1].map((f) => <Polygon key={f} points={poly(() => R * f)} fill="none" stroke={c.line} />)}
          {axes.map((a, i) => <Line key={a.key} x1={cx} y1={cy} x2={pt(i, R)[0]} y2={pt(i, R)[1]} stroke={c.line} />)}
          <Polygon points={poly((i) => R * axes[i].share)} fill="url(#radar)" stroke={c.primary} strokeWidth={2} />
          {axes.map((a, i) => <SvgText key={a.key} x={pt(i, R + 20)[0]} y={pt(i, R + 20)[1] + 4} textAnchor="middle" fill={c.muted} fontSize={11}>{t(`rd.${a.key}`)}</SvgText>)}
        </Svg>
      </View>
      <View style={s.card}>
        <Text style={s.bold}>{t("takeaways")} <Text style={s.muted}>· {t("ruleBased")}</Text></Text>
        {found.length === 0 && <Text style={s.muted}>{t("noTake")}</Text>}
        {found.map((x) => (
          <View key={x.key} style={{ borderLeftWidth: 3, borderColor: x.tone === "good" ? c.success : c.warning, paddingLeft: 10, marginTop: 4 }}>
            <Text style={[s.text, { fontFamily: F.s }]}>{t(`ins.${x.key}`)}</Text>
            <Text style={s.muted}>{t(`insEv.${x.key}`, x.vars)}</Text>
          </View>
        ))}
      </View>
    </>
  );
}
