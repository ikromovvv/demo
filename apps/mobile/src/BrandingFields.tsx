import { Text, TextInput, View } from "react-native";
import { LogoMarkEditor } from "./LogoMarkEditor";
import { BRANDING_FIELDS, normalizeBranding, type BrandingField, type BrandingOptions } from "./branding";
import { c, s, useApp } from "./ui";

export function BrandingFields({ value, available, logoAvailable, disabled, onChange }: {
  value: BrandingOptions; available: boolean; logoAvailable: boolean; disabled: boolean; onChange: (field: BrandingField, text: string) => void;
}) {
  const { t } = useApp();
  const hasDraft = BRANDING_FIELDS.some((field) => !!value[field]);
  if (!available && !hasDraft) return <Text style={s.muted}>{t("branding.agent")}</Text>;

  return <View style={{ gap: 8 }}>
    <Text style={s.bold}>{t("branding.title")}</Text>
    {BRANDING_FIELDS.filter((field) => field !== "logo_mark").map((field) => {
      const raw = value[field] ?? "";
      const valid = normalizeBranding({ [field]: raw }) !== null;
      const label = t(`branding.${field}`);
      return <View key={field} style={{ gap: 4 }}>
        <Text style={s.muted}>{label}</Text>
        <TextInput accessibilityLabel={label} value={raw} onChangeText={(text) => onChange(field, text)}
          editable={!disabled && (available || !!raw) && (field !== "logo_text" || !value.logo_mark)} autoCorrect={false}
          autoCapitalize={field === "logo_text" ? "characters" : "sentences"} maxLength={128}
          style={[s.text, { paddingHorizontal: 12, minHeight: 44, borderRadius: 10, borderWidth: 1, borderColor: valid ? c.line : c.warning }]} />
        {!valid && <Text accessibilityLiveRegion="polite" style={[s.muted, { color: c.warning }]}>
          {t(field === "logo_text" ? "branding.logoInvalid" : "branding.titleInvalid")}
        </Text>}
      </View>;
    })}
    {!value.logo_text?.trim() && <LogoMarkEditor value={value.logo_mark} disabled={disabled}
      available={logoAvailable} onChange={(mark) => onChange("logo_mark", mark)} />}
    {available && <Text style={s.muted}>{t("branding.hint")}</Text>}
    {!available && <Text accessibilityLiveRegion="polite" style={s.muted}>{t("branding.remove")}</Text>}
  </View>;
}
