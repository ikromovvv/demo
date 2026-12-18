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
| U11 | OPEN | Qurol katalogi va real render |
| U12 | OPEN | Reels va shaxsiy klipdan ruxsatli nashr |
| U13 | OPEN | Pro live, kelgusi o‘yinlar, barcha bosqichlar |
| U14 | OPEN | 3D geometriya, POV, HUD, FPS o‘lchovi |
| U15 | OPEN | 2D qurol, utility, pul va kalibrlash |
| U16 | OPEN | Klatch, opening, aniqlik, to‘liq statistik kesimlar |
| U17 | OPEN | Avtomatik importdan tayyor videoga qadar foydalanuvchi sinovi |
| U18 | OPEN | 1440p120 vertikal buyurtma, audio va yuklash |
| U19 | OPEN | Barcha til, mavzu, klaviatura va real telefon |
| U20 | OPEN | Email, Telegram, Steam bilan to‘liq integratsiya sinovi |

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
