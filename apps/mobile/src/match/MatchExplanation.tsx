import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { chatErrorKey, createChatRequests } from "../chatState";
import type { Key } from "../i18n";
import { Button, c, s, useApp } from "../ui";

type Explanation = { text: string; ungrounded?: string[]; spent_usd: number; budget_usd: number };

/** Remounted for each account, match and language. Only a tap starts a paid request. */
export function MatchExplanation({ id }: { id: number }) {
  const { api, t, lang, regional } = useApp();
  const [requests] = useState(createChatRequests);
  const [answer, setAnswer] = useState<Explanation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Key | null>(null);
  useEffect(() => () => requests.cancelActive(), [requests]);

  async function explain() {
    const request = api.token && requests.start(api, api.token);
    if (!request) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.call<Explanation>(`/ai/matches/${id}/explain`, { lang }, "POST", request.controller.signal);
      if (requests.isCurrent(request)) setAnswer(result);
    } catch (e) {
      if (requests.isCurrent(request)) {
        const key = chatErrorKey(e);
        setError(key === "chatInvalidQuestion" ? "chatInterrupted" : key);
      }
    } finally {
      if (requests.finish(request)) setBusy(false);
    }
  }

  if (!answer) return <>
    <Button quiet disabled={busy || !api.token} title={t(busy ? "thinking" : "explain")} onPress={() => void explain()} />
    {error && <Text accessibilityRole="alert" style={s.error}>{t(error)}</Text>}
  </>;
  return <View style={s.card}>
    <Text style={s.text}>{answer.text}</Text>
    {!!answer.ungrounded?.length && <Text accessibilityRole="alert" style={[s.muted, { color: c.warning }]}>
      {t("chatUnsupported", { numbers: answer.ungrounded.join(", ") })}
    </Text>}
    <Text style={s.muted}>{t("aiNote")}</Text>
    {Number.isFinite(answer.spent_usd) && Number.isFinite(answer.budget_usd) &&
      <Text style={s.muted}>{t("chatUsage", {
        spent: regional.number(answer.spent_usd, { minimumFractionDigits: 3, maximumFractionDigits: 3 }), budget: regional.number(answer.budget_usd, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
      })}</Text>}
  </View>;
}
