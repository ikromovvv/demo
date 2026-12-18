import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, AppState, Linking, Text, View } from "react-native";
import { createFaceitImports, faceitMatchDetails, hasPendingImports, telegramStatus, telegramUnlink, telegramURL, type FaceitSnapshot } from "./integrations";
import { confirm, useAction } from "./kit";
import { Button, c, Page, s, useApp, useScreenRefresh } from "./ui";

const MANUAL: Record<string, string> = {
  en: "Automatic downloads from FACEIT are unavailable. On your computer, download the demo from the FACEIT match page, then upload it to the DemoLens website.",
  uz: "FACEIT’dan avtomatik yuklab bo‘lmayapti. Kompyuteringizda FACEIT’dagi match sahifasidan demoni yuklab oling, keyin faylni DemoLens saytiga yuklang.",
  es: "La descarga automática desde FACEIT no está disponible. Descarga la demo desde la página de la partida en tu ordenador y súbela al sitio web de DemoLens.",
  tr: "FACEIT’ten otomatik indirme kullanılamıyor. Bilgisayarınızda FACEIT maç sayfasından demoyu indirin ve DemoLens web sitesine yükleyin.",
  ru: "Автоматическая загрузка с FACEIT недоступна. Скачайте демо со страницы матча FACEIT на компьютере и загрузите файл на сайт DemoLens.",
  pt: "O download automático do FACEIT está indisponível. No computador, baixe a demo na página da partida do FACEIT e envie o arquivo pelo site da DemoLens.",
  de: "Automatische Downloads von FACEIT sind nicht verfügbar. Lade die Demo am Computer von der FACEIT-Matchseite herunter und lade die Datei auf der DemoLens-Website hoch.",
  fr: "Le téléchargement automatique depuis FACEIT est indisponible. Téléchargez la démo depuis la page du match FACEIT sur votre ordinateur, puis téléversez-la sur le site de DemoLens.",
};

const strings = {
  en: {
    connected: "Telegram connected",
    botUnavailable: "The bot is unavailable on this server.",
    botHelp: (bot: string) => `Press Start in @${bot}, then return to the app.`,
    connect: "Connect Telegram",
    check: "Check connection",
    heading: "Import from FACEIT",
    linkFirst: "Link your FACEIT account on the website first.",
    unavailable: "FACEIT is unavailable. You can upload a demo manually.",
    noMatches: "No new matches to import.",
    failed: "Import failed. Please retry.",
    importing: "Importing…",
    importMatch: "Import",
    started: "Import started. This list updates automatically.",
    existing: "Demo already imported.",
    refresh: "Refresh",
  },
  uz: {
    connected: "Telegram ulangan",
    botUnavailable: "Serverda bot sozlanmagan.",
    botHelp: (bot: string) => `@${bot} botida Start tugmasini bosing va ilovaga qayting.`,
    connect: "Telegramni ulash",
    check: "Holatni tekshirish",
    heading: "FACEIT’dan import",
    linkFirst: "Avval FACEIT akkauntingizni saytda ulang.",
    unavailable: "FACEIT hozir mavjud emas. Demo faylini qo‘lda yuklashingiz mumkin.",
    noMatches: "Import uchun yangi match yo‘q.",
    failed: "Import amalga oshmadi. Qayta urining.",
    importing: "Yuklanmoqda…",
    importMatch: "Import",
    started: "Import boshlandi. Ro‘yxat avtomatik yangilanadi.",
    existing: "Demo avval yuklangan.",
    refresh: "Yangilash",
  },
  es: {
    connected: "Telegram vinculado",
    botUnavailable: "El bot no está disponible en este servidor.",
    botHelp: (bot: string) => `Toca «Iniciar» en el chat de @${bot} y vuelve a la aplicación.`,
    connect: "Vincular Telegram",
    check: "Comprobar conexión",
    heading: "Importar desde FACEIT",
    linkFirst: "Primero vincula tu cuenta de FACEIT en el sitio web.",
    unavailable: "FACEIT no está disponible. Puedes subir la demo manualmente.",
    noMatches: "No hay partidas nuevas para importar.",
    failed: "No se pudo importar. Vuelve a intentarlo.",
    importing: "Importando…",
    importMatch: "Importar",
    started: "La importación empezó. La lista se actualiza automáticamente.",
    existing: "La demo ya se importó.",
    refresh: "Actualizar",
  },
  tr: {
    connected: "Telegram bağlı",
    botUnavailable: "Bot bu sunucuda kullanılamıyor.",
    botHelp: (bot: string) => `@${bot} sohbetinde Başlat’a dokunun ve uygulamaya dönün.`,
    connect: "Telegram’ı bağla",
    check: "Bağlantıyı kontrol et",
    heading: "FACEIT’ten içe aktar",
    linkFirst: "Önce FACEIT hesabınızı web sitesinden bağlayın.",
    unavailable: "FACEIT’e erişilemiyor. Demo dosyanızı elle yükleyebilirsiniz.",
    noMatches: "İçe aktarılacak yeni maç yok.",
    failed: "İçe aktarma başarısız oldu. Tekrar deneyin.",
    importing: "İçe aktarılıyor…",
    importMatch: "İçe aktar",
    started: "İçe aktarma başladı. Liste otomatik olarak güncellenir.",
    existing: "Demo zaten içe aktarılmış.",
    refresh: "Yenile",
  },
  ru: {
    connected: "Telegram подключён",
    botUnavailable: "Бот недоступен на этом сервере.",
    botHelp: (bot: string) => `Нажмите Start у бота @${bot}, затем вернитесь в приложение.`,
    connect: "Подключить Telegram",
    check: "Проверить подключение",
    heading: "Импорт из FACEIT",
    linkFirst: "Сначала привяжите аккаунт FACEIT на сайте.",
    unavailable: "FACEIT недоступен. Вы можете загрузить демо вручную.",
    noMatches: "Новых матчей для импорта нет.",
    failed: "Не удалось импортировать матч. Повторите попытку.",
    importing: "Импорт…",
    importMatch: "Импортировать",
    started: "Импорт запущен. Список обновляется автоматически.",
    existing: "Это демо уже импортировано.",
    refresh: "Обновить",
  },
  pt: {
    connected: "Telegram vinculado",
    botUnavailable: "O bot está indisponível neste servidor.",
    botHelp: (bot: string) => `Toque em Iniciar na conversa com @${bot} e volte ao aplicativo.`,
    connect: "Vincular Telegram", check: "Verificar conexão", heading: "Importar do FACEIT",
    linkFirst: "Primeiro, vincule sua conta do FACEIT no site.",
    unavailable: "O FACEIT está indisponível. Você pode enviar a demo manualmente.",
    noMatches: "Nenhuma partida nova para importar.", failed: "Não foi possível importar. Tente novamente.",
    importing: "Importando…", importMatch: "Importar", started: "Importação iniciada. A lista é atualizada automaticamente.",
    existing: "A demo já foi importada.", refresh: "Atualizar",
  },
  de: {
    connected: "Telegram verknüpft",
    botUnavailable: "Der Bot ist auf diesem Server nicht verfügbar.",
    botHelp: (bot: string) => `Tippe im Chat mit @${bot} auf Start und kehre zur App zurück.`,
    connect: "Telegram verknüpfen", check: "Verbindung prüfen", heading: "Aus FACEIT importieren",
    linkFirst: "Verknüpfe zuerst dein FACEIT-Konto auf der Website.",
    unavailable: "FACEIT ist nicht verfügbar. Du kannst die Demo manuell hochladen.",
    noMatches: "Keine neuen Matches zum Importieren.", failed: "Import fehlgeschlagen. Versuch es erneut.",
    importing: "Wird importiert…", importMatch: "Importieren", started: "Import gestartet. Die Liste aktualisiert sich automatisch.",
    existing: "Die Demo wurde bereits importiert.", refresh: "Aktualisieren",
  },
  fr: {
    connected: "Telegram associé",
    botUnavailable: "Le bot est indisponible sur ce serveur.",
    botHelp: (bot: string) => `Touchez Démarrer dans la discussion avec @${bot}, puis revenez à l’application.`,
    connect: "Associer Telegram", check: "Vérifier la connexion", heading: "Importer depuis FACEIT",
    linkFirst: "Associez d’abord votre compte FACEIT sur le site.",
    unavailable: "FACEIT est indisponible. Vous pouvez importer la démo manuellement.",
    noMatches: "Aucune nouvelle partie à importer.", failed: "Impossible d’importer la partie. Réessayez.",
    importing: "Import en cours…", importMatch: "Importer", started: "Import lancé. La liste s’actualise automatiquement.",
    existing: "La démo a déjà été importée.", refresh: "Actualiser",
  },
};

export function TelegramPanel() {
  const { api, lang, t } = useApp();
  const copy = strings[lang];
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
        <Text style={s.muted}>{linked ? copy.connected : !enabled
          ? copy.botUnavailable
          : copy.botHelp(bot)}</Text>
        {linked ? <Button quiet disabled={act.busy} title={t("disconnect")} onPress={() =>
          confirm(t("sure"), t("disconnect"), t("cancel"), () => act.run(() => telegramUnlink(api), reload))} />
        : enabled && <Button disabled={act.busy} title={copy.connect}
          onPress={() => act.run(async () => Linking.openURL(await telegramURL(api, bot)))} />}
        {enabled && !linked && <Button quiet title={copy.check} onPress={reload} />}
      </>}
    </Page>
    {act.note}
  </View>;
}

const FACEIT_EVENTS = [] as const;
const FACEIT_POLL_MS = 10_000;

export function FaceitImports({ onRefresh }: { onRefresh: () => void }) {
  const { api, lang, t, regional } = useApp();
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  const copy = strings[lang];
  const parentRefresh = useRef(onRefresh);
  useEffect(() => { parentRefresh.current = onRefresh; }, [onRefresh]);

  const [all, setAll] = useState(false);
  const [data, setData] = useState<{
    scope: typeof scope;
    panel: ReturnType<typeof createFaceitImports>;
    snapshot: FaceitSnapshot | null;
  } | null>(null);
  const current = data?.scope === scope && api.isCurrentToken(token) ? data : null;
  const { panel, snapshot } = current ?? {};
  const poll = useCallback(() => panel?.poll(), [panel]);
  useScreenRefresh(api, FACEIT_EVENTS, poll, hasPendingImports(snapshot?.data) ? FACEIT_POLL_MS : 0);
  useEffect(() => {
    if (!api.isCurrentToken(scope.token)) return;
    const panel = createFaceitImports(api, snapshot => setData({ scope, panel, snapshot }), () => parentRefresh.current());
    const foreground = (state: typeof AppState.currentState) => {
      if (state === "active" || state === null) panel.resume();
      else panel.pause();
    };
    const sub = AppState.addEventListener("change", foreground);
    setData({ scope, panel, snapshot: null });
    setAll(false);
    foreground(AppState.currentState);
    return () => { sub.remove(); panel.close(); };
  }, [api, scope]);

  const matches = snapshot?.data;
  const pending = matches?.results.filter(m => m.match_id === null) ?? [];
  const notice = snapshot?.notice;
  return <View style={s.card}>
    <Text accessibilityRole="header" style={s.bold}>{copy.heading}</Text>
    {snapshot?.unavailable ? <Text accessibilityRole="alert" style={s.error}>{copy.unavailable}</Text>
      : !matches ? <ActivityIndicator color={c.primary} />
      : !matches.linked ? <Text style={s.muted}>{copy.linkFirst}</Text>
      : pending.length === 0 ? <Text style={s.muted}>{copy.noMatches}</Text>
      : (all ? pending : pending.slice(0, 4)).map(m => {
        const { title, date } = faceitMatchDetails(m);
        return <View key={m.faceit_match_id} style={[s.row, { paddingVertical: 4 }]}>
          <View style={{ flex: 1 }}>
            <Text style={s.bold}>{title}</Text>
            {date && <Text style={s.muted}>{regional.date(date)}</Text>}
            {m.import_state === "failed" && <Text style={s.error}>{copy.failed}</Text>}
          </View>
          <Button quiet compact disabled={snapshot?.busy || m.import_state === "importing"} title={m.import_state === "importing"
            ? copy.importing : m.import_state === "failed" ? t("retry") : copy.importMatch}
            onPress={() => { void panel?.start(m.faceit_match_id); }} />
        </View>;
      })}
    {!snapshot?.unavailable && pending.length > 4 && <Button quiet compact title={all ? "▲" : `▼ ${pending.length - 4}`} onPress={() => setAll(v => !v)} />}
    {(matches?.linked || snapshot?.unavailable) && <Button quiet compact disabled={snapshot?.busy} title={copy.refresh} onPress={() => panel?.refresh()} />}
    {notice === "failed" ? <Text accessibilityRole="alert" style={s.error}>{copy.failed}</Text>
      : notice === "manual" ? <Text style={s.muted}>{MANUAL[lang] ?? MANUAL.en}</Text>
      : notice && <Text accessibilityLiveRegion="polite" style={s.muted}>{copy[notice]}</Text>}
  </View>;
}
