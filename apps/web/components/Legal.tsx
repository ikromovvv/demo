"use client";

import Link from "next/link";
import { Logo } from "@/components/Logo";
import { LangSwitch, useI18n } from "@/lib/i18n";

type Doc = { title: string; updated: string; draft: string; sections: [string, string[]][] };

const PRIVACY: Record<"en" | "uz", Doc> = {
  en: {
    title: "Privacy Policy", updated: "Draft v0.1",
    draft: "Draft for review. It describes what the product does today and must be checked by a lawyer, and completed with the operator's name, address and contact, before launch.",
    sections: [
      ["Who we are", ["DemoLens is operated by [operator name and address]. Contact for privacy questions: [email]."]],
      ["What we collect", [
        "Account: username, email (optional), language, and a password hash if you register with a password. We never see or store your Steam or FACEIT password.",
        "Sign-in identities: when you sign in with Steam or FACEIT we store your public ID and nickname (and, for FACEIT, the match history FACEIT's API returns for you).",
        "Your content: CS2 demo files you upload or import, the analysis made from them (matches, rounds, statistics, positions, highlights), clips, teams and friends you create, and notification settings.",
        "Other players in a match: a demo contains the names and in-game actions of everyone in it. We process them only to analyse that match and show them to the people allowed to see it.",
        "Usage records: AI request counts and cost, API key use, and server logs with a request ID, for security and abuse control.",
      ]],
      ["Why and on what basis", [
        "To run the service you asked for (analysis, replay, coaching, clips), to keep it secure, and, where you switch them on, to send notifications by email.",
        "We do not sell personal data and do not use it for advertising.",
      ]],
      ["Who else receives data", [
        "FACEIT and Steam, only to sign you in and read the public data you allowed.",
        "An AI provider (currently Anthropic), only when you press an AI button: we send the structured findings of one match, not your demo file, name or email. Answers are cached.",
        "An email provider, only if you turn email notifications on, only to your own address.",
        "Webhook URLs you configure receive the events you chose. Hosting and storage providers process data for us under contract.",
      ]],
      ["Who can see your data", [
        "Your matches are private by default. In Settings you choose, per section, Public, Friends or Private. Leaderboards show only players who opted in and whose data passes our integrity rules.",
        "Team members see only what you share with the team. Match integrity flags are indicators for review, not accusations.",
      ]],
      ["How long we keep it", [
        "Account data until you delete the account. Raw demo files are removed after a retention period set by the operator [period, to be fixed before launch]; you get a warning first and can upload the file again. Analysis statistics stay until you delete them or the account.",
        "Backups are overwritten on a schedule of [backup retention, to be defined].",
      ]],
      ["Your rights", [
        "In Settings you can download all your data (JSON) and delete your account. Deleting removes your profile and content; a demo shared with other players is kept for them and only your link to it is removed.",
        "You can also ask us at the contact above to access, correct or erase data, or to object to processing, and you may complain to your data-protection authority.",
      ]],
      ["Security", [
        "Passwords are hashed, API keys and device tokens are stored only as hashes, the desktop agent's token is encrypted with Windows DPAPI, and webhook calls are signed. No system is perfectly secure; tell us at the contact above if you find a problem.",
      ]],
      ["Cookies and local storage", ["We keep your sign-in token and language choice in your browser's local storage. We do not use advertising or cross-site tracking cookies."]],
      ["Children", ["The service is not meant for children under 13 (or the age required by your country)."]],
      ["Changes", ["We will post changes here and, for material ones, notify you in the app."]],
    ],
  },
  uz: {
    title: "Maxfiylik siyosati", updated: "Qoralama v0.1",
    draft: "Tekshirish uchun qoralama. U mahsulot hozir nima qilishini tasvirlaydi; ishga tushirishdan oldin yurist tekshirishi va operatorning nomi, manzili va aloqasi bilan toʻldirilishi kerak.",
    sections: [
      ["Biz kimmiz", ["DemoLens’ni [operator nomi va manzili] yuritadi. Maxfiylik savollari uchun aloqa: [email]."]],
      ["Nimalarni yigʻamiz", [
        "Akkaunt: foydalanuvchi nomi, email (ixtiyoriy), til va parol bilan roʻyxatdan oʻtsangiz parol xeshi. Steam yoki FACEIT parolingizni hech qachon koʻrmaymiz va saqlamaymiz.",
        "Kirish identifikatorlari: Steam yoki FACEIT bilan kirganingizda ochiq ID va nikingizni (FACEIT uchun uning API’si bergan match tarixini ham) saqlaymiz.",
        "Kontentingiz: yuklagan yoki import qilgan CS2 demo fayllari, ulardan olingan tahlil (matchlar, raundlar, statistika, pozitsiyalar, lahzalar), kliplar, yaratgan jamoa va doʻstlaringiz, bildirishnoma sozlamalari.",
        "Matchdagi boshqa oʻyinchilar: demoda hammaning nomi va oʻyindagi harakatlari bor. Ularni faqat shu matchni tahlil qilish va koʻrishga ruxsati borlarga koʻrsatish uchun ishlatamiz.",
        "Foydalanish yozuvlari: AI soʻrovlari soni va narxi, API kalit ishlatilishi va xavfsizlik hamda suiiste’molga qarshi kurash uchun soʻrov ID’si bor server loglari.",
      ]],
      ["Nima uchun", [
        "Siz soʻragan xizmatni (tahlil, replay, murabbiy, klip) bajarish, xavfsizlikni saqlash va yoqsangiz email orqali bildirishnoma yuborish uchun.",
        "Shaxsiy maʼlumotni sotmaymiz va reklama uchun ishlatmaymiz.",
      ]],
      ["Maʼlumot yana kimga boradi", [
        "FACEIT va Steam: faqat kirishingiz va siz ruxsat bergan ochiq maʼlumotni oʻqish uchun.",
        "AI taʼminotchisi (hozir Anthropic): faqat AI tugmasini bossangiz, bitta matchning tuzilgan topilmalari yuboriladi; demo fayl, ismingiz yoki emailingiz yuborilmaydi. Javoblar keshlanadi.",
        "Email taʼminotchisi: faqat email bildirishnomalarini yoqsangiz va faqat oʻz manzilingizga.",
        "Siz kiritgan webhook manzillari tanlagan voqealaringizni oladi. Hosting va saqlash taʼminotchilari biz uchun shartnoma asosida ishlaydi.",
      ]],
      ["Maʼlumotingizni kim koʻradi", [
        "Matchlaringiz odatda yopiq. Sozlamalarda har boʻlim uchun Ochiq, Doʻstlar yoki Yopiq tanlaysiz. Reytingda faqat rozilik bergan va yaxlitlik qoidalaridan oʻtgan oʻyinchilar koʻrinadi.",
        "Jamoa aʼzolari faqat jamoaga ulashganingizni koʻradi. Match yaxlitlik belgilari tekshiruv uchun ishora, ayblov emas.",
      ]],
      ["Qancha saqlaymiz", [
        "Akkaunt maʼlumoti akkauntni oʻchirguningizcha. Xom demo fayllar operator belgilagan muddatdan keyin oʻchiriladi [muddat, ishga tushirishdan oldin belgilanadi]; avval ogohlantiramiz va faylni qayta yuklashingiz mumkin. Tahlil statistikasi siz oʻchirguningizcha yoki akkaunt oʻchguncha qoladi.",
        "Zaxira nusxalar [zaxira saqlash muddati, belgilanadi] jadvali boʻyicha almashtiriladi.",
      ]],
      ["Huquqlaringiz", [
        "Sozlamalarda hamma maʼlumotingizni yuklab olish (JSON) va akkauntni oʻchirish mumkin. Oʻchirilganda profil va kontentingiz olib tashlanadi; boshqa oʻyinchilar bilan umumiy demo ular uchun qoladi, faqat sizning bogʻlanishingiz olinadi.",
        "Yuqoridagi aloqa orqali maʼlumotga kirish, tuzatish, oʻchirish yoki qayta ishlashga eʼtiroz bildirishni ham soʻrashingiz, maʼlumotlarni himoya qilish organiga shikoyat qilishingiz mumkin.",
      ]],
      ["Xavfsizlik", ["Parollar xeshlanadi, API kalit va qurilma tokenlari faqat xesh koʻrinishida saqlanadi, desktop agent tokeni Windows DPAPI bilan shifrlanadi, webhooklar imzolanadi. Mukammal xavfsiz tizim yoʻq; muammo topsangiz yuqoridagi aloqaga yozing."]],
      ["Cookie va mahalliy saqlash", ["Kirish tokeni va til tanlovingiz brauzer mahalliy xotirasida saqlanadi. Reklama yoki saytlararo kuzatuv cookie’lari ishlatilmaydi."]],
      ["Bolalar", ["Xizmat 13 yoshgacha (yoki sizning davlatingizdagi talab qilinadigan yoshgacha) boʻlgan bolalar uchun emas."]],
      ["Oʻzgarishlar", ["Oʻzgarishlarni shu yerda eʼlon qilamiz, muhimlarini ilovada ham bildiramiz."]],
    ],
  },
};

const TERMS: Record<"en" | "uz", Doc> = {
  en: {
    title: "Terms of Service", updated: "Draft v0.1",
    draft: "Draft for review. A lawyer must check and complete it (operator, governing law, liability wording) before launch.",
    sections: [
      ["The service", ["DemoLens analyses Counter-Strike 2 demo files and shows statistics, replays, highlights, coaching tips and clips. By using it you accept these terms."]],
      ["Not affiliated", ["DemoLens is an independent project. It is not affiliated with, endorsed by or sponsored by Valve, FACEIT or any game publisher. Names and trademarks belong to their owners."]],
      ["Your account", [
        "You are responsible for your account and for keeping your sign-in, API keys and devices secure. Give us accurate information. Do not share your account.",
        "You may use the service only for demos of matches you played in or have the right to analyse.",
      ]],
      ["Acceptable use", [
        "Do not upload unlawful content, malware or files that are not CS2 demos; do not harass, doxx or publicly accuse players; do not try to break, overload or scrape the service or bypass limits, quotas or privacy settings; do not resell the service or its data.",
        "Do not use the service to cheat or to help others cheat.",
      ]],
      ["Analysis and integrity flags", ["Statistics, coaching tips, AI explanations and integrity flags are automated estimates and can be wrong. They are information, not proof, and must not be presented as an accusation of cheating."]],
      ["Your content", [
        "You keep your rights. You give us a limited licence to store and process your uploads to provide the service, and to show them to the people you allow.",
        "Raw demo files may be deleted after the retention period described in the Privacy Policy.",
      ]],
      ["Developer API and webhooks", ["API keys are personal, read-only and rate-limited. Keep them secret, and verify webhook signatures. We may revoke keys that abuse the service."]],
      ["Plans and payments", ["Free and Pro plans have limits shown in Settings. Paid plans are not available yet; their prices and terms will be published before they are sold."]],
      ["Availability", ["The service is provided as is, may change or be unavailable, and features may be added or removed. We try to give notice of significant changes."]],
      ["Liability", ["To the extent the law allows, we are not liable for indirect or consequential loss, and our total liability is limited to what you paid us in the last 12 months [to be confirmed by a lawyer]. Nothing here limits rights you cannot waive by law."]],
      ["Ending", ["You can delete your account at any time in Settings. We may suspend or end accounts that break these terms."]],
      ["Law and contact", ["These terms are governed by the law of [jurisdiction]. Contact: [email]."]],
    ],
  },
  uz: {
    title: "Foydalanish shartlari", updated: "Qoralama v0.1",
    draft: "Tekshirish uchun qoralama. Ishga tushirishdan oldin yurist tekshirib toʻldirishi kerak (operator, amaldagi qonun, javobgarlik matni).",
    sections: [
      ["Xizmat", ["DemoLens Counter-Strike 2 demo fayllarini tahlil qilib statistika, replay, lahzalar, murabbiy maslahatlari va kliplarni koʻrsatadi. Foydalanib, shu shartlarni qabul qilasiz."]],
      ["Bogʻliq emas", ["DemoLens mustaqil loyiha. U Valve, FACEIT yoki boshqa oʻyin nashriyoti bilan bogʻliq emas, ular tomonidan tasdiqlanmagan yoki homiylik qilinmagan. Nomlar va savdo belgilari egalariga tegishli."]],
      ["Akkauntingiz", [
        "Akkauntingiz, kirish maʼlumotlaringiz, API kalitlaringiz va qurilmalaringiz xavfsizligi uchun oʻzingiz javob berasiz. Toʻgʻri maʼlumot bering. Akkauntni boshqalarga bermang.",
        "Xizmatdan faqat oʻzingiz qatnashgan yoki tahlil qilishga haqqingiz bor matchlar demolari uchun foydalaning.",
      ]],
      ["Ruxsat etilgan foydalanish", [
        "Qonunga xilof kontent, zararli dastur yoki CS2 demosi boʻlmagan fayl yuklamang; oʻyinchilarni haqoratlamang, shaxsiy maʼlumotini ochmang va ommaviy ayblamang; xizmatni buzishga, ortiqcha yuklashga, maʼlumotni avtomatik yigʻishga, limit, kvota yoki maxfiylik sozlamalarini aylanib oʻtishga urinmang; xizmat yoki maʼlumotni qayta sotmang.",
        "Xizmatdan aldash uchun yoki boshqalarga aldashda yordam berish uchun foydalanmang.",
      ]],
      ["Tahlil va yaxlitlik belgilari", ["Statistika, murabbiy maslahatlari, AI tushuntirishlari va yaxlitlik belgilari avtomatik baho boʻlib, xato boʻlishi mumkin. Bu maʼlumot, isbot emas va aldashda ayblov sifatida taqdim etilmasligi kerak."]],
      ["Kontentingiz", [
        "Huquqlar sizda qoladi. Xizmatni koʻrsatish uchun yuklaganlaringizni saqlash va qayta ishlashga hamda siz ruxsat berganlarga koʻrsatishga bizga cheklangan litsenziya berasiz.",
        "Xom demo fayllar Maxfiylik siyosatida yozilgan saqlash muddatidan keyin oʻchirilishi mumkin.",
      ]],
      ["Dasturchi API va webhooklar", ["API kalitlar shaxsiy, faqat oʻqish uchun va tezligi cheklangan. Ularni sir saqlang va webhook imzolarini tekshiring. Xizmatni suiiste’mol qilgan kalitlarni bekor qilishimiz mumkin."]],
      ["Tariflar va toʻlovlar", ["Free va Pro tariflarning limitlari Sozlamalarda koʻrsatilgan. Pullik tariflar hali mavjud emas; narx va shartlari sotuvdan oldin eʼlon qilinadi."]],
      ["Mavjudlik", ["Xizmat “boricha” taqdim etiladi, oʻzgarishi yoki vaqtincha ishlamasligi mumkin, imkoniyatlar qoʻshilishi yoki olib tashlanishi mumkin. Muhim oʻzgarishlar haqida oldindan xabar berishga harakat qilamiz."]],
      ["Javobgarlik", ["Qonun ruxsat etgan darajada bilvosita yoki oqibat zararlari uchun javob bermaymiz, umumiy javobgarligimiz oxirgi 12 oyda bizga toʻlaganingiz bilan cheklanadi [yurist tasdiqlashi kerak]. Bu yerdagi hech narsa qonun bilan voz kechib boʻlmaydigan huquqlaringizni cheklamaydi."]],
      ["Tugatish", ["Akkauntni istalgan payt Sozlamalarda oʻchirishingiz mumkin. Shartlarni buzgan akkauntlarni toʻxtatishimiz yoki yopishimiz mumkin."]],
      ["Qonun va aloqa", ["Shartlarga [yurisdiksiya] qonuni qoʻllanadi. Aloqa: [email]."]],
    ],
  },
};

const LABELS = {
  en: { legal: "Legal", privacy: "Privacy Policy", terms: "Terms of Service" },
  uz: { legal: "Huquqiy", privacy: "Maxfiylik siyosati", terms: "Foydalanish shartlari" },
  ru: {
    legal: "Правовая информация",
    privacy: "Политика конфиденциальности",
    terms: "Условия использования",
    fallback: "Документ доступен на английском языке.",
  },
  tr: {
    legal: "Yasal bilgiler",
    privacy: "Gizlilik politikası",
    terms: "Kullanım koşulları",
    fallback: "Bu belge İngilizce olarak sunulmaktadır.",
  },
  es: {
    legal: "Información legal",
    privacy: "Política de privacidad",
    terms: "Condiciones de servicio",
    fallback: "Este documento está disponible en inglés.",
  },
  pt: {
    legal: "Informações legais",
    privacy: "Política de privacidade",
    terms: "Termos de serviço",
    fallback: "Este documento está disponível em inglês.",
  },
  de: {
    legal: "Rechtliche Hinweise",
    privacy: "Datenschutzerklärung",
    terms: "Nutzungsbedingungen",
    fallback: "Dieses Dokument ist auf Englisch verfügbar.",
  },
  fr: {
    legal: "Informations légales",
    privacy: "Politique de confidentialité",
    terms: "Conditions d’utilisation",
    fallback: "Ce document est disponible en anglais.",
  },
};

export function LegalPage({ kind }: { kind: "privacy" | "terms" }) {
  const { lang } = useI18n();
  const labels = LABELS[lang];
  const documentLanguage = lang === "uz" ? "uz" : "en";
  const d = (kind === "privacy" ? PRIVACY : TERMS)[documentLanguage];
  const other = kind === "privacy" ? "terms" : "privacy";
  return (
    <div className="mx-auto min-h-dvh max-w-3xl px-4 py-8">
      <div className="flex items-center justify-between"><Logo href="/" /><LangSwitch /></div>
      <main id="main" className="mt-8">
        {"fallback" in labels && <p role="note" className="mb-4 text-sm text-muted">{labels.fallback}</p>}
        <article lang={documentLanguage}>
          <h1 className="text-3xl font-bold">{d.title}</h1>
          <p className="mt-1 text-sm text-muted">{d.updated}</p>
          <p role="note" className="mt-4 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm text-warning">{d.draft}</p>
          {d.sections.map(([h, ps], i) => (
            <section key={h} className="mt-6">
              <h2 className="text-lg font-semibold">{i + 1}. {h}</h2>
              {ps.map((p) => <p key={p} className="mt-2 text-sm leading-relaxed text-muted">{p}</p>)}
            </section>
          ))}
        </article>
        <p className="mt-10 border-t border-line pt-4 text-sm"><Link href={`/${other}`} className="text-primary hover:underline">{labels[other]}</Link></p>
      </main>
    </div>
  );
}

export function LegalLinks({ className = "" }: { className?: string }) {
  const { lang } = useI18n();
  const labels = LABELS[lang];
  return (
    <nav aria-label={labels.legal} className={`flex flex-wrap justify-center gap-4 text-xs text-muted ${className}`}>
      <Link href="/privacy" className="hover:text-ink">{labels.privacy}</Link>
      <Link href="/terms" className="hover:text-ink">{labels.terms}</Link>
    </nav>
  );
}
