import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import type { Api, Me } from "./api";
import type { Key } from "./i18n";

export const c = { bg: "#0b0f1a", card: "#161c2e", line: "#283049", ink: "#eef0f8", muted: "#8b92ab", primary: "#8b5cf6", good: "#34d399", bad: "#f87171" };

export const Ctx = createContext<{ api: Api; me: Me; t: (k: Key, v?: Record<string, string | number>) => string } | null>(null);
export const useApp = () => useContext(Ctx)!;

/** Load once (and again on demand), showing a spinner, the error with a retry, or the data. */
export function Load<T>({ get, deps, children }: { get: () => Promise<T>; deps: unknown[]; children: (data: T, reload: () => void) => ReactNode }) {
  const { t } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const run = useCallback(() => { setErr(""); get().then(setData).catch((e: Error) => setErr(e.name === "ApiError" || "status" in e ? e.message : t("offline"))); }, deps);
  useEffect(() => { run(); }, [run]);
  if (err) return <View style={s.center}><Text style={s.error}>{err}</Text><Button title={t("retry")} onPress={run} quiet /></View>;
  if (data === null) return <View style={s.center}><ActivityIndicator color={c.primary} /></View>;
  return <>{children(data, run)}</>;
}

export function Button({ title, onPress, quiet, disabled }: { title: string; onPress: () => void; quiet?: boolean; disabled?: boolean }) {
  return (
    <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress}
      style={({ pressed }) => [s.button, quiet && s.quiet, (pressed || disabled) && { opacity: 0.6 }]}>
      <Text style={s.buttonText}>{title}</Text>
    </Pressable>
  );
}

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: c.bg },
  pad: { padding: 16, gap: 10 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24, gap: 12 },
  card: { backgroundColor: c.card, borderRadius: 14, borderWidth: 1, borderColor: c.line, padding: 14, gap: 4 },
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  title: { color: c.ink, fontSize: 22, fontWeight: "700" },
  text: { color: c.ink, fontSize: 15 },
  bold: { color: c.ink, fontSize: 16, fontWeight: "700" },
  muted: { color: c.muted, fontSize: 13 },
  error: { color: c.bad, fontSize: 14 },
  num: { color: c.ink, fontSize: 14, width: 42, textAlign: "right", fontVariant: ["tabular-nums"] },
  input: { backgroundColor: c.card, color: c.ink, borderColor: c.line, borderWidth: 1, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16 },
  button: { backgroundColor: c.primary, borderRadius: 12, paddingVertical: 12, paddingHorizontal: 18, alignItems: "center", minHeight: 44 },
  quiet: { backgroundColor: "transparent", borderWidth: 1, borderColor: c.line },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
});
