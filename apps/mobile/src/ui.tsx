import { LinearGradient } from "expo-linear-gradient";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentRef, type ReactNode, type Ref } from "react";
import { AppState, ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Defs, G, LinearGradient as SvgGradient, Path, Rect, Stop } from "react-native-svg";
import type { Api, Me } from "./api";
import type { Key, Lang } from "./i18n";
import { subscribeLive, type LiveTopic } from "./live";
import { createLiveRefresh } from "./liveRefresh";
import { c, F, s } from "./theme";
import type { regionalFormats } from "./regional";

export { c, F, s };
export const Ctx = createContext<{ api: Api; me: Me; t: (k: Key, v?: Record<string, string | number>) => string; openMatch: (id: number) => void;
  lang: Lang; regional: ReturnType<typeof regionalFormats>; setRegionalProfile: (profile: Me, credential: string | null) => boolean; setToken: (token: string) => void } | null>(null);
export const useApp = () => useContext(Ctx)!;

export function useScreenRefresh(api: Api, kinds: readonly LiveTopic[], refresh: () => void, wait: number) {
  const token = api.token;
  useEffect(() => {
    if (!kinds.length && !wait) return;
    const foreground = () => {
      if (api.isCurrentToken(token) && (AppState.currentState === "active" || AppState.currentState === null)) refresh();
    };
    const cleanups = kinds.map((kind) => subscribeLive(api, kind, foreground));
    const timer = wait ? setInterval(foreground, wait) : undefined;
    const back = AppState.addEventListener("change", (state) => {
      if (state === "active" && api.isCurrentToken(token)) refresh();
    });
    return () => {
      cleanups.forEach((cleanup) => cleanup());
      clearInterval(timer);
      back.remove();
    };
  }, [api, token, kinds, refresh, wait]);
}

const NO_LIVE: readonly LiveTopic[] = [];

/** Load once and refresh on demand, on live hints or at the optional polling interval. */
export function Page<T>({ get, deps, children, inline, every, live = NO_LIVE, scrollRef }: {
  get: (signal: AbortSignal) => Promise<T>; deps: unknown[]; children: (data: T, reload: () => void) => ReactNode; inline?: boolean;
  every?: (data: T) => number; live?: readonly LiveTopic[]; scrollRef?: Ref<ComponentRef<typeof ScrollView>>;
}) {
  const { api, t } = useApp();
  const token = api.token;
  const read = useCallback(get, deps);
  const scope = useMemo(() => ({ read, api, token }), [read, api, token]);
  const requests = useRef<{ scope: typeof scope; refresh: (showError?: boolean) => void } | null>(null);
  const [result, setResult] = useState<{ scope: typeof scope; data: T | null; err: string } | null>(null);
  const current = result?.scope === scope ? result : null;
  const data = current?.data ?? null;
  const err = current?.err ?? "";
  const scopedReload = useCallback((showError: boolean) => {
    const request = requests.current;
    if (request?.scope !== scope || !api.isCurrentToken(token)) return;
    if (showError) setResult((previous) => previous?.scope === scope && previous.err
      ? { ...previous, err: "" } : previous);
    request.refresh(showError);
  }, [scope, api, token]);
  const run = useCallback(() => scopedReload(true), [scopedReload]);
  const quiet = useCallback(() => scopedReload(false), [scopedReload]);

  useEffect(() => {
    const { api, read, token } = scope;
    const loader = createLiveRefresh(read, () => api.isCurrentToken(token), {
      accept: (data) => setResult({ scope, data, err: "" }),
      reject: (error) => {
        const err = error instanceof Error && "status" in error ? error.message : t("offline");
        setResult({ scope, data: null, err });
      },
    });
    const request = { scope, refresh: loader.refresh };
    requests.current = request;
    loader.refresh(true);
    return () => {
      loader.close();
      if (requests.current === request) requests.current = null;
    };
  }, [scope, t]);

  const wait = data !== null && every ? every(data) : 0;
  useScreenRefresh(api, live, quiet, wait);
  if (err) return <View style={s.center}><Text style={s.error}>{err}</Text><Button title={t("retry")} onPress={run} quiet /></View>;
  if (data === null) return <View style={s.center}><ActivityIndicator color={c.primary} /></View>;
  if (inline) return <>{children(data, run)}</>;
  return <ScrollView ref={scrollRef} keyboardShouldPersistTaps="handled" contentContainerStyle={s.pad} refreshControl={<RefreshControl refreshing={false} onRefresh={run} tintColor={c.primary} />}>{children(data, run)}</ScrollView>;
}

export function Button({ title, onPress, quiet, disabled, icon, compact }: { title: string; onPress: () => void; quiet?: boolean; disabled?: boolean; icon?: ReactNode; compact?: boolean }) {
  const body = <View style={u.buttonBody}>{icon}<Text style={[u.buttonText, compact && { fontSize: 13 }]}>{title}</Text></View>;
  return (
    <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={({ pressed }) => [(pressed || disabled) && { opacity: 0.6 }]}>
      {quiet ? <View style={[u.button, u.quiet, compact && u.compact]}>{body}</View>
        : <LinearGradient colors={["#9673ff", "#7446f5"]} style={[u.button, u.primary, compact && u.compact]}>{body}</LinearGradient>}
    </Pressable>
  );
}

/** The site's card with a cyan-to-violet edge. */
export function Glow({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <LinearGradient colors={["rgba(34,211,238,0.55)", "rgba(133,92,255,0.55)", "rgba(43,52,72,0.6)"]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={{ borderRadius: 16, padding: 1 }}>
      <View style={[{ backgroundColor: c.surface, borderRadius: 15, padding: 18, overflow: "hidden", gap: 10 }, style]}>{children}</View>
    </LinearGradient>
  );
}

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 256 256">
      <Defs>
        <SvgGradient id="mark" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor="#22D3EE" /><Stop offset="0.48" stopColor="#855CFF" /><Stop offset="1" stopColor="#6D28D9" />
        </SvgGradient>
      </Defs>
      <Path d="M45 42 Q45 28 61 37 L202 111 Q224 124 202 139 L61 219 Q45 228 45 212 Z" fill="url(#mark)" />
      <Path d="M93 91 L157 128 L93 165 Z" fill="#0B0F1A" />
      <Path d="M109 76 L177 115 Q195 127 177 139 L109 179" fill="none" stroke="#F9FAFB" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

const TINT: Record<string, [string, string]> = {
  de_dust2: ["#7c5a2a", "#2a1d5c"], de_mirage: ["#8a5a2b", "#1e3a5f"], de_inferno: ["#7a2e1f", "#3b1c5c"], de_anubis: ["#2f6b5a", "#2a1d5c"],
  de_nuke: ["#3a5f7a", "#1b2340"], de_ancient: ["#3f6b2f", "#1e2b3f"], de_overpass: ["#4a5f6b", "#2a1d5c"], de_train: ["#5a4a3a", "#1e2b3f"],
};

/** The site's own abstract map art (no Valve assets). Fills its parent. */
export function MapBackdrop({ map }: { map: string }) {
  const [a, b] = TINT[map] ?? ["#2a1d5c", "#0e3a47"];
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      <LinearGradient colors={[a, b, c.bg]} locations={[0, 0.55, 1]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={StyleSheet.absoluteFill} />
      <Svg viewBox="0 0 800 220" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" opacity={0.4}>
        <G fill="none" stroke="#F9FAFB" strokeOpacity={0.25} strokeWidth="3">
          <Path d="M40 200 L40 110 L160 110 L160 40 L360 40 L360 90 L560 90 L560 20 L760 20 L760 200 Z" />
          <Path d="M160 110 L260 110 L260 200" /><Path d="M360 90 L360 150 L470 150 L470 200" /><Path d="M560 90 L640 90 L640 150" />
        </G>
        <Rect x="200" y="60" width="60" height="30" fill="#F9FAFB" fillOpacity={0.08} /><Rect x="600" y="40" width="80" height="30" fill="#F9FAFB" fillOpacity={0.08} />
      </Svg>
    </View>
  );
}

/** A number with its label, as on the site's stat cards. */
export function Stat({ icon, color, value, label, hint }: { icon?: ReactNode; color?: string; value: string; label: string; hint?: ReactNode }) {
  return (
    <View style={[s.card, u.stat]}>
      {icon && <View style={[u.statIcon, { backgroundColor: `${color}1a`, borderColor: `${color}4d` }]}>{icon}</View>}
      <View style={{ flexShrink: 1 }}>
        <Text style={u.statValue} numberOfLines={1} adjustsFontSizeToFit>{value}{hint}</Text>
        <Text style={s.muted}>{label}</Text>
      </View>
    </View>
  );
}

export function Tag({ label, color }: { label: string; color: string }) {
  return <View style={[u.tag, { backgroundColor: `${color}26`, borderColor: `${color}66` }]}><Text style={[u.tagText, { color }]}>{label}</Text></View>;
}

export function Pills<K extends string>({ items, value, onChange, accent }: { items: { id: K; label: string }[]; value: K; onChange: (k: K) => void; accent?: string }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
      {items.map((i) => (
        <Pressable key={i.id} accessibilityRole="tab" accessibilityState={{ selected: value === i.id }} onPress={() => onChange(i.id)}
          style={[u.pill, value === i.id && (accent ? { backgroundColor: `${accent}26`, borderColor: accent } : { backgroundColor: c.primary, borderColor: c.primary })]}>
          <Text style={{ color: value === i.id ? (accent ?? "#fff") : c.muted, fontFamily: F.s, fontSize: 13 }}>{i.label}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

const u = StyleSheet.create({
  button: { borderRadius: 12, paddingVertical: 12, paddingHorizontal: 18, alignItems: "center", justifyContent: "center", minHeight: 46 },
  primary: { borderWidth: 1, borderColor: "rgba(133,92,255,0.6)", shadowColor: c.primary, shadowOpacity: 0.6, shadowRadius: 14, shadowOffset: { width: 0, height: 6 }, elevation: 6 },
  quiet: { borderWidth: 1, borderColor: c.line },
  compact: { minHeight: 34, paddingVertical: 6, paddingHorizontal: 14, borderRadius: 10 },
  buttonBody: { flexDirection: "row", alignItems: "center", gap: 8 },
  buttonText: { color: "#fff", fontFamily: F.s, fontSize: 15 },
  stat: { flexGrow: 1, flexBasis: "45%", flexDirection: "row", alignItems: "center", gap: 12 },
  statIcon: { width: 42, height: 42, borderRadius: 12, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  statValue: { color: c.ink, fontFamily: F.monoB, fontSize: 20 },
  tag: { borderRadius: 6, borderWidth: 1, paddingHorizontal: 6, paddingVertical: 1 },
  tagText: { fontFamily: F.b, fontSize: 10 },
  pill: { borderRadius: 999, borderWidth: 1, borderColor: c.line, paddingHorizontal: 14, paddingVertical: 8 },
});
