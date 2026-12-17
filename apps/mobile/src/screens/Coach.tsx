import { fetch as expoFetch } from "expo/fetch";
import { Check } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { CareerCoach, CoachProgress, Finding } from "../api";
import { chatCoach, type ChatReply, type ChatTurn } from "../chatStream";
import { chatErrorKey, createChatRequests, type ChatRequest } from "../chatState";
import { completedDrills, type SavedDrill } from "../coachProgress";
import type { Key } from "../i18n";
import { Field, Head } from "../kit";
import { Button, c, Page, s, Tag, useApp } from "../ui";

const key = (id: string, part: "t" | "x" | "d") => `coach.${id}.${part}` as Key;

export function Findings({ items }: { items: Finding[] }) {
  const { t } = useApp();
  if (!items.length) return <Text style={s.muted}>{t("noFindings")}</Text>;
  return (
    <>
      {items.map((f) => (
        <View key={f.id} style={[s.card, { borderLeftWidth: 3, borderLeftColor: f.kind === "issue" ? c.warning : c.success }]}>
          <Text style={s.bold}>{t(key(f.id, "t"))}</Text>
          <Text style={s.text}>{t(key(f.id, "x"), f.params)}</Text>
          {f.kind === "issue" && <Text style={s.muted}>{t("coach.drill" as Key)}: {t(key(f.id, "d"))}</Text>}
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
            <Tag label={t(`coach.conf.${f.confidence}` as Key)} color={c.muted} />
            {f.rounds.length > 0 && <Text style={s.muted}>{t("coach.rounds" as Key)}: {f.rounds.join(", ")}</Text>}
          </View>
        </View>
      ))}
    </>
  );
}

function Chat() {
  const { api, t, lang, regional } = useApp();
  const token = api.token;
  const [requests] = useState(createChatRequests);
  const [request, setRequest] = useState<ChatRequest | null>(null);
  const [turns, setTurns] = useState<(ChatTurn & { ungrounded?: string[] })[]>([]);
  const [message, setMessage] = useState("");
  const [characters, setCharacters] = useState(0);
  const [error, setError] = useState<Key | null>(null);
  const [usage, setUsage] = useState<Pick<ChatReply, "spent_usd" | "budget_usd"> | null>(null);

  useEffect(() => {
    if (!request) return;
    if (request.api !== api || request.token !== token) {
      requests.cancel(request);
      setRequest(null);
    }
  }, [api, request, requests, token]);
  useEffect(() => () => requests.cancelActive(), [requests]);

  const previousLanguage = useRef(lang);
  useEffect(() => {
    if (previousLanguage.current === lang) return;
    previousLanguage.current = lang;
    requests.cancelActive();
    setRequest(null);
    setError(null);
  }, [lang, requests]);

  const stop = () => {
    if (request) requests.cancel(request);
    setRequest(null);
  };

  const send = async () => {
    const question = message.trim();
    if (!token || !question) return;
    const next = requests.start(api, token);
    if (!next) return;
    setRequest(next);
    setCharacters(0);
    setError(null);
    try {
      const history = turns.map(({ role, content }) => ({ role, content }));
      const result = await chatCoach(api, question, history, lang, next.controller.signal, (count) => {
        if (requests.isCurrent(next)) setCharacters(count);
      }, expoFetch);
      if (!requests.isCurrent(next)) return;
      setTurns([...turns, { role: "user", content: question }, {
        role: "assistant", content: result.reply, ungrounded: result.ungrounded,
      }]);
      setUsage({ spent_usd: result.spent_usd, budget_usd: result.budget_usd });
      setMessage("");
    } catch (e) {
      if (!requests.isCurrent(next)) return;
      setError(chatErrorKey(e));
    } finally {
      if (requests.finish(next)) setRequest(null);
    }
  };

  return (
    <View style={s.card}>
      <Text style={s.bold}>{t("chat")}</Text>
      {turns.map((turn, i) => (
        <View key={i}>
          <Text style={[s.text, turn.role === "user" && { color: c.primary }]}>{turn.content}</Text>
          {!!turn.ungrounded?.length && (
            <Text style={[s.muted, { color: c.warning }]}>{t("chatUnsupported", { numbers: turn.ungrounded.join(", ") })}</Text>
          )}
        </View>
      ))}
      <Field label={t("ask")} value={message} editable={!request} onChangeText={setMessage} maxLength={600} />
      {request ? (
        <>
          <Text accessibilityLiveRegion="polite" style={s.muted}>
            {characters ? t("chatProgress", { count: regional.number(characters) }) : t("thinking")}
          </Text>
          <Button title={t("chatStop")} quiet onPress={stop} />
          <Text style={s.muted}>{t("chatStopNote")}</Text>
        </>
      ) : <Button title={t("send")} disabled={!message.trim() || !token} onPress={() => void send()} />}
      {error && <Text accessibilityRole="alert" style={s.error}>{t(error)}</Text>}
      {usage && <Text style={s.muted}>{t("chatUsage", {
        spent: regional.number(usage.spent_usd, { minimumFractionDigits: 3, maximumFractionDigits: 3 }), budget: regional.number(usage.budget_usd, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
      })}</Text>}
      <Text style={s.muted}>{t("aiNote")}</Text>
    </View>
  );
}

type CoachSnapshot = { coach: CareerCoach; ai: { enabled: boolean }; revision: number };

export function Coach() {
  const { api, me } = useApp();
  return <CoachContent key={JSON.stringify([api.base, me.id])} />;
}

function CoachContent() {
  const { api, t } = useApp();
  const revision = useRef(0);
  const snapshot = useRef<Promise<CoachSnapshot> | null>(null);
  const writing = useRef<AbortController | null>(null);
  const [saved, setSaved] = useState<Map<string, SavedDrill>>(() => new Map());
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<CoachProgress | null>(null);

  useEffect(() => () => writing.current?.abort(), []);

  function load() {
    if (snapshot.current) return snapshot.current;
    const startedAt = revision.current;
    const request = Promise.all([
      api.call<CareerCoach>("/coach"),
      api.call<{ enabled: boolean }>("/ai/usage").catch(() => ({ enabled: false })),
    ]).then(([coach, ai]) => ({ coach, ai, revision: startedAt }));
    snapshot.current = request.finally(() => { snapshot.current = null; });
    return snapshot.current;
  }

  async function save(progress: CoachProgress) {
    if (writing.current) return;
    const controller = new AbortController();
    writing.current = controller;
    setBusy(progress.id);
    setFailed(null);
    try {
      const result = await api.call<CoachProgress>("/coach/progress", progress, "POST", controller.signal);
      if (controller.signal.aborted) return;
      if (result?.id !== progress.id || result.completed !== progress.completed) throw new Error("Invalid progress response");
      const entry = { ...result, revision: ++revision.current };
      setSaved((previous) => new Map(previous).set(entry.id, entry));
    } catch {
      if (!controller.signal.aborted) setFailed(progress);
    } finally {
      writing.current = null;
      if (!controller.signal.aborted) setBusy(null);
    }
  }

  return (
    <Page get={load} deps={[api]}>
      {({ coach, ai, revision: snapshotRevision }) => {
        const completed = completedDrills(coach, snapshotRevision, saved);
        return (
          <>
            <Head title={t("coach")} />
            {!coach.enough_data && <Text style={s.muted}>{t("coach.needMore" as Key, { n: coach.analysed })}</Text>}
            {coach.plan.length > 0 && <Text accessibilityRole="header" style={s.h2}>{t("coach.plan" as Key)}</Text>}
            {completed && coach.plan.length > 0 && (
              <View>
                <Text accessibilityLiveRegion="polite" style={s.bold}>
                  {t("coach.progress.count", { done: completed.size, total: coach.plan.length })}
                </Text>
                <Text style={s.muted}>{t("coach.progress.help")}</Text>
              </View>
            )}
            {coach.plan.map((p) => {
              const title = t(key(p.id, "t"));
              const checked = completed?.has(p.id) ?? false;
              return (
                <View key={p.id} style={s.card}>
                  {completed ? (
                    <Pressable accessibilityRole="checkbox" accessibilityLabel={title}
                      accessibilityState={{ checked, disabled: busy !== null, busy: busy === p.id }}
                      disabled={busy !== null} onPress={() => void save({ id: p.id, completed: !checked })}
                      style={({ pressed }) => [styles.checkbox, pressed && styles.pressed]}>
                      <View style={[styles.mark, checked && styles.checked]}>
                        {checked && <Check size={16} color={c.bg} />}
                      </View>
                      <Text style={[s.bold, styles.title]}>{title}</Text>
                    </Pressable>
                  ) : <Text style={s.bold}>{title}</Text>}
                  <Text style={s.text}>{t(key(p.id, "d"))}</Text>
                  <Text style={s.muted}>{t("coach.inMatches" as Key, { n: p.matches, of: p.of })}</Text>
                  {busy === p.id && <Text accessibilityLiveRegion="polite" style={s.muted}>{t("coach.progress.saving")}</Text>}
                  {completed && failed?.id === p.id && (
                    <>
                      <Text accessibilityRole="alert" style={s.error}>{t("coach.progress.error")}</Text>
                      <Button title={t("retry")} quiet disabled={busy !== null} onPress={() => void save(failed)} />
                    </>
                  )}
                </View>
              );
            })}
            {(["issues", "strengths"] as const).map((group) => coach[group].length > 0 && (
              <View key={group} style={s.card}>
                <Text style={s.bold}>{t(`coach.${group}` as Key)}</Text>
                {coach[group].map((f) => <Text key={f.id} style={s.text}>• {t(key(f.id, "t"))} <Text style={s.muted}>({f.matches}/{f.of})</Text></Text>)}
              </View>
            ))}
            {ai.enabled && coach.enough_data && <Chat />}
          </>
        );
      }}
    </Page>
  );
}

const styles = StyleSheet.create({
  checkbox: { flexDirection: "row", alignItems: "center", minHeight: 44, gap: 10 },
  mark: { alignItems: "center", justifyContent: "center", width: 22, height: 22, borderRadius: 6, borderWidth: 1, borderColor: c.muted },
  checked: { backgroundColor: c.success, borderColor: c.success },
  title: { flex: 1 },
  pressed: { opacity: 0.78 },
});
