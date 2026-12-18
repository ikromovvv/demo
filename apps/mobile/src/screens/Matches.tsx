import { DemoImportsPanel } from "../DemoImportsPanel";
import { FaceitImports } from "../IntegrationsPanel";
import { useCallback, useLayoutEffect, useMemo, useState } from "react";
import { ActivityIndicator, SectionList, Text, View } from "react-native";
import { byDay } from "../logic";
import { createMatchHistory, filterMatchHistory, type MatchHistory, type MatchSource } from "../matchHistory";
import { MatchRow } from "../parts";
import { Button, c, Pills, s, useApp, useScreenRefresh } from "../ui";
import { UploadDemo } from "../upload";

const LIVE = ["demos"] as const;
const listPadding = { padding: 16, paddingBottom: 28 };
const EMPTY_ROWS: NonNullable<MatchHistory["rows"]> = [];

export function Matches() {
  const { api, t, openMatch, regional } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  const [importsRevision, setImportsRevision] = useState(0);
  const [source, setSource] = useState<MatchSource>("all");
  const [data, setData] = useState<{
    scope: typeof scope;
    history: MatchHistory;
    controller: ReturnType<typeof createMatchHistory>;
  } | null>(null);
  const current = data?.scope === scope && api.isCurrentToken(token) ? data : null;
  const controller = current?.controller;
  const history = current?.history;

  useLayoutEffect(() => {
    if (!api.isCurrentToken(token)) return;
    const instance = createMatchHistory(api, (history) => setData({ scope, history, controller: instance }));
    instance.refresh();
    return instance.close;
  }, [scope, api, token]);

  const reload = useCallback(() => controller?.refresh(true), [controller]);
  const refreshImports = useCallback(() => setImportsRevision((revision) => revision + 1), []);
  const refreshAll = useCallback(() => { reload(); refreshImports(); }, [reload, refreshImports]);
  const quiet = useCallback(() => controller?.refresh(), [controller]);
  useScreenRefresh(api, LIVE, quiet, history?.rows ? 60_000 : 0);

  const rows = history?.rows ?? EMPTY_ROWS;
  const shown = useMemo(() => filterMatchHistory(rows, source), [rows, source]);
  const sections = useMemo(() => byDay(shown, regional.date).map(({ day, items }) => ({
    key: day, data: items,
  })), [shown, regional.date]);

  if (!history?.rows) {
    return (
      <View style={s.center}>
        {history?.loadFailed ? <><Text accessibilityRole="alert" style={s.error}>{t("offline")}</Text><Button title={t("retry")} quiet onPress={reload} /></>
          : <ActivityIndicator color={c.primary} />}
      </View>
    );
  }

  return (
    <SectionList sections={sections} keyExtractor={(match) => String(match.id)}
      keyboardShouldPersistTaps="handled" contentContainerStyle={listPadding}
      refreshing={history.refreshing} onRefresh={refreshAll} stickySectionHeadersEnabled={false}
      ListHeaderComponent={<View style={{ gap: 12, marginBottom: 12 }}>
        <Text style={s.h1}>{t("matches")}</Text>
        <UploadDemo done={refreshAll} accepted={refreshImports} />
        <DemoImportsPanel revision={importsRevision} onMatchAvailable={reload} />
        <Pills value={source} onChange={setSource} items={[{ id: "all", label: t("all") }, { id: "faceit", label: "FACEIT" }, { id: "other", label: t("other") }]} />
        <Text style={s.muted}>{t("matches.loaded", { n: regional.number(shown.length) })}</Text>
        {source === "faceit" && <FaceitImports onRefresh={refreshAll} />}
        {history.loadFailed && <Text accessibilityRole="alert" style={s.error}>{t("offline")}</Text>}
      </View>}
      ListEmptyComponent={<Text style={s.muted}>{t(history.hasMore ? "matches.emptyLoaded" : rows.length ? "noneHere" : "noMatches")}</Text>}
      renderSectionHeader={({ section }) => (
        <View style={[s.row, { backgroundColor: c.elevated, borderTopLeftRadius: 16, borderTopRightRadius: 16,
          paddingHorizontal: 14, paddingVertical: 8, justifyContent: "flex-start" }]}>
          <Text style={s.bold}>{section.key}</Text><Text style={s.muted}>· {t("games", { n: regional.number(section.data.length) })}</Text>
        </View>
      )}
      renderItem={({ item }) => (
        <View style={{ backgroundColor: c.surface }}><MatchRow m={item} onPress={() => openMatch(item.id)} /></View>
      )}
      renderSectionFooter={() => <View style={{ height: 4, marginBottom: 12, backgroundColor: c.surface, borderBottomLeftRadius: 16, borderBottomRightRadius: 16 }} />}
      ListFooterComponent={<View style={{ gap: 8 }}>
        {history.moreFailed && <Text accessibilityRole="alert" style={s.error}>{t("matches.moreFailed")}</Text>}
        {history.hasMore && <Button title={t(history.loadingMore ? "matches.loadingMore" : history.moreFailed ? "retry" : "matches.loadMore")}
          disabled={history.loadingMore || history.loadingHead} quiet onPress={() => controller?.loadMore()} />}
      </View>}
    />
  );
}
