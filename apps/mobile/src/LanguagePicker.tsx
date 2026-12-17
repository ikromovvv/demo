import { useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import type { Lang } from "./i18n";
import { enabledLanguages, languageNames } from "./locale";
import { c, F, s } from "./theme";

const pickerCopy = {
  en: { title: "Language", close: "Close" },
  uz: { title: "Til", close: "Yopish" },
  es: { title: "Idioma", close: "Cerrar" },
  tr: { title: "Dil", close: "Kapat" },
  ru: { title: "Язык", close: "Закрыть" },
  pt: { title: "Idioma", close: "Fechar" },
  de: { title: "Sprache", close: "Schließen" },
  fr: { title: "Langue", close: "Fermer" },
} satisfies Record<Lang, { title: string; close: string }>;

export function LanguagePicker({ lang, onChange }: { lang: Lang; onChange: (value: Lang) => void }) {
  const [open, setOpen] = useState(false);
  const copy = pickerCopy[lang];
  const close = () => setOpen(false);

  return <>
    <Pressable accessibilityRole="button" accessibilityLabel={`${copy.title}. ${languageNames[lang]}`}
      accessibilityState={{ expanded: open }} hitSlop={6} style={styles.trigger} onPress={() => setOpen(true)}>
      <Text style={{ color: c.ink, fontFamily: F.s }}>{lang.toUpperCase()}</Text>
    </Pressable>
    <Modal visible={open} transparent animationType="none" onRequestClose={close}>
      <View style={styles.overlay}>
        <View style={[s.card, styles.panel]} accessibilityViewIsModal>
          <Text style={s.h2} accessibilityRole="header">{copy.title}</Text>
          <ScrollView style={styles.options} keyboardShouldPersistTaps="handled">
            {enabledLanguages.map((value) => (
              <Pressable key={value} accessibilityLanguage={value} accessibilityRole="radio" accessibilityState={{ checked: value === lang }}
                style={styles.option} onPress={() => { onChange(value); close(); }}>
                <Text style={[s.bold, { color: value === lang ? c.primary : c.ink }]}>{languageNames[value]}</Text>
                {value === lang && <Text style={{ color: c.primary }} accessible={false}>✓</Text>}
              </Pressable>
            ))}
          </ScrollView>
          <Pressable accessibilityRole="button" style={styles.option} onPress={close}>
            <Text style={s.muted}>{copy.close}</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  </>;
}

const styles = StyleSheet.create({
  trigger: { borderWidth: 1, borderColor: c.line, borderRadius: 999, minHeight: 34, minWidth: 42, alignItems: "center", justifyContent: "center" },
  overlay: { flex: 1, justifyContent: "center", alignItems: "center", padding: 16, backgroundColor: "#0009" },
  panel: { width: "100%", maxWidth: 320, maxHeight: "100%" },
  options: { flexGrow: 0, flexShrink: 1 },
  option: { minHeight: 44, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12 },
});
