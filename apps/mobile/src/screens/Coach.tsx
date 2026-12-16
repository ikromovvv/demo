import { Check } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { CareerCoach, CoachProgress, Finding } from "../api";
import { completedDrills, type SavedDrill } from "../coachProgress";
import type { Key } from "../i18n";
import { Field, Head, useAction } from "../kit";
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
  const { api, t, lang } = useApp();
  const [turns, setTurns] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [message, setMessage] = useState("");
  const act = useAction();
  const send = () => {
    const q = message.trim();
    if (!q) return;
    act.run(async () => {
      const r = await api.call<{ reply: string }>("/ai/chat", { message: q, history: turns, lang });
      setTurns([...turns, { role: "user", content: q }, { role: "assistant", content: r.reply }]);
      setMessage("");
    });
  };
  return (
    <View style={s.card}>
      <Text style={s.bold}>{t("chat")}</Text>
      {turns.map((m, i) => <Text key={i} style={[s.text, m.role === "user" && { color: c.primary }]}>{m.content}</Text>)}
      <Field label={t("ask")} value={message} onChangeText={setMessage} maxLength={500} />
      <Button title={t(act.busy ? "thinking" : "send")} disabled={act.busy || !message.trim()} onPress={send} />
      {act.note}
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
            {ai.enabled && <Chat />}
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
