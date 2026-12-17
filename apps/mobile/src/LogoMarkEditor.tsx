import { useMemo, useState } from "react";
import { Pressable, Text, View } from "react-native";
import Svg, { Path } from "react-native-svg";
import {
  fillLogoCell, LOGO_COLORS, LOGO_GRID_SIZE, logoMarkPath, readLogoMark, toggleLogoCell, writeLogoMark,
} from "./logoMark";
import { Button, c, s, useApp } from "./ui";

const rowCount = Array.from({ length: LOGO_GRID_SIZE }, (_, i) => i);
const colorLabels = ["logo.white", "logo.cyan", "logo.gold", "logo.pink", "logo.green"] as const;

export function LogoMarkEditor({ value, disabled, available, onChange }: {
  value?: string; disabled: boolean; available: boolean; onChange: (value: string) => void;
}) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  const [precise, setPrecise] = useState(false);
  const [cursor, setCursor] = useState(0);
  const [draftColor, setDraftColor] = useState<string>(LOGO_COLORS[0]);
  const { color: storedColor, bits } = useMemo(() => readLogoMark(value), [value]);
  const color = value ? storedColor : draftColor;
  const path = useMemo(() => logoMarkPath(bits), [bits]);
  const active = open && available;
  const cellStyle = { flex: 1, aspectRatio: 1, borderWidth: 0.5, borderColor: c.line } as const;
  const toggle = (cell: number) => onChange(writeLogoMark(color, toggleLogoCell(bits, cell)));
  if (!value && !available) return null;

  return <View style={{ gap: 8 }}>
    <Button quiet title={t(active ? "logo.hide" : "logo.draw")} onPress={() => setOpen(!open)} disabled={disabled || !available} />
    {value && <View accessible accessibilityLabel={t("logo.preview")} style={{ width: 48, height: 48, backgroundColor: c.line, borderRadius: 8, padding: 3 }}>
      <Svg width={42} height={42} viewBox="0 0 48 48" accessible={false}>
        <Path fill={"#" + color} d={path} />
      </Svg>
    </View>}
    {(active || value) && <Text style={s.muted}>{t("logo.rights")}</Text>}
    {value && !available && <Text accessibilityLiveRegion="polite" style={s.muted}>{t("logo.agent")}</Text>}
    {active && <>
      <View style={{ maxWidth: 352, backgroundColor: c.line }}>
        <View pointerEvents="none" style={{ position: "absolute", width: "100%", height: "100%" }}>
          <Svg width="100%" height="100%" viewBox="0 0 48 48" accessible={false}><Path fill={"#" + color} d={path} /></Svg>
        </View>
        <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          {rowCount.map((row) => <View key={row} style={{ flexDirection: "row" }}>
            {rowCount.map((col) => {
              const cell = row * LOGO_GRID_SIZE + col;
              return <Pressable key={col} accessible={false} focusable={false} disabled={disabled}
                onPress={() => { setCursor(cell); toggle(cell); }}
                style={[cellStyle, precise && cursor === cell && { borderWidth: 2, borderColor: c.cyan }]} />;
            })}
          </View>)}
        </View>
      </View>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
        {LOGO_COLORS.map((choice, index) => <Pressable key={choice} accessibilityRole="radio"
          accessibilityLabel={t(colorLabels[index])} accessibilityState={{ checked: color === choice, disabled }}
          disabled={disabled} onPress={() => {
            setDraftColor(choice);
            if (value && choice !== color) onChange(writeLogoMark(choice, bits));
          }}
          style={{ width: 44, height: 44, borderRadius: 10, borderWidth: color === choice ? 3 : 1, borderColor: color === choice ? c.cyan : c.line, backgroundColor: "#" + choice }} />)}
      </View>
      <Button quiet title={t(precise ? "logo.hidePrecise" : "logo.precise")} disabled={disabled} onPress={() => setPrecise(!precise)} />
      {precise && <>
        <Text accessibilityLiveRegion="polite" style={s.muted}>{t("logo.cell", {
          row: Math.floor(cursor / LOGO_GRID_SIZE) + 1, col: cursor % LOGO_GRID_SIZE + 1,
        })}</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
          <Button quiet title={t("logo.up")} disabled={disabled || cursor < LOGO_GRID_SIZE} onPress={() => setCursor(cursor - LOGO_GRID_SIZE)} />
          <Button quiet title={t("logo.down")} disabled={disabled || cursor >= LOGO_GRID_SIZE * (LOGO_GRID_SIZE - 1)} onPress={() => setCursor(cursor + LOGO_GRID_SIZE)} />
          <Button quiet title={t("logo.left")} disabled={disabled || cursor % LOGO_GRID_SIZE === 0} onPress={() => setCursor(cursor - 1)} />
          <Button quiet title={t("logo.right")} disabled={disabled || cursor % LOGO_GRID_SIZE === LOGO_GRID_SIZE - 1} onPress={() => setCursor(cursor + 1)} />
          <Button quiet title={t(fillLogoCell(bits, cursor) ? "logo.erase" : "logo.paint")} disabled={disabled} onPress={() => toggle(cursor)} />
        </View>
      </>}
    </>}
    {value && <Button quiet title={t("logo.clear")} disabled={disabled} onPress={() => onChange("")} />}
  </View>;
}
