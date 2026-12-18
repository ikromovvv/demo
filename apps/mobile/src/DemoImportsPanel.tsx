import { ChevronDown, ChevronUp } from "lucide-react-native";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, AppState, Pressable, Text, View } from "react-native";
import { createDemoImports, importedMatchId, type DemoImportsSnapshot } from "./demoImports";
import { demoState } from "./demoStatus";
import { Button, c, s, useApp } from "./ui";

const POLL_MS = 10_000;

export function DemoImportsPanel({ revision, onMatchAvailable }: { revision: number; onMatchAvailable: () => void }) {
  const { api, t } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  const [expandedScope, setExpandedScope] = useState<typeof scope | null>(null);
  const expanded = expandedScope === scope && api.isCurrentToken(token);
  return <View style={s.card}>
    <Pressable accessibilityRole="button" accessibilityState={{ expanded }}
      onPress={() => setExpandedScope(expanded ? null : scope)} style={[s.row, { minHeight: 44 }]}>
      <Text style={s.bold}>{t("imports.title")}</Text>
      {expanded ? <ChevronUp color={c.muted} size={18} /> : <ChevronDown color={c.muted} size={18} />}
    </Pressable>
    {expanded && <RecentImports revision={revision} onMatchAvailable={onMatchAvailable} />}
  </View>;
}

function RecentImports({ revision, onMatchAvailable }: { revision: number; onMatchAvailable: () => void }) {
  const { api, t, openMatch, regional } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  const refreshMatch = useRef(onMatchAvailable);
  const previousRevision = useRef(revision);
  const [data, setData] = useState<{
    scope: typeof scope;
    controller: ReturnType<typeof createDemoImports>;
    snapshot: DemoImportsSnapshot;
  } | null>(null);
  const current = data?.scope === scope && api.isCurrentToken(token) ? data : null;
  const { controller, snapshot } = current ?? {};

  useLayoutEffect(() => { refreshMatch.current = onMatchAvailable; }, [onMatchAvailable]);
  useLayoutEffect(() => {
    const controller = createDemoImports(api, (snapshot) => setData({ scope, controller, snapshot }), () => refreshMatch.current());
    const foreground = (state: typeof AppState.currentState) => {
      if (state === "active" || state === null) void controller.resume();
      else controller.pause();
    };
    const subscription = AppState.addEventListener("change", foreground);
    foreground(AppState.currentState);
    return () => { subscription.remove(); controller.close(); };
  }, [api, scope]);

  useEffect(() => {
    if (previousRevision.current === revision) return;
    previousRevision.current = revision;
    void controller?.refresh();
  }, [controller, revision]);
  const polling = snapshot?.rows?.some((row) => !demoState(row).terminal) && !snapshot.loadFailed;
  useEffect(() => {
    if (!controller || !polling) return;
    const timer = setInterval(() => { void controller.poll(); }, POLL_MS);
    return () => clearInterval(timer);
  }, [controller, polling]);

  return <>
    <Button quiet compact disabled={!controller || !!snapshot?.busy} title={t("imports.refresh")}
      onPress={() => { void controller?.refresh(); }} />
    {snapshot?.loadFailed
      ? <Text accessibilityRole="alert" style={s.error}>{t("imports.loadFailed")}</Text>
      : !snapshot?.rows ? <ActivityIndicator color={c.primary} />
      : snapshot.rows.length === 0 ? <Text style={s.muted}>{t("imports.empty")}</Text> : null}
    {snapshot?.rows?.map((demo) => {
      const matchId = importedMatchId(demo);
      return <View key={demo.id} style={[s.row, { paddingVertical: 4 }]}>
        <View style={{ flex: 1, minWidth: 0, gap: 4 }}>
          <Text numberOfLines={2} style={s.bold}>{t("imports.demo", { id: regional.number(demo.id) })}</Text>
          <Text accessibilityLiveRegion="polite" style={s.muted}>{t(demoState(demo).key)}</Text>
          {snapshot.retryFailedId === demo.id && <Text accessibilityRole="alert" style={s.error}>{t("imports.retryFailed")}</Text>}
        </View>
        {matchId !== null ? <Button quiet compact title={t("imports.openMatch")} onPress={() => {
          if (api.isCurrentToken(token)) openMatch(matchId);
        }} /> : demo.status === "failed" && <Button quiet compact disabled={!!snapshot.busy}
          title={t(snapshot.retryId === demo.id ? "imports.retrying" : "retry")} onPress={() => { void controller?.retry(demo.id); }} />}
      </View>;
    })}
  </>;
}
