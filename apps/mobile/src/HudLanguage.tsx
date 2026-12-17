import { Text, View } from "react-native";
import type { Lang } from "./i18n";
import { enabledLanguages, languageNames } from "./locale";
import { Pills, s, useApp } from "./ui";

export function HudLanguage({ value = "en", available, onChange }: {
  value?: Lang; available: boolean; onChange: (language: Lang) => void;
}) {
  const { t } = useApp();
  return <View style={{ gap: 8 }}>
    <Text style={s.bold}>{t("hud.language")} · {languageNames[value]}</Text>
    <Pills<Lang> items={enabledLanguages.filter((id) => available || id === "en")
      .map((id) => ({ id, label: languageNames[id] }))} value={value} onChange={onChange} />
    {!available && <Text style={s.muted}>{t("hud.agent")}</Text>}
  </View>;
}
