import { useCallback, useLayoutEffect, useMemo, useState } from "react";
import { Text, TextInput, View } from "react-native";
import { appealMessage, createMatchAppeals, type AppealState } from "../matchAppeals";
import { Button, c, s, useApp, useScreenRefresh } from "../ui";

const LIVE = ["notifications"] as const;

export function IntegrityPanel({ matchId }: { matchId: number }) {
  const { api, t } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token, matchId }), [api, token, matchId]);
  const [loaded, setLoaded] = useState<{
    scope: typeof scope;
    state: AppealState;
    actions: ReturnType<typeof createMatchAppeals>;
  } | null>(null);
  const [draft, setDraft] = useState<{ scope: typeof scope; message: string } | null>(null);
  const data = loaded?.scope === scope && api.isCurrentToken(token) ? loaded : null;
  const actions = data?.actions;
  const state = data?.state;
  const form = draft?.scope === scope ? draft : null;

  useLayoutEffect(() => {
    const actions = createMatchAppeals(api, matchId, (state) => setLoaded({ scope, state, actions }));
    void actions.refresh();
    return actions.close;
  }, [scope, api, matchId]);

  const refresh = useCallback(() => { void actions?.refresh(); }, [actions]);
  useScreenRefresh(api, LIVE, refresh, 0);
  const result = state?.result;
  const error = state?.error;
  useLayoutEffect(() => {
    if (state && !state.busy && !result?.can_appeal) setDraft(null);
  }, [state, result]);

  if (!error && (!result || (result.status === "ok" && !result.appeals.length))) return null;

  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t(
        result?.status === "held" ? "ib.held" : result?.status === "flagged" ? "ib.flagged" : result?.appeals.length ? "ib.cleared" : "ib.title"
      )}</Text>
      {result?.status === "held" && <Text style={s.muted}>{t("ib.explain")}</Text>}
      {result?.appeals.map((appeal) => (
        <View key={appeal.id} style={{ gap: 4 }}>
          <Text style={s.bold}>{t(`ib.ap.${appeal.status}`)}</Text>
          <Text style={s.text}>{appeal.message}</Text>
          {!!appeal.decision_note && <><Text style={s.muted}>{t("ib.note")}</Text><Text style={s.text}>{appeal.decision_note}</Text></>}
        </View>
      ))}
      {error && <Text accessibilityRole="alert" style={s.error}>{t(`ib.error.${error}`)}</Text>}
      <Button quiet compact title={t("ib.refresh")} disabled={state?.busy} onPress={refresh} />
      {result?.can_appeal && error !== "unknown" && (
        form ? (
          <View style={{ gap: 8 }}>
            <Text style={s.muted}>{t("ib.why")}</Text>
            <TextInput
              multiline maxLength={2000} style={[s.input, { minHeight: 96, textAlignVertical: "top" }]}
              accessibilityLabel={t("ib.why")} value={form.message} editable={!state?.busy}
              onChangeText={(message) => setDraft({ scope, message })}
            />
            <Button title={t("ib.send")} disabled={state?.busy || !appealMessage(form.message)}
              onPress={() => { void actions?.submit(form.message); }} />
            <Button quiet title={t("ib.cancel")} disabled={state?.busy} onPress={() => setDraft(null)} />
          </View>
        ) : <Button quiet title={t("ib.appeal")} disabled={state?.busy} onPress={() => setDraft({ scope, message: "" })} />
      )}
    </View>
  );
}
