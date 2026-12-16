import { useState } from "react";
import { Text, View } from "react-native";
import type { CareerCoach, Finding } from "../api";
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

export function Coach() {
  const { api, t } = useApp();
  return (
    <Page get={async () => ({ coach: await api.call<CareerCoach>("/coach"), ai: await api.call<{ enabled: boolean }>("/ai/usage").catch(() => ({ enabled: false })) })} deps={[api]}>
      {({ coach, ai }) => (
        <>
          <Head title={t("coach")} />
          {!coach.enough_data && <Text style={s.muted}>{t("coach.needMore" as Key, { n: coach.analysed })}</Text>}
          {coach.plan.length > 0 && <Text style={s.h2}>{t("coach.plan" as Key)}</Text>}
          {coach.plan.map((p, i) => (
            <View key={p.id} style={s.card}>
              <Text style={s.bold}>{i + 1}. {t(key(p.id, "t"))}</Text>
              <Text style={s.text}>{t(key(p.id, "d"))}</Text>
              <Text style={s.muted}>{t("coach.inMatches" as Key, { n: p.matches, of: p.of })}</Text>
            </View>
          ))}
          {(["issues", "strengths"] as const).map((group) => coach[group].length > 0 && (
            <View key={group} style={s.card}>
              <Text style={s.bold}>{t(`coach.${group}` as Key)}</Text>
              {coach[group].map((f) => <Text key={f.id} style={s.text}>• {t(key(f.id, "t"))} <Text style={s.muted}>({f.matches}/{f.of})</Text></Text>)}
            </View>
          ))}
          {ai.enabled && <Chat />}
        </>
      )}
    </Page>
  );
}
