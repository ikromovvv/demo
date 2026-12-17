import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { Lang } from "../i18n";
import { languageNames } from "../locale";
import { Button, s, useApp } from "../ui";
import { saveAccountLanguage } from "./saveAccountLanguage";

const copy = {
  en: {
    title: "Notification language",
    help: "Use the app’s current language for account emails and notifications that are available in that language.",
    save: (name: string) => `Set notification language to ${name}`,
    saved: (name: string) => `Notification language saved: ${name}.`,
    error: "Could not save the notification language. Try again.",
  },
  uz: {
    title: "Bildirishnomalar tili",
    help: "Tarjimasi mavjud akkaunt xatlari va bildirishnomalari uchun ilovaning joriy tilidan foydalaning.",
    save: (name: string) => `Bildirishnomalar tilini tanlash · ${name}`,
    saved: (name: string) => `Bildirishnomalar tili saqlandi · ${name}.`,
    error: "Bildirishnomalar tilini saqlab bo‘lmadi. Qayta urinib ko‘ring.",
  },
  es: {
    title: "Idioma de las notificaciones",
    help: "Usa el idioma actual de la aplicación en los correos y notificaciones de tu cuenta que tengan traducción.",
    save: (name: string) => `Usar ${name} para las notificaciones`,
    saved: (name: string) => `Idioma de las notificaciones guardado: ${name}.`,
    error: "No se pudo guardar el idioma de las notificaciones. Vuelve a intentarlo.",
  },
  tr: {
    title: "Bildirim dili",
    help: "Çevirisi bulunan hesap e-postaları ve bildirimlerde uygulamanın mevcut dilini kullanın.",
    save: (name: string) => `Bildirim dili olarak ${name} seç`,
    saved: (name: string) => `Bildirim dili kaydedildi · ${name}`,
    error: "Bildirim dili kaydedilemedi. Tekrar deneyin.",
  },
  ru: {
    title: "Язык уведомлений",
    help: "Текущий язык приложения будет использоваться для писем и уведомлений аккаунта, если для них доступен перевод.",
    save: (name: string) => `Установить язык уведомлений · ${name}`,
    saved: (name: string) => `Язык уведомлений сохранён · ${name}.`,
    error: "Не удалось сохранить язык уведомлений. Повторите попытку.",
  },
};

export function AccountLanguage() {
  const { api, lang, me, t } = useApp();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ saved: Lang } | "error" | null>(null);
  const request = useRef<AbortController | null>(null);
  const credential = api.token;
  const owner = me.id;
  const words = copy[lang];

  useEffect(() => {
    setBusy(false);
    setResult(null);
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, [api, credential, owner]);

  const save = async () => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setResult(null);
    try {
      const saved = await saveAccountLanguage(api, credential, owner, lang, controller.signal);
      if (saved && api.isCurrentToken(credential, controller.signal)) setResult({ saved: lang });
    } catch {
      if (api.isCurrentToken(credential, controller.signal)) setResult("error");
    } finally {
      if (request.current === controller) {
        request.current = null;
        setBusy(false);
      }
    }
  };

  return (
    <View style={{ gap: 6 }}>
      <Text accessibilityRole="header" style={s.bold}>{words.title}</Text>
      <Text style={s.muted}>{words.help}</Text>
      <Button quiet title={busy ? t("saving") : words.save(languageNames[lang])} disabled={busy || !credential}
        onPress={() => void save()} />
      {result && <Text accessibilityLiveRegion="polite" style={result === "error" ? s.error : s.muted}>
        {result === "error" ? words.error : words.saved(languageNames[result.saved])}
      </Text>}
    </View>
  );
}
