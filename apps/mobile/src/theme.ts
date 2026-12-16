import { StyleSheet } from "react-native";

/* The website's design tokens (packages/design-system/tokens.css). */
export const c = {
  bg: "#0b0f1a", bar: "#0d1220", surface: "#151b2b", elevated: "#1e2638", line: "#2b3448", ink: "#f9fafb", muted: "#a1a1aa",
  primary: "#855cff", deep: "#6d28d9", cyan: "#22d3ee", success: "#10b981", warning: "#f59e0b", error: "#ef4444",
};

/* React Native picks a face by family name, not by fontWeight. */
export const F = {
  r: "Inter_400Regular", m: "Inter_500Medium", s: "Inter_600SemiBold", b: "Inter_700Bold", x: "Inter_800ExtraBold",
  mono: "JetBrainsMono_500Medium", monoB: "JetBrainsMono_700Bold",
};

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: c.bg },
  pad: { padding: 16, gap: 12, paddingBottom: 28 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24, gap: 12 },
  card: { backgroundColor: c.surface, borderRadius: 16, borderWidth: 1, borderColor: c.line, padding: 14, gap: 6 },
  row: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  h1: { color: c.ink, fontSize: 24, fontFamily: F.b },
  h2: { color: c.ink, fontSize: 17, fontFamily: F.b, marginTop: 4 },
  text: { color: c.ink, fontSize: 14, fontFamily: F.r },
  bold: { color: c.ink, fontSize: 15, fontFamily: F.s },
  muted: { color: c.muted, fontSize: 13, fontFamily: F.r },
  error: { color: c.error, fontSize: 14, fontFamily: F.r },
  mono: { color: c.ink, fontSize: 13, fontFamily: F.mono },
  input: { backgroundColor: c.surface, color: c.ink, borderColor: c.line, borderWidth: 1, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, fontFamily: F.r },
});
