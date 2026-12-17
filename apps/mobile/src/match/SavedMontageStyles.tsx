import { useEffect, useRef, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import type { Key } from "../i18n";
import { confirm, Field } from "../kit";
import { drop, load, save } from "../store";
import { loadNativePresets, saveNativePresets } from "./nativePresetStorage";
import { Button, c, s, useApp } from "../ui";
import {
  addMontagePreset, MAX_MONTAGE_PRESET_NAME, readMontagePresets, removeMontagePreset,
  type MontagePreset, type MontagePresetSettings,
} from "./montagePresets";

// A close and reopen can remount this component while native storage is still writing.
let storageQueue: Promise<unknown> = Promise.resolve();
function withPresetStorage<T>(action: () => Promise<T>): Promise<T> {
  const result = storageQueue.then(action);
  storageQueue = result.catch(() => {});
  return result;
}

async function readPresets(storageKey: string) {
  if (Platform.OS === "web") return readMontagePresets(window.localStorage.getItem(storageKey));
  return loadNativePresets({ load, save, drop }, storageKey);
}

async function writePresets(storageKey: string, presets: MontagePreset[]) {
  if (Platform.OS === "web") {
    if (presets.length) window.localStorage.setItem(storageKey, JSON.stringify(presets));
    else window.localStorage.removeItem(storageKey);
    return;
  }
  await saveNativePresets({ load, save, drop }, storageKey, presets);
}

const presetErrors: Record<"invalid" | "duplicate" | "limit", Key> = {
  invalid: "m.saved.invalid", duplicate: "m.saved.duplicate", limit: "m.saved.limit",
};

export function MontagePresets({ storageKey, options, disabled, onApply }: {
  storageKey: string; options: MontagePresetSettings; disabled: boolean; onApply: (settings: MontagePresetSettings) => void;
}) {
  const { t } = useApp();
  const [expanded, setExpanded] = useState(false);
  const [presets, setPresets] = useState<MontagePreset[] | null>(null);
  const [readAttempt, setReadAttempt] = useState(0);
  const [name, setName] = useState("");
  const [error, setError] = useState<Key | null>(null);
  const [notice, setNotice] = useState<Key | null>(null);
  const [saving, setSaving] = useState(false);
  const writing = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (!expanded) return;
    let active = true;
    setError(null);
    void withPresetStorage(() => readPresets(storageKey)).then((entries) => {
      if (active) setPresets(entries);
    }, () => {
      if (active) { setPresets(null); setError("m.saved.storageError"); }
    });
    return () => { active = false; };
  }, [expanded, readAttempt, storageKey]);

  const blocked = disabled || saving;
  const change = async (action: (entries: MontagePreset[]) => { presets: MontagePreset[] } | { error: keyof typeof presetErrors },
    success: "m.saved.saved" | "m.saved.deleted") => {
    if (!mounted.current || writing.current || blocked || !presets) return;
    writing.current = true;
    setSaving(true);
    setNotice(null);
    setError(null);
    try {
      const next = await withPresetStorage(async () => {
        const result = action(await readPresets(storageKey));
        if ("presets" in result) await writePresets(storageKey, result.presets);
        return result;
      });
      if ("error" in next) {
        if (mounted.current) setError(presetErrors[next.error]);
        return;
      }
      if (!mounted.current) return;
      setPresets(next.presets);
      setNotice(success);
      if (success === "m.saved.saved") setName("");
    } catch {
      if (mounted.current) setError("m.saved.storageError");
    } finally {
      writing.current = false;
      if (mounted.current) setSaving(false);
    }
  };

  return (
    <View style={styles.section}>
      <Button title={t(expanded ? "m.saved.hide" : "m.saved.show")} quiet disabled={blocked}
        onPress={() => {
          setNotice(null);
          setPresets(null);
          setExpanded(!expanded);
        }} />
      {expanded && <>
        <Text style={s.muted}>{t("m.saved.local")}</Text>
        {presets?.map((entry) => (
          <View key={entry.name} style={styles.row}>
            <Text style={styles.name}>{entry.name}</Text>
            <Pressable accessibilityRole="button" accessibilityLabel={t("m.saved.applyName", { name: entry.name })}
              disabled={blocked} style={[styles.action, blocked && styles.disabled]} onPress={() => {
                onApply(entry.settings);
                setError(null);
                setNotice("m.saved.applied");
              }}>
              <Text style={[s.bold, styles.apply]}>{t("m.saved.apply")}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={t("m.saved.remove", { name: entry.name })}
              disabled={blocked} style={[styles.action, blocked && styles.disabled]} onPress={() => {
                confirm(t("m.saved.remove", { name: entry.name }), t("m.saved.delete"), t("close"),
                  () => void change((entries) => ({ presets: removeMontagePreset(entries, entry.name) }), "m.saved.deleted"));
              }}>
              <Text style={[s.bold, styles.remove]}>{t("m.saved.delete")}</Text>
            </Pressable>
          </View>
        ))}
        {presets && <>
          <Field label={t("m.saved.name")} value={name} maxLength={MAX_MONTAGE_PRESET_NAME} editable={!blocked}
            onChangeText={(value) => { setName(value); setError(null); setNotice(null); }} />
          <Button title={t("m.saved.save")} disabled={blocked || !name.trim()}
            onPress={() => void change((entries) => addMontagePreset(entries, name, options), "m.saved.saved")} />
        </>}
        {error && <Text accessibilityRole="alert" style={s.error}>{t(error)}</Text>}
        {!presets && error && <Button title={t("retry")} quiet disabled={blocked} onPress={() => setReadAttempt((attempt) => attempt + 1)} />}
        {!presets && !error && <Text accessibilityLiveRegion="polite" style={s.muted}>{t("m.saved.loading")}</Text>}
        {notice && <Text accessibilityLiveRegion="polite" style={s.muted}>{t(notice)}</Text>}
      </>}
    </View>
  );
}

const styles = StyleSheet.create({
  section: { borderTopWidth: 1, borderColor: c.line, paddingTop: 12, gap: 8 },
  row: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 4 },
  name: { ...s.bold, flex: 1, minWidth: 72 },
  action: { minHeight: 44, minWidth: 44, justifyContent: "center", paddingHorizontal: 6 },
  apply: { color: c.cyan },
  remove: { color: c.error },
  disabled: { opacity: 0.6 },
});
