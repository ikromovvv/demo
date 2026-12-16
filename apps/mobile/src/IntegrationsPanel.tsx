import { useEffect, useState } from "react";
import { AppState, Linking, Text, View } from "react-native";
import { history, importMatch, telegramStatus, telegramUnlink, telegramURL } from "./integrations";
import { confirm, useAction } from "./kit";
import { Button, Page, s, useApp } from "./ui";

export function TelegramPanel() {
  const { api, lang, t } = useApp();
  const uz = lang === "uz";
  const act = useAction();
  const [revision, refresh] = useState(0);
  useEffect(() => {
    const sub = AppState.addEventListener("change", state => { if (state === "active") refresh(n => n+1); });
    return () => sub.remove();
  }, []);
  return <View style={s.card}>
    <Text style={s.bold}>Telegram</Text>
    <Page inline get={() => telegramStatus(api)} deps={[api, revision]} key={revision}>
      {({ enabled, linked, bot }, reload) => <>
        <Text style={s.muted}>{linked ? (uz ? "Telegram ulangan" : "Telegram connected") : !enabled
          ? (uz ? "Serverda bot sozlanmagan." : "The bot is unavailable on this server.")
          : (uz ? `@${bot} botida Start tugmasini bosing va ilovaga qayting.` : `Press Start in @${bot}, then return to the app.`)}</Text>
        {linked ? <Button quiet disabled={act.busy} title={t("disconnect")} onPress={() =>
          confirm(t("sure"), t("disconnect"), t("cancel"), () => act.run(() => telegramUnlink(api), reload))} />
        : enabled && <Button disabled={act.busy} title={uz ? "Telegramni ulash" : "Connect Telegram"}
          onPress={() => act.run(async () => Linking.openURL(await telegramURL(api, bot)))} />}
        {enabled && !linked && <Button quiet title={uz ? "Holatni tekshirish" : "Check connection"} onPress={reload} />}
      </>}
    </Page>
    {act.note}
  </View>;
}

export function FaceitImports({ onRefresh }: { onRefresh: () => void }) {
  const { api, lang, t } = useApp();
  const act = useAction();
  const uz = lang === "uz";
  const [revision, refresh] = useState(0);
  const [notice, setNotice] = useState("");
  const reload = () => { refresh(n => n + 1); onRefresh(); };
  return <View style={s.card}>
    <Text style={s.bold}>{uz ? "FACEIT’dan import" : "Import from FACEIT"}</Text>
    <Page key={revision} inline deps={[api]} get={() => history(api)}>
      {({ linked, results, error }) => {
        const pending = results.filter(m => !m.match_id);
        return <>
          {!linked ? <Text style={s.muted}>{uz ? "Avval FACEIT akkauntingizni saytda ulang." : "Link your FACEIT account on the website first."}</Text>
            : error ? <Text accessibilityRole="alert" style={s.error}>{uz ? "FACEIT hozir mavjud emas. Demo faylini qo‘lda yuklashingiz mumkin." : "FACEIT is unavailable. You can upload a demo manually."}</Text>
            : pending.length === 0 ? <Text style={s.muted}>{uz ? "Import uchun yangi match yo‘q." : "No new matches to import."}</Text>
            : pending.map(m => <View key={m.faceit_match_id} style={s.row}>
              <View style={{flex:1}}>
                <Text style={s.bold}>{[m.map, m.score?.join(" – ")].filter(Boolean).join(" · ")}</Text>
                {!!m.finished_at && <Text style={s.muted}>{new Date(m.finished_at * 1000).toLocaleDateString(lang)}</Text>}
                {m.import_state === "failed" && <Text style={s.error}>{uz ? "Import amalga oshmadi. Qayta urining." : "Import failed. Please retry."}</Text>}
              </View>
              <Button quiet disabled={act.busy || m.import_state === "importing"} title={m.import_state === "importing"
                ? (uz ? "Yuklanmoqda…" : "Importing…") : m.import_state === "failed" ? t("retry") : "Import"}
                onPress={() => act.run(async () => {
                  setNotice("");
                  const result = await importMatch(api, m.faceit_match_id);
                  setNotice(result.state === "importing" ? (uz ? "Import boshlandi. Birozdan keyin yangilang." : "Import started. Refresh shortly.")
                    : (uz ? "Demo avval yuklangan." : "Demo already imported."));
                }, reload)} />
            </View>)}
          {linked && <Button quiet disabled={act.busy} title={uz ? "Yangilash" : "Refresh"} onPress={reload} />}
        </>;
      }}
    </Page>
    {!!notice && <Text style={s.muted}>{notice}</Text>}
    {act.note}
  </View>;
}
