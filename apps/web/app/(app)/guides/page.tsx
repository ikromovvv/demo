"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, BookOpen, ChevronDown, CircleHelp, Film, Layers, LifeBuoy, Link2, Search, Settings, Wallet, X } from "lucide-react";
import { useI18n } from "@/lib/i18n";

type Copy = readonly [en: string, uz: string, ru: string];
type Topic = [question: Copy, answer: Copy, href: keyof typeof destinations];
const destinations = {
  "/settings#steam": ["Steam", "Steam", "Steam"],
  "/settings#faceit": ["FACEIT", "FACEIT", "FACEIT"],
  "/settings#security": ["Security", "Xavfsizlik", "Безопасность"],
  "/settings#notifications": ["Notifications", "Bildirishnomalar", "Уведомления"],
  "/settings#language": ["Language", "Til", "Язык"],
  "/settings#account": ["Account", "Akkaunt", "Аккаунт"],
  "/matches": ["Matches", "Matchlar", "Матчи"],
  "/highlights": ["Highlights", "Lavhalar", "Моменты"],
  "/montage": ["Montage", "Montaj", "Монтаж"],
  "/leaderboard": ["Leaderboard", "Reyting", "Рейтинг"],
  "/pro": ["Plans", "Tariflar", "Тарифы"],
  "/pro#hist": ["Billing history", "To‘lovlar tarixi", "История платежей"],
  "/pro#promo": ["Promo codes", "Promokodlar", "Промокоды"],
  "/support": ["Contact support", "Yordamga yozish", "Написать в поддержку"],
} as const;

const groups: { label: Copy; icon: typeof Film; topics: Topic[] }[] = [
  { label: ["Accounts & imports", "Akkaunt va import", "Аккаунты и импорт"], icon: Link2, topics: [
    [["How do I link Steam?", "Steam’ni qanday ulayman?", "Как привязать Steam?"],
      ["Open Settings and choose Steam. Sign in on Steam’s own page. Keep your password and session cookies private.",
       "Sozlamalarda Steam’ni tanlang. Steam sahifasida tizimga kiring. Parol va sessiya cookie fayllarini hech kimga bermang.",
       "Выберите Steam в настройках и войдите на странице Steam. Никому не передавайте пароль и файлы cookie сеанса."], "/settings#steam"],
    [["Why does match history need two codes?", "Match tarixi uchun nega ikkita kod kerak?", "Зачем для истории матчей два кода?"],
      ["Steam sign-in confirms your identity. To verify history access, enter your CS2 game authentication code and a recent match sharing code in Steam settings here. Never send them to support.",
       "Steam orqali kirish shaxsingizni tasdiqlaydi. Tarixga ruxsatni tekshirish uchun shu ilovaning Steam sozlamalarida CS2 ruxsat kodi va yaqindagi match ulashish kodini kiriting. Ularni yordam xizmatiga yubormang.",
       "Вход через Steam подтверждает личность. Для проверки доступа к истории введите в настройках Steam здесь код авторизации CS2 и код недавнего матча. Не отправляйте их в поддержку."], "/settings#steam"],
    [["How do I connect FACEIT?", "FACEIT’ni qanday ulayman?", "Как подключить FACEIT?"],
      ["Choose FACEIT in Settings and confirm the account. Check Matches for history. Downloading demos requires separate server access.",
       "Sozlamalarda FACEIT’ni tanlang va akkauntni tasdiqlang. Tarixni Matchlar bo‘limida ko‘ring. Demo olish uchun serverga alohida ruxsat kerak.",
       "Выберите FACEIT в настройках и подтвердите аккаунт. История появится в матчах. Для скачивания демо серверу требуется отдельный доступ."], "/settings#faceit"],
    [["Which demo file can I upload?", "Qaysi demo faylini yuboraman?", "Какой файл можно загрузить?"],
      ["Choose a CS2 .dem file in Matches. If it came in an archive, extract the demo on your device first.",
       "Matchlar bo‘limida CS2 uchun .dem faylini tanlang. Arxiv ichidagi demoni avval qurilmangizga oching.",
       "В матчах выберите файл CS2 с расширением .dem. Если он в архиве, сначала распакуйте его на устройстве."], "/matches"],
    [["What do errors 403 and 429 mean?", "403 va 429 xatolari nimani bildiradi?", "Что означают ошибки 403 и 429?"],
      ["A FACEIT download error 403 means access was refused. Support can check server permissions. A 429 means the request limit was reached. Wait before retrying.",
       "FACEIT’dan demo olishda 403 ruxsat rad etilganini bildiradi. Yordam xizmati server ruxsatini tekshira oladi. 429 so‘rovlar chegarasiga yetganingizni bildiradi. Biroz kutib qayta urining.",
       "При скачивании с FACEIT код 403 означает отказ в доступе. Поддержка может проверить права сервера. При 429 исчерпан лимит запросов. Повторите попытку позже."], "/support"],
    [["Why is an older match missing a replay?", "Eski matchda nega replay yo‘q?", "Почему у старого матча нет повтора?"],
      ["A match summary alone has no player paths. Open the match to check analysis status. If the original demo has expired, use your own saved copy to restore it.",
       "Match xulosasida o‘yinchilar yo‘li bo‘lmaydi. Matchni ochib, tahlil holatini tekshiring. Demo muddati tugagan bo‘lsa, saqlangan nusxangizni qayta yuboring.",
       "В сводке нет траекторий игроков. Проверьте статус анализа в матче. Если срок хранения демо истёк, загрузите сохранённую копию."], "/matches"],
  ] },
  { label: ["Clips & export", "Lavhalar va eksport", "Клипы и экспорт"], icon: Film, topics: [
    [["Where are my best plays?", "Eng yaxshi lahzalarim qayerda?", "Где мои лучшие моменты?"],
      ["Open Highlights and filter by type. A detected play is available for review before you render an MP4.",
       "Lavhalarni ochib, turi bo‘yicha saralang. Topilgan lahzani MP4 tayyorlashdan avval ko‘rish mumkin.",
       "Откройте моменты и выберите тип. Найденный эпизод можно изучить до создания MP4."], "/highlights"],
    [["Which export shape should I choose?", "Eksport uchun qaysi format qulay?", "Какой формат выбрать для видео?"],
      ["Choose 16:9 for widescreen, 9:16 for vertical video or 1:1 for square. A template can lock its aspect ratio.",
       "Keng ekran uchun 16:9, tik video uchun 9:16, kvadrat uchun 1:1 tanlang. Ayrim shablonlarda format belgilangan.",
       "Выберите 16:9 для широкого экрана, 9:16 для вертикального ролика или 1:1 для квадрата. Шаблон может фиксировать формат."], "/montage"],
    [["How do I set FPS and HUD?", "FPS va HUD’ni qanday sozlayman?", "Как настроить FPS и HUD?"],
      ["Open the export options. Choose 60 or 120 FPS, check the HUD and review the credit cost before confirming.",
       "Eksport sozlamalarida 60 yoki 120 FPS tanlang. Tasdiqlashdan oldin HUD va kredit narxini tekshiring.",
       "В параметрах экспорта выберите 60 или 120 FPS. Перед подтверждением проверьте HUD и стоимость в кредитах."], "/montage"],
    [["Can I include voice chat?", "Ovozli chatni qo‘sha olamanmi?", "Можно добавить голосовой чат?"],
      ["Voice chat is unavailable in the export controls. Game audio depends on the recording. Play the finished clip to check it.",
       "Eksportda ovozli chatni qo‘shish hozircha mavjud emas. O‘yin ovozi yozuvga bog‘liq. Tayyor lavhani ochib tinglang.",
       "Добавить голосовой чат при экспорте пока нельзя. Звук игры зависит от записи. Проверьте его в готовом клипе."], "/highlights"],
    [["Can I change the look of a clip?", "Lavha ko‘rinishini o‘zgartira olamanmi?", "Как изменить стиль клипа?"],
      ["Try a montage template and adjust the available effects. Character replacements are unavailable.",
       "Montaj shablonini tanlab, mavjud effektlarni sozlang. O‘yinchi modelini almashtirish hozircha mavjud emas.",
       "Выберите шаблон монтажа и настройте доступные эффекты. Замена моделей персонажей пока недоступна."], "/montage"],
    [["Can I upload my own music?", "O‘z musiqamni yuklay olamanmi?", "Можно загрузить свою музыку?"],
      ["The editor has no personal track upload. You can add music you have rights to in a separate editor after export.",
       "Muharrirda shaxsiy trek yuklash imkoniyati yo‘q. Eksportdan so‘ng boshqa muharrirda foydalanish huquqingiz bor musiqani qo‘shishingiz mumkin.",
       "В редакторе нет загрузки своих треков. После экспорта в другом редакторе можно добавить музыку, на которую у вас есть права."], "/montage"],
  ] },
  { label: ["Storage & sharing", "Saqlash va ulashish", "Хранение и доступ"], icon: Layers, topics: [
    [["Why has a video link expired?", "Video havolasi nega eskirdi?", "Почему ссылка на видео устарела?"],
      ["Playback links expire. Reopen the clip to get a fresh link if the file is still stored. Save important exports on your device.",
       "Ijro havolasining muddati cheklangan. Fayl saqlangan bo‘lsa, lavhani qayta ochib yangi havola oling. Muhim videolarni qurilmangizga saqlang.",
       "Ссылки действуют ограниченное время. Откройте клип заново, чтобы получить новую ссылку, если файл ещё хранится. Сохраните важные видео на устройстве."], "/highlights"],
    [["What if a render fails?", "Video tayyorlashda xato bo‘lsa-chi?", "Что делать, если рендер не удался?"],
      ["Check whether the job is still retrying. After a final failure, check your credit balance. If it looks wrong, contact support with the clip ID.",
       "Qayta urinish davom etayotganini tekshiring. Yakuniy xatodan so‘ng balansga qarang. Tafovut bo‘lsa, lavha ID’si bilan yordamga murojaat qiling.",
       "Проверьте, идёт ли повторная попытка. После окончательного сбоя проверьте баланс. При расхождении сообщите поддержке ID клипа."], "/settings#account"],
    [["Does a public profile publish my clips?", "Ochiq profil lavhalarimni ham e’lon qiladimi?", "Публикует ли открытый профиль мои клипы?"],
      ["Your private clips stay private when you open your profile. Choose the audience for stats and matches separately. Keep playback links private.",
       "Profilni ochsangiz ham yopiq lavhalaringiz yopiq qoladi. Statistika va matchlarni kim ko‘rishini alohida tanlang. Ijro havolalarini tarqatmang.",
       "При открытии профиля личные клипы остаются закрытыми. Доступ к статистике и матчам задаётся отдельно. Не передавайте ссылки на просмотр."], "/settings#security"],
    [["Is there a weekly clip contest?", "Haftalik lavha tanlovi bormi?", "Есть еженедельный конкурс клипов?"],
      ["There is no weekly clip contest here. The leaderboard compares eligible player results. Uploading a clip does not enter a prize draw.",
       "Hozircha haftalik lavha tanlovi yo‘q. Reytingda talablarga mos o‘yinchilar natijalari solishtiriladi. Lavha yuborish sovrinli o‘yinga ariza bermaydi.",
       "Еженедельного конкурса клипов пока нет. Рейтинг сравнивает подходящие результаты игроков. Загрузка клипа не даёт участия в розыгрыше."], "/leaderboard"],
    [["How does 3D replay work?", "3D replay qanday ishlaydi?", "Как устроен 3D-повтор?"],
      ["Open a match with recorded positions. The 3D view reconstructs movement from samples and requires WebGL. For the in-game camera, use a rendered clip.",
       "Pozitsiyalari yozilgan matchni oching. 3D rejim harakatni yozuvdan tiklaydi va WebGL talab qiladi. O‘yin kamerasi uchun tayyor videoni ko‘ring.",
       "Откройте матч с записанными позициями. Режим 3D восстанавливает движение по отсчётам и требует WebGL. Игровая камера доступна в готовом видео."], "/matches"],
  ] },
  { label: ["Plans & credits", "Tarif va kreditlar", "Тарифы и кредиты"], icon: Wallet, topics: [
    [["Where is my balance?", "Balansim qayerda?", "Где посмотреть баланс?"],
      ["Open Account in Settings to see your credits. The export dialog shows the cost of your selected options.",
       "Sozlamalarda Akkaunt bo‘limini ochib kreditlarni ko‘ring. Eksport oynasida tanlangan parametrlar narxi chiqadi.",
       "Откройте раздел аккаунта в настройках. Там виден баланс кредитов, а в окне экспорта указана стоимость выбранных параметров."], "/settings#account"],
    [["Where can I check payments?", "To‘lovlarni qayerda tekshiraman?", "Где проверить платежи?"],
      ["Open Pro and review your billing history. For a missing payment, send its reference to support. Never send card details.",
       "Pro bo‘limida to‘lovlar tarixini ko‘ring. To‘lov topilmasa, uning raqamini yordam xizmatiga yozing. Karta ma’lumotlarini yubormang.",
       "Откройте историю платежей в Pro. Если платежа нет, передайте поддержке его номер. Не отправляйте данные карты."], "/pro#hist"],
    [["Do invitations earn daily bonuses?", "Takliflar uchun kunlik bonus bormi?", "Есть ежедневный бонус за приглашения?"],
      ["A friend request does not add credits. Check your current plan and limits in Settings before placing an order.",
       "Do‘stlik so‘rovi kredit qo‘shmaydi. Buyurtmadan oldin Sozlamalarda amaldagi tarif va limitlarni tekshiring.",
       "Заявка в друзья не начисляет кредиты. Перед заказом проверьте текущий тариф и лимиты в настройках."], "/settings#account"],
    [["How do I use a promo code?", "Promokodni qanday ishlataman?", "Как применить промокод?"],
      ["Enter your code in Pro and submit it once. Check the result and billing history before trying again.",
       "Pro bo‘limida kodni kiritib, bir marta yuboring. Takrorlashdan oldin natija va to‘lovlar tarixini tekshiring.",
       "Введите код в разделе Pro и отправьте один раз. Перед повтором проверьте результат и историю платежей."], "/pro#promo"],
  ] },
  { label: ["Settings & support", "Sozlamalar va yordam", "Настройки и поддержка"], icon: Settings, topics: [
    [["How do I link Telegram?", "Telegram’ni qanday ulayman?", "Как подключить Telegram?"],
      ["Open Notifications in Settings. If Telegram is enabled, follow the bot link there and start the bot. Check the connection status back in Settings.",
       "Sozlamalarda Bildirishnomalarni oching. Telegram yoqilgan bo‘lsa, shu yerdagi havoladan botni ishga tushiring. Sozlamalarga qaytib ulanishni tekshiring.",
       "Откройте уведомления в настройках. Если Telegram доступен, перейдите по ссылке и запустите бота. Вернитесь в настройки и проверьте подключение."], "/settings#notifications"],
    [["Does analysis automatically create videos?", "Tahlil avtomatik video yaratadimi?", "Анализ автоматически создаёт ролики?"],
      ["Analysis finds statistics and highlights. To create a video, choose a moment and confirm its export options. Check the cost first.",
       "Tahlil statistika va lahzalarni topadi. Video uchun lahzani tanlang, narxini tekshiring va eksport sozlamalarini tasdiqlang.",
       "Анализ находит статистику и моменты. Для видео выберите эпизод, проверьте стоимость и подтвердите параметры экспорта."], "/highlights"],
    [["How do I sign out on another device?", "Boshqa qurilmadagi seansni qanday yopaman?", "Как выйти на другом устройстве?"],
      ["Open Security and review active sessions. End the selected session or sign out everywhere else. Keep a working login method before unlinking an account.",
       "Xavfsizlik bo‘limida faol seanslarni ko‘ring. Tanlangan seansni yoki barcha boshqa seanslarni yoping. Akkauntni uzishdan oldin kirishning boshqa usulini saqlang.",
       "В разделе безопасности проверьте сеансы. Завершите нужный или все остальные. Перед отвязкой аккаунта сохраните другой способ входа."], "/settings#security"],
    [["Where can I change language and time?", "Til va vaqtni qayerda o‘zgartiraman?", "Как изменить язык и время?"],
      ["Open Language in Settings. Choose a language and check the time zone and clock format if match times look wrong.",
       "Sozlamalarda Til bo‘limini oching. Tilni tanlang. Match vaqti noto‘g‘ri chiqsa, vaqt mintaqasi va soat formatini tekshiring.",
       "Откройте раздел языка в настройках. Выберите язык. Если время матчей неверно, проверьте часовой пояс и формат часов."], "/settings#language"],
    [["What should I send to support?", "Yordam xizmatiga nima yuboraman?", "Что отправить в поддержку?"],
      ["Describe the steps and error. Include a match, clip or payment ID if relevant. Remove passwords, login codes, tokens and private URLs from text and screenshots.",
       "Qadamlar va xatoni yozing. Zarur bo‘lsa match, lavha yoki to‘lov ID’sini qo‘shing. Matn va rasmdan parol, kirish kodi, token va shaxsiy havolalarni olib tashlang.",
       "Опишите действия и ошибку. Если нужно, укажите ID матча, клипа или платежа. Уберите пароли, коды входа, токены и личные ссылки из текста и снимков экрана."], "/support"],
  ] },
];

const normalize = (value: string) => value.toLowerCase().replace(/['’‘ʻʼ]/g, "").replace(/\s+/g, " ").trim();

export default function GuidesPage() {
  const { lang } = useI18n();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState(-1);
  const locale = lang === "uz" || lang === "ru" ? lang : "en";
  const text = (copy: Copy) => copy[locale === "uz" ? 1 : locale === "ru" ? 2 : 0];
  const terms = normalize(search).split(" ");
  const matches = groups.map(({ topics, label }) => topics.filter(([question, answer, href]) => {
    const content = normalize([label, question, answer, destinations[href]].map(text).join(" "));
    return terms.every(term => content.includes(term));
  }));
  const filters = [
    { icon: Layers, label: text(["All topics", "Barcha mavzular", "Все темы"]), count: matches.flat().length },
    ...groups.map(({ icon, label }, i) => ({ icon, label: text(label), count: matches[i].length })),
  ];
  const current = filters[category + 1];
  const placeholder = text(["Search guides and answers", "Qo‘llanma va javoblarni qidiring", "Поиск по вопросам и ответам"]);
  const reset = () => { setCategory(-1); setSearch(""); };
  return (
    <div lang={locale} className="mx-auto max-w-5xl space-y-6">
      <header className="card-glow relative isolate overflow-hidden px-5 py-7 sm:p-9">
        <div aria-hidden="true" className="grid-bg absolute inset-0 -z-10" />
        <BookOpen aria-hidden="true" strokeWidth={1.2} className="absolute -right-6 top-0 -z-10 hidden h-64 w-64 -rotate-12 text-primary/20 md:block" />
        <p className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-cyan">
          <CircleHelp aria-hidden="true" size={16} /> DemoLens
        </p>
        <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">
          {text(["Guides & answers", "Qo‘llanmalar va javoblar", "Руководства и ответы"])}
        </h1>
        <div className="relative mt-5 max-w-xl">
          <Search size={19} aria-hidden="true" className="absolute left-4 top-1/2 -translate-y-1/2 text-muted" />
          <input value={search} placeholder={placeholder} aria-label={placeholder}
            onChange={event => { setSearch(event.target.value); setCategory(-1); }}
            onKeyDown={event => { if (event.key === "Escape") reset(); }}
            className="w-full rounded-xl border border-line bg-bg py-3.5 pl-12 pr-11 text-sm placeholder:text-muted focus:border-cyan" />
          {search && <button onClick={reset} aria-label={text(["Clear", "Tozalash", "Очистить"])}
            className="absolute right-1 top-1/2 -translate-y-1/2 rounded-lg p-3 text-muted hover:text-ink">
            <X size={17} aria-hidden="true" />
          </button>}
        </div>
      </header>
      <div className="grid items-start gap-6 md:grid-cols-[15rem_minmax(0,1fr)]">
        <aside className="min-w-0 space-y-4 md:sticky md:top-24">
          <div role="group" aria-label={text(["Topics", "Mavzular", "Темы"])}
            className="flex gap-2 overflow-x-auto p-1 md:flex-col md:overflow-visible">
            {filters.map(({ label, icon: Icon, count }, i) => (
              <button key={i} aria-pressed={category === i - 1} onClick={() => setCategory(i - 1)}
                className="flex shrink-0 items-center gap-3 rounded-xl border border-line px-3 py-3 text-left text-sm text-muted hover:bg-elevated hover:text-ink aria-pressed:border-cyan/40 aria-pressed:bg-cyan/10 aria-pressed:text-cyan">
                <Icon size={17} aria-hidden="true" className="shrink-0" />
                <span className="flex-1 font-medium">{label}</span>
                <span className="font-mono text-xs">{count}</span>
              </button>
            ))}
          </div>
          <Link href="/support" className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-cyan hover:underline">
            <LifeBuoy size={17} aria-hidden="true" />{text(destinations["/support"])}<ArrowRight size={15} aria-hidden="true" />
          </Link>
        </aside>
        <section className="min-w-0 space-y-4" aria-labelledby="topic-title">
          <h2 id="topic-title" aria-live="polite" className="flex items-center gap-3 text-lg font-semibold">
            {current.label} <span className="rounded-md bg-elevated px-2 py-0.5 font-mono text-sm text-muted">{current.count}</span>
          </h2>
          {!current.count && <div className="card space-y-3 p-6">
            <p>{text(["No matching answers. Try a shorter search.", "Javob topilmadi. Qisqaroq so‘z bilan qidiring.", "Ответов нет. Попробуйте более короткий запрос."])}</p>
            <button className="text-sm font-medium text-cyan hover:underline" onClick={reset}>{filters[0].label}</button>
          </div>}
          {groups.map(({ label, topics }, i) => (category === -1 || i === category) && matches[i].length > 0 && (
            <div key={i} className="space-y-2">
              {category === -1 && <h3 className="pt-1 text-sm font-medium text-muted">{text(label)}</h3>}
              <div className="card divide-y divide-line">
                {matches[i].map(topic => {
                  const [question, answer, href] = topic;
                  return (
                    <details key={topics.indexOf(topic)} className="group">
                      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 rounded-xl px-4 py-4 text-sm font-semibold hover:text-cyan group-open:text-cyan sm:px-5 sm:text-base [&::-webkit-details-marker]:hidden">
                        {text(question)}
                        <ChevronDown size={17} aria-hidden="true" className="shrink-0 text-muted group-open:rotate-180 motion-safe:transition-transform" />
                      </summary>
                      <div className="space-y-3 px-4 pb-5 text-sm leading-relaxed sm:px-5">
                        <p className="text-muted">{text(answer)}</p>
                        <Link href={href} className="inline-flex items-center gap-1.5 font-semibold text-cyan hover:underline">
                          {text(destinations[href])}<ArrowRight size={15} aria-hidden="true" />
                        </Link>
                      </div>
                    </details>
                  );
                })}
              </div>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
