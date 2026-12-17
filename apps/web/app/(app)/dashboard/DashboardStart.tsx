"use client";

import Link from "next/link";
import { ArrowUpRight, Clapperboard, LogIn, Upload, UserRound } from "lucide-react";
import { MatchPreview } from "@/components/MatchPreview";
import { useI18n } from "@/lib/i18n";

type StartState = "signedOut" | "empty" | "needsPlayer";

const COPY = {
  en: {
    signedOut: {
      title: "Your CS2 match analysis",
      description: "Sign in to upload a demo, find your key rounds and turn your best moments into clips.",
    },
    empty: {
      title: "Analyze your first match",
      description: "Upload a CS2 .dem file from Premier, Competitive or FACEIT to see the scoreboard, round breakdown and highlights.",
    },
    needsPlayer: {
      title: "Check your player profile",
      description: "We couldn’t identify you in your latest match. Check that the Steam account you used in that match is linked in Settings.",
    },
    checkSteam: "Check Steam account",
  },
  uz: {
    signedOut: {
      title: "CS2 matchlaringiz tahlili",
      description: "Demo yuklash, muhim raundlarni topish va eng yaxshi lahzalardan klip tayyorlash uchun tizimga kiring.",
    },
    empty: {
      title: "Birinchi matchingizni tahlil qiling",
      description: "Hisob, raundlar tahlili va eng yaxshi lahzalarni ko‘rish uchun Premier, Competitive yoki FACEIT’dan CS2 .dem faylini yuklang.",
    },
    needsPlayer: {
      title: "O‘yinchi profilingizni tekshiring",
      description: "Oxirgi matchda sizni aniqlay olmadik. Shu matchda ishlatgan Steam akkauntingiz Sozlamalarda ulanganini tekshiring.",
    },
    checkSteam: "Steam akkauntini tekshirish",
  },
  ru: {
    signedOut: {
      title: "Анализ ваших матчей CS2",
      description: "Войдите, чтобы загрузить демо, найти ключевые раунды и сделать клипы из лучших моментов.",
    },
    empty: {
      title: "Проанализируйте свой первый матч",
      description: "Загрузите файл CS2 .dem из Premier, Competitive или FACEIT, чтобы увидеть счёт, разбор раундов и лучшие моменты.",
    },
    needsPlayer: {
      title: "Проверьте профиль игрока",
      description: "Не удалось найти вас в последнем матче. Проверьте в настройках, привязан ли аккаунт Steam, с которого вы играли.",
    },
    checkSteam: "Проверить аккаунт Steam",
  },
  tr: {
    signedOut: {
      title: "CS2 maçlarınızın analizi",
      description: "Demo yüklemek, önemli rauntları bulmak ve en iyi anlarınızdan klip oluşturmak için giriş yapın.",
    },
    empty: {
      title: "İlk maçınızı analiz edin",
      description: "Skor tablosunu, raunt analizini ve öne çıkan anları görmek için Premier, Rekabetçi veya FACEIT maçınızın CS2 .dem dosyasını yükleyin.",
    },
    needsPlayer: {
      title: "Oyuncu profilinizi kontrol edin",
      description: "Son maçta sizi bulamadık. O maçta kullandığınız Steam hesabının Ayarlar'da bağlı olduğunu kontrol edin.",
    },
    checkSteam: "Steam hesabını kontrol et",
  },
  es: {
    signedOut: {
      title: "Análisis de tus partidas de CS2",
      description: "Inicia sesión para subir demos, encontrar rondas clave y crear clips de tus mejores jugadas.",
    },
    empty: {
      title: "Analiza tu primera partida",
      description: "Sube el archivo .dem de una partida Premier, Competitiva o de FACEIT para ver el marcador, el análisis de rondas y las mejores jugadas.",
    },
    needsPlayer: {
      title: "Comprueba tu perfil de jugador",
      description: "No te encontramos en la última partida. Comprueba en Ajustes que esté vinculada la cuenta de Steam con la que jugaste.",
    },
    checkSteam: "Comprobar cuenta de Steam",
  },
};

export function DashboardStart({ state }: { state: StartState }) {
  const { lang, t } = useI18n();
  const copy = COPY[lang];
  const action = {
    signedOut: { href: "/login", label: t("dash.signIn"), Icon: LogIn },
    empty: { href: "/matches", label: t("dash.upload"), Icon: Upload },
    needsPlayer: { href: "/settings#steam", label: copy.checkSteam, Icon: UserRound },
  }[state];
  const { title, description } = copy[state];

  return (
    <section aria-labelledby="dashboard-start" className="relative isolate overflow-hidden rounded-3xl border border-line bg-surface/65">
      <div aria-hidden="true" className="grid-bg pointer-events-none absolute inset-0 -z-10" />
      <div aria-hidden="true" className="pointer-events-none absolute -right-20 top-0 -z-10 h-96 w-96 rounded-full bg-primary/15 blur-[100px]" />
      <div className="grid gap-8 p-5 sm:gap-10 sm:p-8 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] xl:items-center xl:p-10">
        <div>
          <h1 id="dashboard-start" className="max-w-lg text-4xl font-extrabold leading-[1.08] tracking-tight sm:text-5xl">{title}</h1>
          <p className="mt-4 max-w-md text-base leading-relaxed text-muted">{description}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href={action.href} className="btn-primary inline-flex min-h-11 items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white">
              <action.Icon size={17} aria-hidden="true" />
              {action.label}
            </Link>
            <Link href="/matches/sample#studio" className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-line bg-bg/60 px-4 py-2.5 text-sm font-semibold transition-colors hover:border-cyan/60">
              <Clapperboard size={17} className="text-cyan" aria-hidden="true" />
              {t("studio.try")}
              <ArrowUpRight size={14} className="text-muted" aria-hidden="true" />
            </Link>
          </div>
        </div>
        <MatchPreview />
      </div>
    </section>
  );
}
