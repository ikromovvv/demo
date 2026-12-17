import { Pressable, StyleSheet, Text, View } from "react-native";
import { HUD_PALETTES, type HudPalette } from "./logic";
import { c, s, useApp } from "./ui";

const swatches: Record<HudPalette, readonly [string, string]> = {
  default: ["#FFC667", "#64DDFF"],
  mint: ["#4DE3B1", "#F9A8D4"],
  sunset: ["#7DD3FC", "#FF9966"],
};

export function HudPalettePicker({ value = "default", available, disabled, onChange }: {
  value?: HudPalette; available: boolean; disabled: boolean; onChange: (value: HudPalette) => void;
}) {
  const { t } = useApp();
  return <View style={styles.field}>
    <Text style={s.bold}>{t("hud.palette")}</Text>
    <View style={styles.choices}>
      {HUD_PALETTES.filter((id) => available || id === "default" || id === value).map((id) => {
        const selected = value === id;
        const inaccessible = disabled || (!available && id !== "default");
        return <Pressable key={id} accessibilityRole="radio" accessibilityState={{ checked: selected, disabled: inaccessible }}
          disabled={inaccessible} onPress={() => onChange(id)}
          style={[styles.choice, selected && styles.selected]}>
          <View style={styles.swatches} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
            {swatches[id].map((color) => <View key={color} style={[styles.dot, { backgroundColor: color }]} />)}
          </View>
          <Text style={selected ? s.bold : s.text}>{t(`hud.palette.${id}`)}</Text>
        </Pressable>;
      })}
    </View>
    {!available && <Text style={s.muted}>{t("hud.paletteAgent")}</Text>}
  </View>;
}

const styles = StyleSheet.create({
  field: { gap: 8 },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  choice: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 44, paddingHorizontal: 12,
    borderRadius: 12, borderWidth: 1, borderColor: c.line },
  selected: { borderColor: c.cyan },
  swatches: { flexDirection: "row", gap: 3 },
  dot: { width: 9, height: 9, borderRadius: 5 },
});
