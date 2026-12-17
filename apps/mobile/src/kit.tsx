/* Small form and layout pieces for the screens beyond the five tabs. */
import { ArrowLeft, ChevronRight } from "lucide-react-native";
import { useState, type ReactNode } from "react";
import { Alert, Platform, Pressable, Switch, Text, TextInput, View, type TextInputProps } from "react-native";
import { renderRequestErrorKey } from "./logic";
import { useNav } from "./nav";
import { c, s, useApp } from "./ui";

export function Head({ title }: { title: string }) {
  const { back } = useNav();
  const { t } = useApp();
  return (
    <View style={[s.row, { justifyContent: "flex-start" }]}>
      <Pressable accessibilityRole="button" accessibilityLabel={t("back")} onPress={back} hitSlop={10}><ArrowLeft size={22} color={c.ink} /></Pressable>
      <Text style={[s.h1, { flex: 1 }]} numberOfLines={1}>{title}</Text>
    </View>
  );
}

export function Field(props: TextInputProps & { label: string }) {
  return <TextInput accessibilityLabel={props.label} placeholder={props.label} placeholderTextColor={c.muted} autoCorrect={false} {...props} style={[s.input, props.style]} />;
}

export function Item({ title, sub, onPress, icon, right }: { title: string; sub?: string; onPress?: () => void; icon?: ReactNode; right?: ReactNode }) {
  return (
    <Pressable accessibilityRole={onPress ? "button" : undefined} disabled={!onPress} onPress={onPress} style={[s.card, s.row, { justifyContent: "flex-start" }]}>
      {icon}
      <View style={{ flex: 1, gap: 2 }}><Text style={s.bold}>{title}</Text>{!!sub && <Text style={s.muted}>{sub}</Text>}</View>
      {right ?? (onPress && <ChevronRight size={18} color={c.muted} />)}
    </Pressable>
  );
}

export function Link({ title, onPress, danger }: { title: string; onPress: () => void; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} hitSlop={8} style={{ paddingVertical: 6, paddingHorizontal: 4 }}>
      <Text style={[s.bold, { fontSize: 13, color: danger ? c.error : c.primary }]}>{title}</Text>
    </Pressable>
  );
}

export function Toggle({ label, value, onChange, disabled }: { label: string; value: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <View style={s.row}>
      <Text style={[s.text, { flex: 1 }]}>{label}</Text>
      <Switch accessibilityLabel={label} value={value} onValueChange={onChange} disabled={disabled} trackColor={{ true: c.primary, false: c.line }} thumbColor="#fff" />
    </View>
  );
}

/** Ask before something that cannot be undone. */
export function confirm(title: string, yes: string, no: string, run: () => void) {
  if (Platform.OS === "web") { if (window.confirm(title)) run(); return; }
  Alert.alert(title, undefined, [{ text: no, style: "cancel" }, { text: yes, style: "destructive", onPress: run }]);
}

/** Run a change, show the server's message if it refuses, then reload. */
export function useAction() {
  const { t } = useApp();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = (action: () => Promise<unknown>, then?: () => void) => {
    setBusy(true); setError("");
    action().then(() => then?.()).catch((e: Error) => {
      const key = renderRequestErrorKey(e);
      setError(key ? t(key) : "status" in e ? e.message : t("offline"));
    }).finally(() => setBusy(false));
  };
  return { run, busy, note: error ? <Text accessibilityRole="alert" style={s.error}>{error}</Text> : null };
}
