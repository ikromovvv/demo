# DemoLens · qarorlar va tekshiruvlar

2026-12-18 · codex/windows-acceptance. [35 band](PRODUCT_ACCEPTANCE_UZ.md), [10 sozlama](SETTINGS_AUDIT_UZ.md), [sahifalar](UI_AUDIT_UZ.md), [reliz](PROJECT_REQUIREMENTS.md#132-production-launch-gate). Har o‘zgarish shu jurnalda dalili bilan Gitga kiradi. Hisob uchun python scripts/delivery_progress.py buyrug‘i ishlatiladi. UI ssenariysi bir marta mahalliy tasdiqlanishi butun funksiyani yopmaydi. Mahsulot va reliz uchun to‘liq dalil talab qilinadi.

## Qarorlar · 2026-12-18

- D01 · Foydalanuvchi UI’ni birinchi o‘ringa qo‘ydi. Oldingi 41/56 faqat 1.0 bazasi. Qabulga yetmagan ish davom etadi. Tasdiqlangan navbat bo‘yicha avtomatik import keyin.
- D02 · S01–10. Kirish paytida ma’lumot aralashmasligi uchun sessiya almashganda sahifa qayta ochiladi. Email, seanslar, provayder holati va Steam tarix kodlari ajratildi. Brauzerda ko‘rilgan hisob uchun maxfiy kalitlar jurnalga yozilmaydi.
- D03 · A08. Chapda o‘z hisobingiz, o‘ngda qidiruv va do‘st oynasi. FACEIT oxirgi 100 tagacha o‘yin va DemoLens karyerasi alohida. Reyting formulalari mos kelmasa chiziqlar solishtirilmaydi. Qidiruv chegarasi umumiy so‘rov limitidan ajratildi.
- D04 · M03, R01–06. Frag/o‘lim va harakat zichligi alohida. Yaqin tirik namuna, yagona vaqt va sxema. 3D devorlar tasdiqlanmagan. Xaritaga bosish to‘g‘ridan-to‘g‘ri hodisaga, montaj preview esa 3 soniya oldinga olib boradi.
- D05 · V01–04. Takroriy so‘rovlardan 429 xatosi kuzatildi. Alohida limitlar, Retry-After, havolani qayta olish va vaqtni saqlash qo‘shildi. Renderda qisqa kadr yozuvi tekshiriladi. 1080p60 sinovi qolgan buyurtmalarni yopmaydi.
- D06 · C03–04. Foydalanuvchi yaratish o‘rniga pro API talab qildi. /tournaments sahifasida yaratish yo‘q. Eski mahalliy ma’lumotlar saqlangan. [Cito API](https://citoapi.com/cs2-dataset/) va [arxiv](https://github.com/Cito-GG/cs2-dataset), CC BY 4.0, faqat natijalar tanlanib guruhlandi. 100 va 820 satrli alohida davrlar, orada bo‘shliq bor. Manbada jadval kelmaguncha live va upcoming o‘chiq. Bosqichlar faqat kuzatilgan natijalardan. Harfli belgilar rasmiy logolar o‘rnida.
- D07 · V07, C08, C10. Grafit va iliq aksent tanlandi. Qidiruv, select, xato, fokus, mobil holat, harakatni kamaytirish va 6 original tasvir. Bu tasvirlar xarita mavzusidagi mustaqil fonlar. Ular koordinata manbasi emas.
- D08 · A05–07. Statistikada demo va FACEIT ajratildi. Noma’lum aniqlik, ELO chegarasi va baholar to‘qilmaydi. Yangi UI kartalari, navigatsiya, rekordlar va qo‘llanmalar qo‘shildi.
- D09 · Barcha ishlar. AGENTS.md qaror, dalil, keyingi qadam va Git tarixini majburiy qiladi. Qabul uchun alohida ko‘rsatkichlar quyida.

- D10 · M03. Raunddagi oxirgi tirik o‘yinchini parser bilan bir xil tartibda hisoblash qo‘shildi. Dust2 da 32 klatch, 10 g‘alaba, 22 mag‘lubiyat, 22 ta 1v2+ va 11 ta 1v3+. Birinchi fraglar 8/22 va 14/22. Referensdagi 36% va 64% mos. Aniqlik kartalari ochiq.
- D11 · C03. API qaytargan sanada vaqt zonasi bo‘lishi shart. Xatoda oldingi javob va yuklangan vaqt, bo‘sh javobda 503. Jamoalar nomi va hisoblar manbadan keladi. Dastlabki symlink ogohlantirishi mustaqil papkada to‘liq bog‘liqliklar bilan qayta yig‘ilganda bartaraf etildi.

- D12 · U14–U15. Pozitsiya yozuviga mavjud koordinatalarni saqlab pitch qo‘shildi. Har pozitsiyada inventarni takrorlamaslik uchun jihoz o‘zgarishlari sample indeksi bilan saqlanadi. Dust2 R8 hajmi 62 079 baytdan 75 954 baytga chiqdi. 3D’da tizim fullscreen rad etilsa sahifa ichida kengaytiriladi.
- D13 · U12. Reels yangi videoni shaxsiy holda ko‘rsatadi. Nashrda egasi, auditoriya va klip versiyasi tekshiriladi. Har video so‘rovida maxfiylik va blok qoidalari qayta tekshiriladi. Ommaviy nashr uchun izolyatsiyalangan fixture ishlatildi. 80 MiB gacha video va bitta matchdan nashr. Izohlar, ijodkor obunasi, mukofot va moderatsiya navbati ochiq.
- D14 · U11. [CSGO API](https://github.com/ByMykel/CSGO-API) nom va rarity manbasi. Bir qurolga bitta skin va akkaunt bo‘yicha brauzerda saqlash. O‘yin inventari, skin grafikalari va render o‘zgarishi kiritilmagan.
- D15 · U13. [Cito API](https://docs.citoapi.com/cs2-api/) jonli va kelgusi match identifikatorlari natijalar bilan birlashtirildi. Manba xato qilsa eski jonli holat yashiriladi. Lokal profil rasmiy public demo kalitidan foydalanadi. Production uchun serverda CITO_API_KEY sozlanadi.
- D16 · V02–04. Super montaj katalogida format va kredit taxmini, mavjud fraglar va oldingi videoning belgisi ko‘rinadi. Dust2 Hype 9:16 tahrir oynasiga to‘g‘ri parametrda o‘tdi. Render buyurtmasi berilmadi.
- D17 · Git. Main’ga fast-forward so‘raldi. Pushdan oldin Git origin/main va joriy branch qarindoshligi, test va demo dalillari tekshirildi. Reliz darvozasi shu commit uchun ochiq qoladi.

- D18 · U14–U15. 2D va 3D bitta radar yuklagichidan foydalanadi. Operator ruxsatli kvadrat tasvir va uchta mustaqil world↔pixel nuqta beradi. 1024 px ga nisbatan xato 5 px dan oshsa kuzatilgan sxema ishlaydi. Format apps/web/public/radars/manifest.json va radarCalibration.ts da.
- D19 · U14. Operator ruxsatli GLB ni apps/web/public/replay-geometry ichiga alohida joylaydi. manifest.json map ID bo‘yicha `file`, `origin: [x, y, z]` va `unitsPerMeter` oladi. O‘qlar X sharq, Y balandlik, −Z shimol. Fayl ≤12 MiB, ichki buferli, tashqi tasvir va dekoderlarsiz. Ruxsat va real xaritaga moslik alohida tekshiriladi. Ombordagi manifest bo‘sh.
- D20 · U04, R05–06. Chrome’da haqiqiy Dust2 R8 da 2D canvas 1280×1280. Fragdan 3D ga o‘tganda 3893 nisbiy tick saqlandi. Bitta render sikli qo‘llangach 120 kadr namunasida 33 FPS / p95 46,7 ms dan 82 FPS / p95 26,7 ms ga o‘lchandi. 60 soniyali qabul, telefon va ruxsatli xarita kalibrlashi ochiq.
- D22 · Main CI 50346770266. 11 ishdan 10 tasi o‘tdi. PostgreSQL oqimli test javobi ikki marta yopilishi va takroriy bo‘sh email fixturelari tuzatildi. Ayni branch CI natijasi alohida tekshiriladi.
- D21 · Ish yo‘nalishi. Hozirgi uslubdagi interfeyslar APIlarga ulanadi. Yakuniy vizual dizayn front-end hamkorida. Qolgan bandlar foydalanuvchi tanlagan tartibda alohida test qilinadi.

- D23 · U17/U20. Steam o‘yin tarixi cursorini davom ettirish, dublikatni to‘xtatish va limitga amal qilish qo‘shildi. Match topilishi demo fayli yuklandi deb hisoblanmaydi. FACEIT fon importi akaunt bo‘yicha opt-in va Downloads scope bilan mavjud import guardlarini qayta ishlatadi. Mahalliy real sinovda bog‘langan hisobdan 71 ta FACEIT match, eng yangisi Dust2 qaytdi. Steam kaliti va FACEIT Downloads vakolati mavjud bo‘lmagan. Tafsilotlar [integratsiya qabulida](PROVIDER_ACCEPTANCE_UZ.md).
- D24 · U20. Mahalliy SMTP, Telegram va Steam credentiallari faqat aniq opt-in bo‘lganda API jarayoniga beriladi. OTP va reset kodi console backendda yetkazilgan deb qabul qilinmaydi. Jonli xat va Telegram xabari server sozlamasisiz tasdiqlanmadi.
- D25 · A08. Taqqoslashning FACEIT va karyera varaqlarida tasdiqlangan do‘stlar ko‘rinadi. Qidirish, bo‘sh holat, maxfiy profil va eskirgan so‘rovlar fixture bilan tekshirildi. Mahalliy hisobda tasdiqlangan do‘stlar soni 0.

- D26 · U20. Telegram Bot API getMe orqali bot tasdiqlandi, mahalliy DPAPI credential saqlandi. Webhook mavjud emasligi tekshirildi va polling ishga tushdi. Egasi Start bosdi va bot ulanishni tasdiqladi. Test endpointi faqat tasdiqlangan chatni manzil qiladi. Real Telegram API sinov xabarini qabul qildi va endpoint HTTP 200 qaytardi. Native SMTP va Steam credentiallari ham xavfsiz terminal promptiga ega.
- D27 · U17. FACEIT worker terminal yoki vaqtinchalik xatoda ayni matchni nazoratli tartibda to‘xtatadi yoki kechiktiradi. Compose backend rollari ixtiyoriy server credentiallarini qabul qiladi. Jonli Downloads tokeni yo‘qligi tasdiqlandi. Steam demo resolveri ochiq.
- D28 · A08. Tasdiqlangan DemoLens do‘stlari, Steam va FACEIT provayder ro‘yxatlari alohida. Ochiq API va akkaunt ruxsatlari amal qiladi. Kalitlar mijozga uzatilmaydi. Jonli FACEIT so‘rovida birinchi sahifadan 8 ta do‘st qaytdi. Chrome’da do‘st tanlangach haqiqiy taqqoslash 71 va 99 matchni ko‘rsatdi. Steam kaliti DPAPI orqali saqlandi. Lokal server qayta ishga tushgach Valve 29 ta do‘stni qaytardi va 29 ta karta Chrome’da ko‘rindi. Bu sinovda Steam match tarixi uchun foydalanuvchi ruxsati hali ulanmagan edi.
- D29 · A08/U17/U20. 2026-12-18. Taqqoslashda Steam do‘sti FACEIT CS2 profiliga aniq SteamID orqali bog‘lanadi. Server a’zolik, bog‘langan hisoblar va bloklangan akkauntlarni tekshiradi. Mahalliy Steam tarixining fon sikli mavjud qidiruvni ishga tushiradi. Jonli Valve so‘rovida foydalanuvchi ruxsati tasdiqlandi va yangi match topilmadi. Chrome’da Steam do‘sti tanlanganda 71 va 51 ta haqiqiy FACEIT matchi taqqoslandi. FACEIT profili topilmaganida tegishli xabar ko‘rindi. So‘rov manziliga SteamID kiritilmaydi. Steam demo resolveri, FACEIT Downloads va SMTP qabuli ochiq.
- D30 · A08. 2026-12-18. FACEIT va Karyera taqqoslashida ustun o‘yinchi va ustun ko‘rsatkichlar soni chiqadi. Mavjud va bir xil hisoblangan ko‘rsatkichlar teng vaznda. Match soni namuna, FACEIT darajasi ELO bilan bog‘liq. Kamroq o‘lim ustun hisoblanadi. Chrome’da haqiqiy juftlik 71 va 51 match asosida 1/7 va 6/7 natijani ko‘rsatdi. Steam fon tekshiruvi 23:01 da yangi match topmadi. Karyera bo‘yicha jonli juftlik tekshirilmagan.
- D31 · U17. 2026-12-18. Ruxsatli FACEIT tokeni va rozilik ro‘yxati bilan Windows fon importi brauzersiz ishlaydi. FACEIT gzip/zstd arxivlari hajm, imzo va SHA-256 bo‘yicha tekshiriladi. Rasmiy Mirage demo tahlilida 23 raund va 23/14/2 tasdiqlandi. Ikkinchi import dublikat yaratmadi. Oflayn 1080p60 POV va stereo audio FFmpeg bilan tekshirildi. 61 ta API va 22 ta native test o‘tdi. FACEIT Downloads vakolati va Steam demo resolveri bo‘yicha jonli avtomatik yuklash ochiq. Tafsilotlar [integratsiya qabulida](PROVIDER_ACCEPTANCE_UZ.md).
- D32 · U18. 2026-12-18. Shu Mirage POV’dan HLAE orqali vertikal 1440×2560, 120 FPS va stereo AAC yozildi. FFprobe 601 kadr va 5,01 soniyani tasdiqladi. To‘liq FFmpeg dekodlash, ovoz darajasi va POV kadri tekshirildi. Web buyurtmasidan worker orqali yopiq yuklab olishgacha jonli qabul ochiq.
- D33 · U18, V03/V04. 2026-12-18. Real FACEIT Mirage 17-raundidagi POV Chrome’da 9 mahalliy kreditga buyurtma qilindi, API 201 qaytardi. Faqat tanlangan klip bog‘langan shaxsiy Windows agentida olindi. Oldingi navbatdagi ishlar yakunlanmagan holda saqlandi. Windows jarayon tekshiruvi Toolhelp snapshot’iga o‘tkazildi, chunki testda tasklist 5 soniyalik limitdan oshdi. Agent 200 bilan yukladi. Brauzer pleyeri va yuklash tugmasi ishladi, yuklangan 44 119 861 baytlik MP4 server nusxasiga SHA-256 bo‘yicha teng. FFprobe 1440×2560, 120 FPS, 2 127 kadr, 17,725 s va stereo AAC ko‘rsatdi. To‘liq dekod, haqiqiy POV kadri va audio tekshirildi. Imzosiz hamda o‘zgartirilgan havola 404, imzolangan Range 206. Sinov qurilmasi uzildi. Operator, staging, tiklanish va to‘liq montaj qabuli alohida ochiq.

- D34 · TZ §14 #1/#2/#4/#5. 2026-12-19. Steam’da yangi matchni kutish keyinga qoldirildi, ruxsatli demo resolveri ochiq. Oldin rasmiy sahifadan olingan ikki FACEIT replay uchun matchdan muvaffaqiyatli yuklashgacha 21 soat 39 daqiqa 59 soniya va 50 soat 14 daqiqa 36 soniya qayd qilindi. Keyingi aniq rad javobi kuzatilmagan. Parser etalon tayyorlovchisi hashga bog‘langan, to‘liq Zstd arxividan yagona korpus chiqaradi. Ikki real demoda 6/6 K/D/A qiymati rasmiy hisobga mos. Mirage R17 POV da ko‘rilgan bir o‘yinchi va bir raund uchun clutch 1 TP, 0 FP, 0 FN. Qolgan raundlar va boshqa manbalar ochiq.
- D35 · TZ §14 #6/#18. 2026-12-19. Windows Rust CLI bo‘sh lokal navbatda real Mirage demosining ikki nusxasini bitta ishga tushirdi. Alohida ishga tushirishlar orasida pauza va navbat saqlandi. Tahlil 23 raund va 80 lahza yozdi. Sinov papkasi ruxsati bekor qilinganda navbat va xulosa tozalandi, ikki nusxa SHA-256 bo‘yicha o‘zgarmadi. Mavjud Windows 0.8.12 agent ZIP’ini vaqtinchalik test imzosi bilan ajratilgan papkaga tekshirib yozish o‘tdi. Imzo o‘zgarsa, versiya teng bo‘lsa yoki joy band bo‘lsa rad etildi. Nashr imzosi bilan real yangilash, macOS va Linux qurilma sinovlari ochiq.

- D36 · TZ §14 #6/#21/#35. 2026-12-19. Native Windows, Linux va macOS CI matrisi SHA-256 bilan bog‘langan ochiq haqiqiy CS2 demosini ishlatadi. Izolyatsiyalangan navbatda ruxsat, SHA-256 dublikat, qayta ochish, pauza, Python tahlili va bekor qilish tekshiriladi. Windows Python parserga protsessor arxitekturasi o‘zgaruvchilari tor ro‘yxat bilan beriladi. Mahalliy Windows testi 9 raund va 28 lahzani tasdiqladi. Ushbu qabul №6 oflayn agent asosini yopadi. Grafik ilova, Steam qurilma integratsiyasi va nashr paketi alohida. FACEIT Downloads vakolati hali mavjud emas. Haqiqiy Mirage 17-raundi taktik 3D’da ijro bo‘ldi va kuzatuv kamerasi o‘yinchiga o‘tdi. Kalibrlangan devor geometriyasi yo‘qligi sababli №35 ochiq.
- D37 · TZ §14 #35/#44. 2026-12-19. 3D kuzatuv kamerasi namuna oralig‘ida vertikal burchakni saqlashi uchun `replayTimeline` ikkala tutash nuqtada mavjud pitch qiymatini interpolatsiya qiladi. Haqiqiy Mirage R17 da demo ma’lumoti bilan 1 225 tirik namuna mos keldi. Jarayon 1 215 oraliq nuqtada tekshirildi, 720 intervalda burchak o‘zgargan. Web typecheck va 252 test o‘tdi. Kalibrlangan devorlar va CS2 POV bilan kadrma-kadr taqqoslash ochiq. Murabbiy bahosida `--require-comparable-reviews` har bir model uchun sakkiz til va har bir javob uchun ikki taqrizchini talab qiladi. Haqiqiy raund dalili asosida sakkizta asosli va sakkizta ataylab asossiz sonli jumla tekshirildi. CLI 31 ta sinov hukmini rad etdi, barcha 32 ta sinov hukmi berilganda hisobotni chiqardi. 11 AI baholash testi o‘tdi. Mustaqil ekspert baholari va jonli model sinovi ochiq.

## UI sinovi · 2026-12-18

| ID | Holat | Dalil yoki keyingi ish |
|---|---|---|
| U01 | PASS | /analytics mobil. 71 match, 115 ELO, 18 g‘alaba, manba almashdi |
| U02 | PASS | /matches da 71 ta tarix va Dust2 tafsiloti |
| U03 | PASS | #heatmap da 29 nuqta, faqat 10 frag, 390 px |
| U04 | PASS | R8, 2D → 3D → 2D, 3893 tick |
| U05 | PASS | /compare da haqiqiy FACEIT hisoblari va tanlov |
| U06 | PASS | /crosshair da Mirage, 4×, fullscreen, Escape, 390 px |
| U07 | PASS | /tournaments da 66 yozuv. IEM Beijing qidiruvi, 16 jamoa, 30 match |
| U08 | PASS | Tayyor 27,67 s montajni havola yangilangach davom ettirish |
| U09 | PASS | /settings da foydalanuvchi, provayderlar, seanslar va mobil menyu |
| U10 | PASS | Mobil /records, /guides, /replays da gorizontal chiqish yo‘q |
| U11 | OPEN | 2246 skin metama’lumoti. AWP Asiimov real katalogdan tanlandi, vaqtinchalik to‘plam saqlandi, yangilashdan keyin ochildi va o‘chirildi. Renderga qo‘llash hamda ruxsatli aktivlar ochiq |
| U12 | PASS | Shaxsiy Dust2 montaji 27,67 s, 1920 px Chrome’da ochildi. Nashr, ikki hisob ruxsati va eski URL bekor bo‘lishi izolyatsiyalangan testlarda o‘tdi |
| U13 | OPEN | Jonli va kelgusi ro‘yxatlar real Cito API orqali ochildi. Production kaliti, to‘liq bosqichlar va turnir jadvali qamrovi ochiq |
| U14 | OPEN | Dust2 3D sahnasi, kuzatuv va brauzer fullscreen’ni rad qilgandagi kengaytirish ishladi. Kamera pitch, ism, 0,25× va fullscreen boshqaruvlari qo‘shildi. Geometriya, audio va FPS qabul o‘lchovi ochiq |
| U15 | OPEN | Dust2 R8 va R12 da 10 o‘yinchi uchun qurol, magazin, utility soni, pul va zirh yozuvlari olindi. Kalibrlangan radar tasviri va granata uchishi ochiq |
| U16 | OPEN | Klatch, opening, aniqlik, to‘liq statistik kesimlar |
| U17 | OPEN | FACEIT worker+Beat, Windows fon sikli, gzip/zstd oqimi va Steam tarix cursor sinovlari bor. Jonli FACEIT Downloads vakolati, Steam demo resolveri va to‘liq foydalanuvchi sinovi ochiq |
| U18 | PASS | Haqiqiy FACEIT Mirage 17-raund · web 201 → shaxsiy Windows agenti → tayyor pleyer va MP4 yuklash · 1440×2560, 120 FPS, stereo AAC · nusxalar SHA-256 bo‘yicha teng |
| U19 | OPEN | Barcha til, mavzu, klaviatura va real telefon |
| U20 | OPEN | Mahalliy email/Telegram/Steam sozlamasi opt-in, yuborish holati va API testlari bor. Telegram jo‘natilishi va Steam tarixi ruxsati jonli tasdiqlandi. SMTP va yangi Valve matchining topilishi ochiq |

## Production · §13.2

| ID | Holat | Tekshiruv |
|---|---|---|
| G01 | OPEN | Barcha kritik testlar va ayni commit CI |
| G02 | OPEN | Reliz doirasi xavfsizlik auditi |
| G03 | OPEN | Yuklama va unumdorlik hisoboti |
| G04 | OPEN | Ayni reliz zaxirasidan staging tiklash |
| G05 | OPEN | Kuzatuv va ogohlantirish ishga tushishi |
| G06 | OPEN | Incident rejasi reliz uchun tekshirilishi |
| G07 | OPEN | Rollback amalda qayta tekshirilishi |
| G08 | OPEN | Kritik va bloklovchi nuqsonlar qolmaganini tasdiqlash |
| G09 | OPEN | O‘lchovdan keyingi KPI chegaralari |

## 14 kunlik maqsad

1–3-kun UI va U11–16, statistik ma’lumotlar hamda pro taqvim manbasini tekshirish. 4–6-kun provayder vakolati berilganida U17, Steam va Telegram. 7–9-kun U18, GPU navbati, real qurilma va U19–20. 10–12-kun staging, xavfsizlik, yuklama, zaxira va monitoring. 13–14-kun regressiya va reliz qarori. Muddat kafolatlanmagan. Vakolat, ruxsatli aktivlar, staging yoki sinovlar yetishmasa ommaviy reliz ochilmaydi.

## Sinovlar

2026-12-18. Mahalliy TypeScript, 236 web testi, alohida production build muvaffaqiyatli. 32 turnir va provayder testi o‘tdi. Avvalgi to‘plamlar bilan takrorlangan testlar qo‘shib hisoblanmaydi. [Qo‘shimcha dalillar](UI_AUDIT_UZ.md). Tashqi kalitlar, demo va xususiy media Gitga kiritilmaydi.


Ikkinchi UI qabulida TypeScript va 240 web testi, alohida 78 parser testi (2 skip) va 13 API testi o‘tdi. API sinovida real Mirage demosi izolyatsiyalangan bazada yuklandi, parse qilindi va egasiga replay qaytdi. Dust2 jihoz va pitch probe alohida o‘qildi. Hisob 11/20 UI ssenariysi (55%). Production dalili 0/9.

## 2026-12-19 · D38 · Mobil, mintaqa va yuklama qabuli

TZ §14 #46, #50, #52, #53, #55 va #56 ketma-ket ko‘rib chiqildi. Yangi Steam matchi kutilmadi. Uch platformada Expo eksporti o‘tdi. Haqiqiy MP4’da 4 ta to‘g‘ri range va 1 ta chegaradan tashqari so‘rov tekshirildi. UZ, KZ va KG vaqt ko‘rinishlari real klip vaqtida tasdiqlandi. Ochiq Mirage demosidan tahlil qilingan replay bilan izolyatsiyalangan Windows API jarayoniga 768 ta lokal TCP so‘rovi yuborildi. Transport xatosi, kutilmagan status yoki xesh tafovuti kuzatilmadi. Alohida API jarayonining CPU va xotirasi o‘lchandi. [Ish rejasida](PRODUCTION_PLAN.md#2026-12-19--tz-14-qolgan-qabul-ishlari) tekshiruvlar, Linux CI yuklama natijasi va qolgan shartlar qayd etildi. §14 42/56, UI 12/20, reliz dalili 0/9.
