# DemoLens · ZIP dagi texnik topshiriq bilan solishtirish

## 2026-12-18 · [TZ 1.1 va 35 ta qabul mezoni](PRODUCT_ACCEPTANCE_UZ.md)

1.0 dagi 41/56 hisob yangi ko‘lam foizini bildirmaydi. Chrome’da 14 yo‘nalish, 26 FAQ javobi, do‘st profillari, Major setkasi va Dust2 R8 tekshirildi. Professional turnir oqimi, ikki profil tarixi va kalibrlangan xarita alohida qabul talab qiladi.

**2026-12-19 · 56 banddan 42 tasida asosiy yechim bor (75,0%).** Qolgan 14 band (25,0%) ichida 11 tasi qisman bajarilgan, 3 tasi ochiq. [§13.2 bo‘yicha ommaviy reliz](PROJECT_REQUIREMENTS.md#132-production-launch-gate) uchun dalillar hali yetarli emas.

U18 bo‘yicha haqiqiy Mirage klipi web buyurtmasidan shaxsiy agent va brauzerdagi MP4 yuklashgacha tasdiqlandi. §14 video bandlarining asosiy funksiyasi avval hisobga kirgan. UI qabuli 12/20 bo‘ldi. №6 bo‘yicha uch OS native CI matrisi haqiqiy replay bilan oflayn navbat qabulini tekshiradi. [Sinov natijasi](DELIVERY_UZ.md).

FACEIT’da tarix va demo olish huquqlari alohida tekshirildi. Eng so‘nggi matchning mosligi ham tasdiqlandi. Shu sababli 3 va 20-bandlar hisobga qo‘shildi. 21-banddagi avtomatik yuklash uchun alohida ruxsat va jonli sinov kerak.

ZIP dan ajratilgan texnik topshiriq bilan a761b42 dagi 1.0 nusxa satrma-satr bir xil. Hisobga [§14 dagi sakkiz bosqich](PROJECT_REQUIREMENTS.md#14-roadmap) ostida sanalgan 56 ish kirdi. Har bir ish bir xil vaznga ega. Ichki talablar, bosqichdan chiqish shartlari va KPIlar yana bir marta sanalmadi.

| Bosqich | Jami | Asos bor | Qisman | Ochiq | Asos bor, % |
|---|---:|---:|---:|---:|---:|
| 0 · Imkoniyatlarni sinash | 8 | 4 | 3 | 1 | 50,0 |
| 1 · Asosiy platforma | 9 | 9 | 0 | 0 | 100 |
| 2 · Sinxronlash va lavhalar | 8 | 6 | 2 | 0 | 75 |
| 3 · Web va jamoalar | 8 | 8 | 0 | 0 | 100 |
| 4 · Replay va video | 6 | 5 | 1 | 0 | 83,3 |
| 5 · AI murabbiy | 6 | 5 | 1 | 0 | 83,3 |
| 6 · Mobil, hamjamiyat va dasturchilar | 5 | 3 | 1 | 1 | 60 |
| 7 · Daromad va kengayish | 6 | 2 | 3 | 1 | 33,3 |
| **Jami** | **56** | **42** | **11** | **3** | **75,0** |

**Asos bor** deganda bandning asosiy funksiyasi kodda mavjud yoki talab qilingan qaror hujjatlashtirilgani tushuniladi. **Qisman** bo‘lsa, asosiy jarayonning bir qismi yoki bandning o‘zida talab qilingan sinov yetishmaydi. **Ochiq** bo‘lsa, aynan shu imkoniyat ishga tushirilgani yoki sinalganiga dalil topilmadi. Qisman ishlarga ball berilmadi. Foiz faqat §14 bo‘yicha qamrovni bildiradi. Qolgan mehnat hajmi va relizga tayyorlik uchun foiz hisoblanmadi.

Quyidagi raqamlar ZIP dagi tartib bo‘yicha berildi. Qavsdagi raqam [ochiq ishlar ro‘yxatidagi](OPEN_REQUIREMENTS.md) eski raqam. Kod va test havolalari qamrovni ko‘rsatadi. Sinov qayerda o‘tgani [ish rejasida](PRODUCTION_PLAN.md) va [Windows jurnalida](WINDOWS_HANDOFF.md) qayd etilgan.

## 0 · Imkoniyatlarni sinash

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 1 | Steam orqali kirish va match topish (1) | Qisman | Foydalanuvchi [Steam OpenID](../services/core-api/accounts/steam.py) orqali kirish paytida o‘z akkauntini ko‘rdi. Match tarixiga ruxsat va fon tekshiruvi jonli tasdiqlangan. Yangi Steam matchi bilan sinov kutishga bog‘lanmay davom ettirilmoqda. |
| 2 | Game Coordinator orqali demo olish (2) | Ochiq | [Manbalar tahlili](PHASE0_REPORT.md) GC ruxsati, cheklovlari va ishlaydigan yuklash usulini ochiq qoldirgan. Steam paroli yoki sessiya cookie fayli olinmaydi. |
| 3 | FACEIT ma’lumoti va demo huquqini alohida sinash (3) | Asos bor | Data API orqali 71 ta match olindi va tanlangan match tarkibi tekshirildi. Shu kalit bilan demo havolasini imzolashga HTTP 403 qaytdi. [Downloads uchun alohida ruxsat](FACEIT_DOWNLOADS_REQUEST.md) kerak. |
| 4 | Demo qancha vaqt mavjudligini o‘lchash (4) | Qisman | [Kuzatuv vositasi](../scripts/DEMO_AVAILABILITY.md) bor. Ikki haqiqiy FACEIT demosida 21 soat 39 daqiqa va 50 soat 14 daqiqadan keyin yuklash tasdiqlandi. Birinchi aniq rad javobi va Steam kuzatuvi ochiq. |
| 5 | Ruxsatli real demolarda parser aniqligi (5) | Qisman | [14 FACEIT matchida](PHASE0_REPORT.md) K/D/A 11 tasida to‘liq mos kelgan. [Mirage testi](../services/core-api/matches/test_real_demo.py) takroriy natijani tekshiradi. Yangi [etalon sinovida](../services/parser-worker/BENCHMARK.md) ikki FACEIT demosida 6/6 rasmiy K/D/A qiymati mos keldi. POV’dan tekshirilgan bitta o‘yinchi va raundda clutch mos. To‘liq highlight qamrovi va boshqa manbalar ochiq. |
| 6 | Desktop agentini turli OS larda sinash (6) | Asos bor | [Native CI matrisi](../.github/workflows/ci.yml) Windows, Linux va macOS’da xesh bilan bog‘langan real replay orqali papka ruxsati, dublikat, pauza, tahlil va bekor qilishni tekshiradi. Windows’da shaxsiy haqiqiy Mirage ham sinaldi. Grafik ilova va Steam integratsiyasi qabuli alohida. |
| 7 | Minimal replay va video jarayonini sinash (7) | Asos bor | [Windows’da](WINDOWS_HANDOFF.md) oflayn Mirage va haqiqiy FACEIT Dust2 demolaridan o‘yinchi nigohidagi video (POV) yozildi. Dust2 lavhasi mahalliy Django’da yopiq saqlandi. Operator navbati sinalmadi. |
| 8 | Xavflar va davom etish qarori | Asos bor | [0-bosqich hisoboti](PHASE0_REPORT.md) foydalanuvchi boshlagan importni davom ettirishni va ruxsatsiz avtomatik yuklashni yoqmaslikni belgilaydi. |

## 1 · Asosiy platforma

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 9 | Akkaunt va autentifikatsiya | Asos bor | [Seanslar](../services/core-api/accounts/test_sessions.py) va [ikki bosqichli kirish](../services/core-api/accounts/totp.py) mavjud. Tashqi provayderlar alohida tekshiriladi. |
| 10 | PostgreSQL sxemasi | Asos bor | [Match migratsiyalari](../services/core-api/matches/migrations/) va [PostgreSQL sinovlari](PRODUCTION_PLAN.md) bor. Reliz bazasida tiklash tartibi tasdiqlanishi kerak. |
| 11 | Asosiy DRF API | Asos bor | [Versiyalangan API](../services/core-api/config/urls.py) akkaunt, match, AI, tarif va qo‘llab-quvvatlash xizmatlarini ulaydi. |
| 12 | Demoni qo‘lda yuborish | Asos bor | [Import](../services/core-api/matches/ingest.py) va [real demo testi](../services/core-api/matches/test_real_demo.py) takroriy yuklash, ikki egaga bitta tahlil va begona hisobga 404 javobini qamraydi. |
| 13 | Parser ishchisi | Asos bor | [Parser](../services/parser-worker/demolens_parser/pipeline.py) fayl xeshi, versiya, match va voqealarni qaytaradi. Aniqlik 5-bandda baholandi. |
| 14 | Match va voqealar ma’lumotlari | Asos bor | [Modellar](../services/core-api/matches/models.py) va [natijani saqlash](../services/core-api/matches/tasks.py) match, raund, o‘yinchi va lavhalarni bog‘laydi. |
| 15 | O‘yinchi va match statistikasi | Asos bor | [Hisoblash qoidalari](METRICS.md) va [API testlari](../services/core-api/matches/test_analytics.py) bor. |
| 16 | Asosiy administrator vositalari | Asos bor | [Boshqaruv API](../services/core-api/adminpanel/views.py) va [ruxsat testlari](../services/core-api/adminpanel/tests.py) mavjud. |
| 17 | CI/CD va monitoring asosi | Asos bor | [CI](../.github/workflows/ci.yml) test va paket yig‘ishni, [API](../services/core-api/config/observability.py) xizmat holati va metrikalarni qamraydi. Avtomatik prod chiqarish va navbatchiga signal yetishi tasdiqlanmagan. |

## 2 · Sinxronlash va lavhalar

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 18 | Desktop uchun birinchi qo‘llab-quvvatlangan OS (11) | Qisman | [Windows render paketi](WINDOWS_HANDOFF.md) yangilangan. [Rust navbati migratsiyasi](../agent/rust-core/tests/upgrade.rs) alohida. Windows’da haqiqiy demo navbati qayta ochilganda saqlandi. Mavjud agent ZIP test imzosi bilan tekshirilib, alohida joyga yozildi. Nashr imzosi bilan desktop o‘rnatish va yangilash ochiq. |
| 19 | Qurilmani akkauntga ulash | Asos bor | [Qurilma API](../services/core-api/accounts/devices.py) va [sinovlar](../services/core-api/accounts/test_devices.py) ulash va uzishni qamraydi. |
| 20 | Yangi mos matchni aniqlash (8) | Asos bor | [Tarixda](../services/core-api/matches/faceit_history.py) `newest_played` eng so‘nggi matchni tanladi. `_eligible_resource` tarkib, `FINISHED` holati va demo havolasini tekshirdi. Haqiqiy import qayta aniqlanganda ikkinchi nusxa yaratilmagan. |
| 21 | Qo‘llab-quvvatlangan manbadan demo olish (9) | Qisman | [Avtomatik import](../apps/web/lib/faceit-auto.ts) uchun alohida tasdiqlangan token kerak. Sinovda demo Chrome’da FACEIT’ning **Watch Demo** tugmasi orqali olindi. Serverdan avtomatik yuklash hali tasdiqlanmagan. |
| 22 | Avtomatik tahlil | Asos bor | [Navbat](../services/core-api/matches/tasks.py) va [tiklanish testlari](../services/core-api/matches/test_parse_recovery.py) uzilgan va takror yetkazilgan vazifalarni qamraydi. |
| 23 | E’tiborga loyiq lavhalarni topish | Asos bor | [Aniqlash qoidalari](../services/parser-worker/demolens_parser/highlights.py) va [regressiya testlari](../services/parser-worker/tests/test_highlights.py) bor. Mustaqil sifat o‘lchovi 5-bandda. |
| 24 | Foydalanuvchiga xabar berish | Asos bor | [Bildirishnomalar](../services/core-api/accounts/notifications.py) va [mobil yetkazish testlari](../services/core-api/accounts/test_mobile_delivery.py) mavjud. Jonli push va email yetkazilishi alohida sinaladi. |
| 25 | Tasdiqlash darajalari va halollik nazorati | Asos bor | [Xavf qoidalari](../services/core-api/matches/integrity.py) va [apellyatsiya testlari](../services/core-api/matches/test_review.py) mavjud. Fayl xeshi manbaning haqiqiyligini o‘zi isbotlamaydi. |

## 3 · Web va jamoalar

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 26 | Bosh panel | Asos bor | [Panel](../apps/web/lib/dashboard.ts) statistika va so‘nggi matchni yuklaydi. [Boshlang‘ich holat testi](../apps/web/scripts/dashboard-start.test.cjs) bor. |
| 27 | O‘yinchi profili | Asos bor | [Akkaunt ma’lumotlari](../services/core-api/accounts/serializers.py) va [hudud sozlamalari](../apps/web/components/RegionalSettings.tsx) mavjud. |
| 28 | Matchlar tarixi | Asos bor | [Matchlar sahifasi](../apps/web/components/MatchesClient.tsx) va [ro‘yxat testlari](../services/core-api/matches/test_match_list_performance.py) mavjud. |
| 29 | Tahlil | Asos bor | [Shaxsiy tahlil](../services/core-api/matches/analytics.py), [taqqoslash](../services/core-api/accounts/comparisons.py) va [issiqlik xaritasi](../services/core-api/matches/test_heatmap.py) mavjud. |
| 30 | Lavhalar kutubxonasi | Asos bor | [HighlightLibraryView](../services/core-api/matches/analytics.py) o‘yinchi lavhalari va videolarini chiqaradi. |
| 31 | Jamoa va murabbiy jarayonlari | Asos bor | [Jamoalar](../services/core-api/accounts/teams.py) va [kirish huquqi testlari](../services/core-api/accounts/test_team_access.py) rollar va statistika almashishni qamraydi. |
| 32 | Ochiq profil va maxfiylik | Asos bor | [PublicProfileView](../services/core-api/matches/analytics.py) va [maxfiylik testlari](../services/core-api/accounts/test_privacy.py) bor. |
| 33 | Hamjamiyat asosi | Asos bor | [Do‘stlar faolligi](../services/core-api/accounts/friend_feed.py) va [bloklash testlari](../services/core-api/accounts/test_blocks.py) mavjud. |

## 4 · Replay va video

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 34 | Taktik 2D replay | Asos bor | [2D ko‘rinish](../apps/web/components/Replay2D.tsx) va [vaqt chizig‘i testlari](../apps/web/scripts/replayTimeline.test.cjs) mavjud. Real Mirage pozitsiyalari mahalliy sinovdan o‘tgan. |
| 35 | 3D replay tajribasi va rivojlantirish (12) | Qisman | [3D ko‘rinishda](../apps/web/components/Replay3D.tsx) kuzatuv kamerasi vertikal qarash burchagini silliq uzatadi. Haqiqiy Mirage demo ma’lumoti va 1 215 oraliq nuqta bilan [sinovdan o‘tdi](DELIVERY_UZ.md). Ruxsatli xarita geometriyasi va CS2 POV bilan kadrma-kadr taqqoslash kerak. |
| 36 | Video yaratish ishchilari | Asos bor | [Agent](../services/render-agent/agent.py) vazifani oladi, muddatini uzaytiradi va natijani jo‘natadi. 7-bandda mahalliy yozuv sinaldi. Operator navbatida boshidan oxirigacha sinov kerak. |
| 37 | MP4 eksporti va tomonlar nisbati | Asos bor | [Windows NVENC testi](../services/render-agent/tests/test_windows_nvenc.py) besh formatni sintetik materialda tekshiradi. Bu sinov o‘yin ichidagi ovoz sinxronligini o‘lchamaydi. |
| 38 | Shaxsiy montaj shablonlari | Asos bor | [Saqlanadigan sozlamalar](../apps/web/components/MontagePresets.tsx) va [montaj testlari](../services/render-agent/tests/test_studio.py) mavjud. |
| 39 | GPU navbati va xarajat nazorati | Asos bor | [Navbat](../services/core-api/matches/render_queue.py), [narx hisoblash](../services/core-api/matches/pricing.py) va [qabul testlari](../services/core-api/matches/test_operator_admission.py) bor. Operatorning real tannarxi va quvvati o‘lchanishi kerak. |

## 5 · AI murabbiy

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 40 | AI shlyuzi | Asos bor | [Shlyuz](../services/core-api/aigw/gateway.py) chaqiruvlar, budjet va sarfni boshqaradi. Jonli provayder xarajatlari tasdiqlanmagan. |
| 41 | Dalilga tayangan hisobotlar | Asos bor | [Raund dalillari](../services/core-api/matches/round_coach.py) va [javob tekshiruvi](../services/core-api/aigw/grounding.py) mavjud. |
| 42 | Xulosa sababi va ishonch darajasi | Asos bor | [Murabbiy qoidalari](../services/core-api/matches/coach.py) xulosaga tegishli raundlar, mezonlar va ma’lumot hajmiga qarab ishonch darajasini beradi. Empirik baholash 44-bandga bog‘liq. |
| 43 | Bir nechta AI provayderi | Asos bor | [Sozlamalar](../services/core-api/aigw/README.md) orqali Anthropic yoki [OpenAI bilan mos adapter](../services/core-api/aigw/test_openai_compatible.py) tanlanadi. Tanlov operatorga tegishli. |
| 44 | Sifatni baholash va regressiya testlari (14) | Qisman | [Yashirin baholash](../services/core-api/aigw/README.md#independent-blind-review) sakkiz til va har javob uchun ikki taqrizchilik qamrovini tekshira oladi. Sonli dalillar haqiqiy raund ma’lumoti bilan [oflayn sinaldi](DELIVERY_UZ.md). Jonli model javoblari, mustaqil ekspert baholari va kelishmovchilik hisoboti kerak. |
| 45 | AI chat va mashq rejasi | Asos bor | [Chat](../services/core-api/aigw/test_chat_stream.py) va [murabbiy oynasi](../apps/web/components/CoachPanel.tsx) mavjud. Haqiqiy provayder va proksi bilan uzilishni tekshirish kerak. |

## 6 · Mobil, hamjamiyat va dasturchilar

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 46 | To‘liq iOS va Android ilovalari (13) | Qisman | [Mobil ekranlar](../apps/mobile/src/screens/) va [Expo eksportlari](PRODUCTION_PLAN.md) mavjud. Web bilan tenglik, SecureStore, kirish, push, galereya va do‘kon uchun yig‘ilgan ilovalarni telefonda tekshirish kerak. |
| 47 | Turnirlar va jadval | Asos bor | [Turnir jadvali](../services/core-api/tournaments/bracket.py) va [hisobni tasdiqlash testlari](../services/core-api/tournaments/tests.py) bor. |
| 48 | Reyting | Asos bor | [Reyting](../services/core-api/matches/leaderboard.py) va [saralash testlari](../services/core-api/matches/test_leaderboard.py) bor. |
| 49 | Dasturchilar portali, SDK va webhooklar | Asos bor | [Portal](../apps/web/app/developers/page.tsx), [Python](../packages/sdk-python/README.md), [JavaScript](../packages/sdk-js/README.md) va [webhook testlari](../services/core-api/accounts/test_webhooks.py) bor. Paketlarni tarqatish va tashqi yetkazish alohida. |
| 50 | Boshqa CS2 platformalari uchun adapterlar (10) | Ochiq | [Manbalar ro‘yxatida](PHASE0_REPORT.md) Steam va FACEIT dan tashqari tasdiqlangan CS2 adapteri yo‘q. Yangi manba qoidalari va real javob bilan sinov kerak. |

## 7 · Daromad va kengayish

| № | TZ talabi | Holat | Dalil va qolgan ish |
|---|---|---|---|
| 51 | Reklama (15) | Asos bor | [Free tarifida homiy matni](../services/core-api/billing/sponsor.py) va [ko‘rinish sinovlari](../services/core-api/billing/test_sponsor.py) bor. Sukut bo‘yicha o‘chiq. Jonli kampaniya va bozor tasdig‘i ochiq. |
| 52 | Obuna va to‘lov integratsiyasi (16) | Qisman | [To‘lov hisobi](../services/core-api/billing/service.py) va [qaytarim testlari](../services/core-api/billing/test_refunds.py) bor. Jonli to‘lov operatori, qaytarimning obunaga ta’siri va ma’lumotni saqlash siyosati tasdiqlanishi kerak. |
| 53 | Pro va Team huquqlari (17) | Qisman | [Tarif huquqlari](../services/core-api/accounts/entitlements.py) va [parallel limit sinovlari](../services/core-api/accounts/test_developer_quota_concurrency.py) bor. Parser va AI navbatlaridagi ustuvorlik alohida tasdiqlanishi kerak. |
| 54 | Saqlash va foydalanish limitlari | Asos bor | [Yuklama hajmi](../services/core-api/matches/storage.py), [MP4 kvotasi](../services/core-api/matches/test_mp4_quota.py) va [saqlash muddati](../services/core-api/matches/test_retention.py) qamrab olingan. |
| 55 | Yangi bozorlarga chiqish (18) | Ochiq | [Til va vaqt mintaqasi](../services/core-api/accounts/test_locale.py) qo‘llanadi. Yangi bozorda xizmat ochilgani, kechikish o‘lchovi va mahalliy talablar tasdig‘i yo‘q. |
| 56 | Masshtablash va zaruratga qarab qo‘shimcha bazalar (19) | Qisman | [Aralash HTTP yuklamasi](../services/core-api/matches/test_mixed_http.py) va [cheklangan Linux sinovi](../scripts/limited_http.py) mavjud. Kichik serverda tarmoq, CPU, xotira, p95, tezlik va tiklanish o‘lchanishi kerak. Yangi baza faqat o‘lchov asosida tanlanadi. |

## Qabul uchun qolgan dalillar

- **Haqiqiy FACEIT demosi.** [Windows jurnalidagi](WINDOWS_HANDOFF.md) de_dust2 matchida 22 raund bor. Bog‘langan o‘yinchining 10/19/7 K/D/A natijasi manba bilan to‘liq mos keldi. 12-raunddagi ikki frag 1080p60 formatida yozildi. Bitta match asosida umumiy parser aniqligi hisoblanmadi.
- **Lokal video.** CS2 1.41.3.5 va HLAE 2.193.2 bilan dastlabki yozuvda xato kuzatildi. HLAE 2.189.4 bilan alohida oflayn Mirage demosidan NVENC orqali 1280×720 o‘lchamda, 60 kadr/s tezlikda 358 kadr olindi. Video 5,967 soniya, AAC ovoz yo‘li 5,956 soniya davom etdi. O‘q ovozi tekshirildi. Uzun yozuvda ovoz va tasvir mosligini alohida tekshirish kerak.
- **Lokal parser.** [Boshqa Mirage demosi bilan sinov](../services/core-api/matches/test_real_demo.py) SQLite va PostgreSQL da takrorlangan. 9 raund, 10 o‘yinchi, 64 ta kill va 28 ta lavha shu sinov demosiga tegishli. Bu qiymatlar boshqa matchlar uchun aniqlik mezoni bo‘la olmaydi.
- **CI.** [Workflow](../.github/workflows/ci.yml) tekshiruvlar tarkibini belgilaydi. Mahalliy o‘zgarishlar uchun yangi CI natijasi [rejada](PRODUCTION_PLAN.md) qayd etilmagan. Oldingi PR natijalari alohida saqlanadi.
- **Staging va jonli xizmatlar.** Real qurilma, ruxsatli provayder, GPU, xizmat uzilishi va zaxiradan tiklash dalillari tegishli bandlarga qo‘shilishi kerak. [§13.1](PROJECT_REQUIREMENTS.md#131-strict-definition-of-done) bo‘yicha yakuniy qabul va [§13.2](PROJECT_REQUIREMENTS.md#132-production-launch-gate) bo‘yicha reliz uchun xavfsizlik auditi, yuklama, ogohlantirish, hodisaga javob, ortga qaytish sinovi hamda o‘lchangan KPI chegaralari alohida tekshiriladi.

## CSdemo bilan 14 bo‘lim bo‘yicha solishtirish

[CSdemo](https://csdemo.uz/) sahifalari Chrome’da tizimga kirilgan holda ko‘rib chiqildi. Hech narsa sotib olinmadi va ma’lumot o‘zgartirilmadi. Sonlar faqat ko‘rilgan profilga tegishli. Bu jadval §14 hisobiga qo‘shilmaydi.

| Bo‘lim | CSdemo’da ko‘rilgan imkoniyat | DemoLens’da nima bor va nimalar yetishmaydi |
|---|---|---|
| Statistika | Manba tanlash va 8 bo‘limga tez o‘tish | [Shaxsiy tahlil](../services/core-api/matches/analytics.py), taqqoslash va issiqlik xaritasi bor. Har bir manbadagi bo‘limlar qamrovini solishtirish kerak. |
| Matchlar | 70 ta o‘yin, 18 tasi tayyor, 52 tasi tayyorlanmagan. Import narxi 2 tanga. Fayl yuborish va sinxronlash bor. | [Matchlar tarixi](../apps/web/components/MatchesClient.tsx), fayl yuborish va FACEIT holati bor. Avtomatik yuklash uchun Downloads ruxsati kerak. |
| 3D replay | 3D ko‘rish bo‘limi | [3D replay](../apps/web/components/Replay3D.tsx) balandlikni ko‘rsatadi. Xarita geometriyasi va vertikal qarash burchagini tekshirish kerak. |
| Lavhalar | Videolar bo‘limi | Lavhalar kutubxonasi va shaxsiy MP4 bor. Operator navbatini real demoda sinash kerak. |
| Shablonlar | Kerakli fraglar soni va narx | [Montaj sozlamalarini](../apps/web/components/MontagePresets.tsx) saqlash mumkin. Frag talabi va narxi ko‘rsatilgan katalog topilmadi. |
| Jihozlar | CT va T tomonlari uchun qurol bezaklari | Qurol statistikasi bor. Tomonlar bo‘yicha bezak tanlash sahifasi topilmadi. |
| Rekordlar | Rekordlar bo‘limi | [Reyting](../services/core-api/matches/leaderboard.py) bor. Alohida shaxsiy rekordlar sahifasi topilmadi. |
| Lenta | Reels’da obunalar, tavsiyalar va haftalik tanlov | [Do‘stlar faolligi](../services/core-api/accounts/friend_feed.py) bor. Tavsiyali video lenta va haftalik tanlov topilmadi. |
| Profil | Shaxsiy va Reels varaqlari | [Profil maxfiyligi](../services/core-api/accounts/test_privacy.py) boshqariladi. Alohida Reels varag‘i topilmadi. |
| Nishon | Kod muharriri va tayyor variantlar | Nishon kodini tahrirlash va namuna tanlash vositasi topilmadi. |
| Turnirlar | Turnirlar bo‘limi | [Turnir jadvali](../services/core-api/tournaments/bracket.py) va hisobni tasdiqlash bor. Jonli musobaqada sinov kerak. |
| Do‘stlar | Do‘stlar bo‘limi | Faollik lentasi va [bloklash](../services/core-api/accounts/test_blocks.py) bor. Ikki real akkaunt bilan tekshirish kerak. |
| Qo‘llanmalar | Qo‘llanmalar bo‘limi | Loyiha hujjatlari va AI murabbiy bor. Ilova ichidagi qo‘llanmalar katalogi topilmadi. |
| Ko‘p beriladigan savollar | FAQ bo‘limi | Yordam so‘rovlari bor. Alohida savol-javob sahifasi topilmadi. |
