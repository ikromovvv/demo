import { ChevronDown, ChevronUp } from "lucide-react-native";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { RoundCoachAnalysis } from "../api";
import { c, s, useApp } from "../ui";
import { roundEventTime, selectedRoundAnalysis } from "./roundCoachData";

export function RoundCoach({ rounds }: { rounds?: RoundCoachAnalysis[] }) {
  const { t, lang } = useApp();
  const [selected, setSelected] = useState<number | null>(null);
  const [expanded, setExpanded] = useState(false);
  if (!rounds?.length) return null;
  const analysis = selectedRoundAnalysis(rounds, selected);
  const roundTitle = t("round", { n: analysis.round });
  const ToggleIcon = expanded ? ChevronUp : ChevronDown;

  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.h2}>{t("coach.roundAnalysis.title")}</Text>
      {rounds.length > 1 ? (
        <Pressable accessibilityRole="button" accessibilityState={{ expanded }}
          accessibilityLabel={t("coach.roundAnalysis.choose", { round: roundTitle })}
          style={[styles.control, s.row]} onPress={() => setExpanded((open) => !open)}>
          <Text style={s.bold}>{roundTitle}</Text>
          <ToggleIcon size={18} color={c.muted} accessible={false} />
        </Pressable>
      ) : <Text style={s.bold}>{roundTitle}</Text>}
      {expanded && rounds.length > 1 && (
        <View style={styles.choices}>
          {rounds.map(({ round }) => (
            <Pressable key={round} accessibilityRole="button" accessibilityState={{ selected: round === analysis.round }}
              accessibilityLabel={t("round", { n: round })}
              style={[styles.control, styles.choice, round === analysis.round && styles.selected]}
              onPress={() => { setSelected(round); setExpanded(false); }}>
              <Text style={s.bold}>{round}</Text>
            </Pressable>
          ))}
        </View>
      )}
      <Text accessibilityLiveRegion="polite" style={s.text}>
        {t(`coach.roundAnalysis.${analysis.events.length ? analysis.review : "insufficient"}`)}
      </Text>
      {analysis.events.map((event, index) => {
        const time = roundEventTime(event, lang);
        return (
          <View key={`${event.kind}-${event.tick}-${index}`} style={styles.event}>
            <Text style={s.bold}>{t(`coach.roundAnalysis.${event.kind}`)}</Text>
            <Text style={s.muted}>{t(time.key, { value: time.value })}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  control: { minHeight: 44, paddingHorizontal: 10, borderRadius: 8, borderWidth: 1, borderColor: c.line, backgroundColor: c.elevated },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: 6 },
  choice: { minWidth: 44, alignItems: "center", justifyContent: "center" },
  selected: { borderColor: c.cyan },
  event: { flexDirection: "row", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", columnGap: 10, rowGap: 2, paddingTop: 6, borderTopWidth: StyleSheet.hairlineWidth, borderColor: c.line },
});
