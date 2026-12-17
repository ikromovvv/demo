import { Text, View } from "react-native";
import { c, Page, s, useApp } from "../ui";
import { formatStorageBytes, storageRows, type StorageEntitlements } from "./storageMeters";

const STORAGE_EVENTS = ["demos", "clips"] as const;

export function StorageUsage() {
  const { api, t, regional } = useApp();
  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("storage.title")}</Text>
      <Page inline deps={[api]} live={STORAGE_EVENTS} get={async (signal) => storageRows(
        await api.call<StorageEntitlements | null>("/auth/entitlements", undefined, "GET", signal),
      )}>
        {(rows) => {
          if (!rows.length) return <Text style={s.muted}>{t("storage.unavailable")}</Text>;
          const bytes = (value: number) => formatStorageBytes(value, regional.number);
          return rows.map((row) => (
            <View key={row.type} style={{ gap: 4, borderTopWidth: 1, borderTopColor: c.line, paddingTop: 10 }}>
              <Text accessibilityRole="header" style={s.bold}>{t(`storage.${row.type}`)}</Text>
              {row.count !== null && <Text style={s.muted}>{t("storage.count", { n: regional.number(row.count) })}</Text>}
              {row.count === null || row.count === 0 || row.unknown_count < row.count ? (
                <Text style={s.text}>{t(row.unknown_count ? "storage.known" : "storage.used", { size: bytes(row.known_bytes) })}</Text>
              ) : null}
              {row.unknown_count > 0 && <Text style={s.muted}>{t("storage.unknown", { n: regional.number(row.unknown_count) })}</Text>}
              <Text style={s.muted}>{row.limit_bytes === null ? t("storage.noLimit") : t("storage.limit", { size: bytes(row.limit_bytes) })}</Text>
              {row.limit_bytes !== null && (row.full || row.warn) && (
                <Text accessibilityLiveRegion="polite" style={[s.text, { color: c.warning }]}>
                  {t(row.full ? "storage.full" : "storage.warn")}
                </Text>
              )}
              {row.type === "replay" && <Text style={s.muted}>{t("storage.replayHint")}</Text>}
            </View>
          ));
        }}
      </Page>
    </View>
  );
}
