# DemoLens · Windows agenti uchun ish jurnali

## 2026-12-18 · [TZ 1.1 va 35 ta qabul mezoni](PRODUCT_ACCEPTANCE_UZ.md)

Dastlabki 25 soniyali yozuvda bitta frag yetishmadi. Ikkinchi HLAE yozuvida 10/10 frag, 1660 kadr, 1080p60 va stereo AAC tasdiqlandi. out/dust/Dust2-10K.mp4 Chrome’da 27,67 soniya va readyState 4 bilan ijro etildi. Alohida render operator navbati sinovini almashtirmaydi.

## 2026-12-18 · FACEIT tarixidan Dust2 lavhasigacha

[§14 hisobida](TZ_AUDIT.md) 41/56 bandda asosiy yechim bor (73,2%). Quyidagi sinov avvalgi Mirage yozuvidan keyin o‘tkazildi. HLAE mosligini CS2 versiyasi bilan birga tekshiring.

1. **Jonli FACEIT.** Data API 71 ta match qaytardi. Eng so‘nggi match tarkibida bog‘langan o‘yinchi borligi, `FINISHED` holati va demo havolasi tasdiqlandi. Avval import qilingan match qayta tanlanganda ikkinchi nusxa yaratilmagan. Data API kaliti bilan demo uchun imzolangan havola so‘ralganda HTTP 403 qaytdi.
2. **Brauzer orqali olish.** Chrome’da FACEIT’ning **Watch Demo** tugmasi ishlatildi. Siqilgan fayl 195 615 210 bayt, ochilgan `.dem` 270 120 276 bayt. Server orqali avtomatik yuklash sinalmadi.
3. **Mahalliy tahlil.** Shu sinovda `_ingest` faqat bog‘langan akkaunt egasi uchun chaqirildi. de_dust2 xaritasida 22 raund. O‘yinchining 10 ta frag, 19 ta o‘lim va 7 ta yordam natijasi FACEIT bilan to‘liq mos keldi.
4. **Mahalliy video.** CS2 1.42.0.2 (ClientVersion 2000955), HLAE 2.193.2 va AfxHookSource2 0.42.2 bilan 12-raunddagi ikki frag yozildi. NVENC 1920×1080, 60 kadr/s, 682 kadr. Video 11,366667 soniya, stereo AAC 11,366168 soniya. Lavha ko‘rib tekshirildi va operator navbatidan tashqarida mahalliy Django’da yopiq saqlandi.
5. **Mahalliy testlar.** Web uchun 192 ta, PostgreSQL bilan 47 ta va Windows profilida 14 ta test o‘tdi. CI va staging uchun alohida tasdiq kerak.

Windows’da tarixni ochish uchun sozlangan profilda `py -3.12 scripts/native.py up-faceit` buyrug‘ini ishlating. Faqat tasdiqlangan Downloads tokeni bo‘lsa, `.\scripts\configure-faceit.ps1 -EnableAutomaticDownloads` ni ishga tushiring va profilni qayta boshlang. [Ruxsat, tekshirish va o‘chirish tartibi](FACEIT_DOWNLOADS_REQUEST.md).

## 2026-12-18 · 0.8.13 va ikkita CS2 POV yozuvi

CS2 1.41.3.5 (ClientVersion 2000728) bilan HLAE 2.189.4 va AfxHookSource2 0.38.4 ishladi. 2.193.2 va 2.189.5 shu kompyuterda ishga tushishda xato ko‘rsatdi. 0.8.13 ZIP SHA-256 tekshirildi, alohida o‘rnatilgan agentda barcha 12 tekshiruv o‘tdi. Boshqa CS2 buildlari bilan qayta sinang.

Oflayn Mirage SourceTV demosida botning 1644-tikdagi fragidan oldin 4 va keyin 2 soniya yozildi. H.264 NVENC 1280×720 60 FPS va stereo AAC. Birinchi yozuv 358 kadr (5,967 s), ovoz 5,956 s. Bot o‘rni o‘zgarmasligini tekshirish qo‘shilgach 357 kadr (5,950 s), ovoz 5,944 s. FFmpeg ikkala faylni xatosiz o‘qidi. Bu foydalanuvchining onlayn o‘yini emas. Ishchi navbat va avtomatik ishga tushirish yoqilmadi.

Lokal FACEIT profilida `scripts/native.py up-faceit` faqat Windows uchun. Asosiy sayt http://127.0.0.1:13000 da qoladi. HTTPS faqat https://localhost:3000/api/v1/auth/faceit/callback uchun. Joriy foydalanuvchining 7 kunlik localhost sertifikati 25-dekabrda tugaydi. Maxfiy sozlamalar va TLS fayllari out/native ichida, Gitga kirmaydi. Kalitlarni almashtirish uchun `scripts/configure-faceit.ps1` oynasidan foydalaning va profilni qayta boshlang. Oddiy `scripts/native.py up` provayderlarni o‘chiradi.

Yangi profil uchun native muhitini tayyorlagach uning Python interpretatori bilan `scripts/localhost_cert.py` ni ishga tushiring. Skript sertifikat yaratadi, ishonch sozlamasini o‘zgartirmaydi. Faqat egasi tasdiqlagach `out/native/localhost.cer` faylini Windows Current User → Trusted Root Certification Authorities bo‘limiga import qiling. Thumbprint, localhost va muddatni solishtiring. Yangilashda avval shu sertifikatni thumbprint bo‘yicha olib tashlang va to‘rtta localhost faylini alohida saqlang. Shundan keyin sertifikat yaratishni takrorlang.

## 2026-12-18 · 0.8.12 va real demo

Windows build 26300, RTX 5080, drayver 610.88, HLAE 2.193.2, FFmpeg 9.1 va CS2 1.41.3.5. Agentda 11/11 preflight o‘tdi. Oflayn CS2 ishga tushgach AfxHookSource2 xato berdi. Video yozilmadi. [Natijalar va qaytarish](PRODUCTION_PLAN.md). Yangi HLAE relizini tekshirmasdan real navbatni yoqmang.

Real demo testini `services/core-api` papkasidan `python manage.py test matches.test_real_demo` bilan bajaring. `DEMOLENS_TEST_DEMO` muhit o‘zgaruvchisiga rejada ko‘rsatilgan test demosining lokal yo‘lini bering. O‘zgaruvchi bo‘lmasa test o‘tkazib yuboriladi. Xesh mos bo‘lmasa test to‘xtaydi. Mavjud foydalanuvchi bazasini ishlatmang.

## 2026-12-18 · Windows 11, RTX 5080, agent 0.8.11

`codex/windows-acceptance` tarmog‘i, asos `73061d5`. Windows build 26300, NVIDIA 610.88, Python 3.12.16, FFmpeg 9.1, Node 24.13.1. [Yakuniy lokal sinovlar va cheklovlar](PRODUCTION_PLAN.md). CI va staging bu tarmoqda bajarilmadi.

1. `python scripts/native.py setup` va ikki marta `python scripts/native.py smoke` o‘tdi. SQLite, parser, web, API va namuna javob berdi. Har safar portlar bo‘shadi. Alohida vaqtinchalik bazada qayta ishga tushirgandan keyin profil va sessiya saqlandi. Chiqishdan keyin eski token rad etildi.
2. Windows PowerShell 5.1 va pwsh bilan `packaging/tests/packaging.test.ps1` o‘tdi. `packaging/build.ps1` arxivlari SHA-256 bilan tekshirildi. Alohida papkada 0.8.10 dan 0.8.11 ga o‘tish va `--status` o‘tdi. Avtomatik ishga tushirish va yorliq o‘chiq qoldi. Rust/Tauri navbati bu paketdan alohida.
3. 0.8.10 da 128×128 NVENC kadri minimal o‘lcham xatosini berdi. 0.8.11 da 1280×720 kadr muvaffaqiyatli kodlandi. Lokal API bilan o‘rnatilgan agentning `--preflight` tekshiruvlaridan 9/10 tasi o‘tdi. HLAE va uning x64 kutubxonasi topilmadi. [NVENC sinovi](../services/render-agent/README.md) uchun `DEMOLENS_TEST_NVENC=1` bilan `python -m unittest discover -s tests -v` bajarildi.
4. Keyingi qadam uchun ruxsatli .dem va HLAE kerak. CS2 yopiq paytda avval preflight qayta bajarilsin. Oflayn yozuvda o‘yinchi, raund, HUD, ovoz va kadr mosligini tekshiring. Real demo, jonli FACEIT, imzolangan tarqatish va mobil qurilma sinovlari ochiq.

Bu sahifadan boshlang. Oxirgi sinovning commitini quyidagi jadvaldan oling. Joriy HEAD va CI holatini GitHub bilan solishtiring. Har PRda ushbu jurnalni, [sinov dalillarini](PRODUCTION_PLAN.md) va [tanlangan 25 bandni](SELECTED_WORK.md) yangilang.

## 2026-12-18 · Dastlabki qabul holati, real POV sinovlaridan oldin

[TZ §14](PROJECT_REQUIREMENTS.md) bo‘yicha 56 bandning 38 tasida asosiy yechim bor (67,9%). [18 band](OPEN_REQUIREMENTS.md) qisman yoki ochiq. Windows CI haqiqiy CS2 yoki GPU’da video yaratmaydi. Reliz uchun §13.2 dagi yuklama, xavfsizlik, tiklash, staging va boshqa dalillar alohida kerak.

| O‘zgarish | Nima tekshirildi | Windows’da nima qilish kerak |
|---|---|---|
| [#62](https://github.com/ikromovvv/demo/pull/62) · 9895c32 | Yangi a’zoda statistika ulash o‘chiq. Redis uzilishi va tiklanishi lokal sinaldi. | Eski tanlov saqlanishini tekshiring. Lokal SQLite profili Redis sinovini qoplamaydi. |
| [#63](https://github.com/ikromovvv/demo/pull/63) · b07074b | Ochiq o‘yinni asrash, demo hajmi va xeshi. Sherikning TrueView o‘zgarishi 5b638c0 saqlangan. | O‘q uzish va tasvir vaqtini, ovoz va kadrlarni solishtiring. |
| [#64](https://github.com/ikromovvv/demo/pull/64) · 479b6b9 | Tokenni parallel yangilash, DPAPI, FACEIT importini takrorlamaslik. | Akkauntni uzib qayta ulang. Jonli importni faqat ruxsatli muhitda sinang. |
| [#65](https://github.com/ikromovvv/demo/pull/65) · 4a2c4a5 | Xato bilan tugagan demo ayni SHA-256 orqali qo‘lda navbatga qaytadi. Mobil kodni ikki bosqichda tasdiqlash qo‘shildi. | Qayta ochish, pauza va papka ruxsatini tekshiring. Telefon uchun alohida ulanish muhiti kerak. |
| [#66](https://github.com/ikromovvv/demo/pull/66) · a589024 | Agent 0.8.6 ish olishdan oldin CS2 holatini tekshiradi. Bo‘sh Rust navbatida Python ishga tushmaydi. Mobil OAuth ruxsatlari ko‘rinadi. | Ish olishdan avval CS2 ochiq bo‘lsa urinish sarflanmasin va konsol miltillamasin. Ish olingach CS2 ochilsa urinish sarflanishi mumkin. Yopilgach navbat davom etsin. |

### 2026-12-18 · Dockersiz ishga tushirish

[#66 PR tekshiruvlari](https://github.com/ikromovvv/demo/actions/runs/50272695588) 10/10 o‘tdi. [#66 main CI](https://github.com/ikromovvv/demo/actions/runs/50274361109) keyingi merge paytida bekor qilindi. [#67](https://github.com/ikromovvv/demo/pull/67) main’ga 6c26f3b bilan qo‘shildi. [PR tekshiruvlari](https://github.com/ikromovvv/demo/actions/runs/50274885641) 11/11 o‘tdi. [Windows 3.12 x64 va Node 22](https://github.com/ikromovvv/demo/actions/runs/50274885641/job/155066182874) muhitida ikki marta ishga tushirish, portlarni bo‘shatish, SQLite yozuvi va kalitni saqlash sinaldi. [#67 main CI](https://github.com/ikromovvv/demo/actions/runs/50276058366)da 10 ish o‘tdi, macOS navbatda qolib keyingi merge paytida bekor qilindi. Xatoda o‘rnatish, parser, migratsiya, API, web va ikkinchi ishga tushirishdan qaysi biri to‘xtaganini yozing. Web ishlashi uchun `packages/design-system` ham kerak.

Web va mobil tarif sahifasida shaxsiy tarif va operator render navbati alohida. API `operator_queue_tier` bermasa navbat darajasi yashiriladi. Standart lokal sozlamada bu kutiladi. Jamoaga a’zolikdan ruxsatni taxmin qilmang.

### Parser navbati · server uchun

[#68](https://github.com/ikromovvv/demo/pull/68) main 8eedc93 ga qo‘shildi. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50276831557) 11/11 o‘tdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50277810292) o‘tdi. [Go opscheck](../tools/opscheck/README.md) va himoyalangan API ko‘rsatkichlari birga tekshiriladi. Eski API bilan yangi parser parametrini yoqmang. Mahalliy Windows profilida `METRICS_TOKEN` o‘chiq va tahlil so‘rov ichida bajariladi. Shu sababli bu profilga monitoring kaliti qo‘shmang. Kichik serverda haqiqiy ishchi jarayonlar va tiklanish vaqtini alohida tekshirish kerak.

### Windows agenti 0.8.7 va MP4 ulashish

- [#69](https://github.com/ikromovvv/demo/pull/69) main ef94299 ga qo‘shildi. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50278655976) 11/11 va [main CI](https://github.com/ikromovvv/demo/actions/runs/50279630246) o‘tdi. Windows PowerShell va pwsh paket sinovlari muvaffaqiyatli. O‘rnatish sinovlarini alohida vaqtinchalik papkada bajaring. Avval agentni yoping. [Windows paket qo‘llanmasi](../services/render-agent/README.md) bo‘yicha arxivni boshqa papkaga oching. O‘rnatish uzilsa `.demolens-install-recovery`ni saqlang va ishonchli arxivdagi ayni o‘rnatuvchini qayta ishlating. Tiklash rad etilsa zaxiralarni o‘chirmang. Avvalgi versiyaga faqat tiklash tugagach qayting.
- Mobil ilovani yangi native modul bilan qayta yig‘ing. O‘z klipingizda yuklashni bekor qilish, oynani yopish va tizim orqali MP4 ulashishni sinang. Ulashishda galereya ruxsati so‘ralmasin. Yuboriladigan obyekt mahalliy fayl bo‘lsin. Haqiqiy qurilma sinovi ochiq.
- Matchlar ro‘yxatida o‘z statistikangizni, tayyor videolar sonini va lavha turlarini tekshiring. Batafsil sahifada barcha o‘yinchilar va voqealar saqlansin.

### Windows agenti 0.8.8 · render uchun uzilgan demo yuklamasi

- [#70](https://github.com/ikromovvv/demo/pull/70) uchun avval API, keyin agentni yangilang. Lokal diskdagi o‘z sinov demongizni render qilish paytida aloqani vaqtincha uzib tiklang. Bir xil ish va manba uchun 206 javobi qolgan baytlarni qaytarishi kerak. Eski server yoki masofaviy saqlash 200 qaytarsa fayl boshidan yuklanadi. Yakuniy xesh to‘g‘ri kelmasa yozuv boshlanmasin.
- Bu tekshiruv bitta faol render ishi doirasida. Agent jarayoni qayta ochilganda yuklashni davom ettirish yoki yangi manbadan demo olish sinalmaydi. Orqaga qaytishda agentni to‘xtating, avval eski agentni, zarur bo‘lsa eski API’ni tiklang.
- Mobil qurilmada 20 tadan ko‘p match bilan tarixni oching. Keyingi sahifani yuklash, bo‘sh FACEIT filtri, uzilish va akkaunt almashishini tekshiring. Boshqa akkaunt tarixi ko‘rinmasin. 41 matchdan 40 tasini ochib, o‘rtaga eski match bog‘lang. Oxirgi sahifani ochib tarixni yangilang. Eski sahifalarni qayta ochganda jami 42 ta match chiqishi kerak.
- Lokal sinovda oqimni ikki marta yopish va eski matchni ko‘rsatmaslik tuzatildi. PostgreSQL 768, agent 158, mobil 260 test o‘tdi. PostgreSQL va agentda ikkitadan sinov o‘tkazib yuborildi. [O‘lchovlar va cheklovlar](PRODUCTION_PLAN.md) qayd etildi. Haqiqiy Windows GPU sinovi ochiq.

### Desktop navbati, statistika va apellyatsiya

- [#70](https://github.com/ikromovvv/demo/pull/70) 6d51d18 bilan main’da. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50281111807) 11/11 o‘tdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50281978023) da 11/11 o‘tdi.
- `codex/queue-analytics-appeals` uchun [Tauri ilovasida](../apps/desktop/README.md) ruxsat berilgan alohida sinov papkasini tanlang. Pauza va qayta ochishdan so‘ng navbatni yangilang. Tayyor, kutayotgan, band va tiklanishni kutayotgan ishlar yig‘indisi umumiy pending ga teng bo‘lsin. Muddati tugagan bandlikni ekranni yangilash o‘zgartirmasin. CLI navbatdan ish olganda tiklanishini tekshiring. Ruxsatni bekor qilishni faqat shu sinov papkasida sinang. Eski paketga qaytsangiz SQLite bazasini saqlang.
- Ayni hisobda statistika, highlight va qurol tarixini taqqoslang. Oxirgi tayyor shaxsiy klip va noma’lum ko‘rsatkichlar saqlansin. [Mahalliy o‘lchovlar](PRODUCTION_PLAN.md) server yoki GPU natijasi sifatida ishlatilmaydi.
- Alohida sinov muhitida telefonda match bo‘yicha ariza yuborayotganda tarmoqni uzing. Ariza takroran avtomatik yuborilmasin. Holat va qaror tarixini yangilang. Akkaunt almashganda matn va tarix ko‘rinmasin. Reviewer matchni oldin tasdiqlagan bo‘lsa eskirgan ariza qabul qilinmasin.

- Lokal macOS da Rust 89, Tauri 4, desktop 19, mobil 273, PostgreSQL 772 test o‘tdi. PostgreSQL da 2 ta sinov o‘tkazib yuborildi. Uzilgan 201 javobi va parallel qarorda eskirgan ariza tuzatildi. Mustaqil qayta ko‘rik o‘tdi. Windows GPU va telefon sinovlari ochiq.

### Agent 0.8.9 va mobil replay

- [#71](https://github.com/ikromovvv/demo/pull/71) dba2223 bilan main’da. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50283257218) 11/11 o‘tdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50284296688) da Windows tekshiruvlari o‘tdi.
- `codex/replay-and-render-checks` uchun avval API, keyin [agent 0.8.9](../services/render-agent/README.md). FFprobe ishlashini tekshiring. O‘z demongizdan bitta klip va ikki matchdan montaj oling. 720p da 4:3 uchun 960×720, cho‘zilgan 4:3 uchun 1280×720, vertikal uchun 720×1280 kutiladi. HUD joylashuvi, o‘tishlar, oxirgi kadr va o‘q ovozi mosligini ham tekshiring. Ovoz yo‘li mavjudligi ovoz eshitilishini kafolatlamaydi.
- Alohida sinov API’sida kichik CLIP_MAX_BYTES bilan yangi ish oching. Limitdan katta MP4 yuborilmasin. FFprobe muddati tugasa ham ish muvaffaqiyatli deb belgilanmasin. Xato va tozalash natijasini yozing. Orqaga qaytishda agentni yopib 0.8.8 ni tiklang.
- Telefonda kill tanlang, vaqt uch soniya oldinga qaytsin va raund boshidan o‘tmasin. Fondan qaytganda ijro to‘xtab tursin. Internet uzilganda qayta urinish, akkaunt almashganda eski javob tashlanishi va ekran o‘quvchi matnlarini tekshiring. Granata statistikasida noma’lum team flash qiymati nolga aylanmasin.
- Lokal FFmpeg ikki sintetik manbadan besh formatni muvaffaqiyatli yaratdi. [O‘lchovlar](PRODUCTION_PLAN.md) haqiqiy CS2, GPU va telefon sinovlaridan alohida.

### Agent 0.8.10 va reyting

- [#71 main](https://github.com/ikromovvv/demo/actions/runs/50284296688) da 10 ta ish o‘tdi, macOS navbatda bekor qilindi. [#72](https://github.com/ikromovvv/demo/pull/72) fc0b76d bilan main’da. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50285548235) va [main CI](https://github.com/ikromovvv/demo/actions/runs/50286507626) 11/11 o‘tdi.
- `codex/leaderboard-and-disk-check` uchun [agent qo‘llanmasi](../services/render-agent/README.md) bo‘yicha `--preflight` bilan ish diskini tekshiring. Windows testida `python -m unittest discover -s tests -p test_capture_lifecycle.py` ni services/render-agent ichida bajaring. Sinovlar bo‘sh joyni sun’iy almashtiradi. Diskni ataylab to‘ldirmang.
- Joy 20 GiB dan kam yoki o‘lchash xatosida agent ish olmasin. Takroriy bir xil ogohlantirish chiqmasin. Joy yetarli bo‘lgach, CS2 yopiq bo‘lsa navbat davom etsin. Ochiq CS2 majburiy yopilmasin. Natijaga ish diski bo‘sh joyi, agent versiyasi va xabarlarni maxfiy ma’lumotsiz yozing.
- Telefonda reytingdan tashqarida qolgan matchlar izohlarini web bilan taqqoslang. Boshqa foydalanuvchining sabablari ko‘rinmasin. O‘z o‘rningizga o‘tish, internet uzilganda qayta urinish hamda akkaunt almashishini tekshiring. [Server o‘lchovlari](PRODUCTION_PLAN.md) lokal sintetik ma’lumotlardan olindi.

### Ruxsatli papkani kuzatish va demo importi

- [#73](https://github.com/ikromovvv/demo/pull/73) b6532b3 · [PR CI](https://github.com/ikromovvv/demo/actions/runs/50287923088) 11/11. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50288685959) holatini alohida tekshiring.
- `codex/folder-watch-and-demo-import` · Desktopni ochganda kuzatuv o‘chiq bo‘lsin. Papkani tanlang, kuzatuvni yoqing, barqaror demo qo‘shing. Navbat bir marta oshsin. Nusxa yarating va keyingi tekshiruvdan so‘ng nusxani o‘chiring. Asl fayl navbatdan ochilsin. Faylni shu nom va hajmdagi boshqa demo bilan almashtirib tekshiring.
- Katta fayl tekshirilayotganda kuzatuvni to‘xtating, pauza va ruxsatni bekor qilishni alohida sinang. Eski oyna boshqa papkadan fayl olmasin. Qayta ochganda kuzatuv o‘zidan yoqilmasin. Ortga qaytish uchun kuzatuvni o‘chirib qo‘lda skanerlang. SQLite navbatini saqlang.
- FACEIT importini ruxsatli tugagan matchda qo‘lda boshlang. Rad javobida faylni qo‘lda yuklash mumkinligini tekshiring. Demo tarixi, tahlil holati va match havolasini solishtiring. Hisobotga imzolangan havola yoki mahalliy yo‘lni kiritmang. [Mahalliy sinovlar](PRODUCTION_PLAN.md) jonli manba va Windows qabulini ochiq qoldiradi.

### Desktop navbatini yangilash va telefonda importlar tarixi

- [#74](https://github.com/ikromovvv/demo/pull/74) 57bd028 · [PR CI](https://github.com/ikromovvv/demo/actions/runs/50290579291) 11/11. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50291475549) alohida. #73 main uchun macOS ijrochisi ajratilmadi.
- `codex/queue-upgrade-mobile-imports` · Avval alohida sinov profilida oldingi desktop bilan navbat yarating. Papka ruxsati, pauza, vazifalar soni va oxirgi natijani yozing. Ilovani yoping va shaxsiy holat papkasini zaxiralang. Yangilab ikki marta oching. Qiymatlarni solishtiring. Avvalgi versiya bilan ham navbatni oching. Ishchi bazaga sun’iy xato kiritmang. `agent/rust-core` ichida `cargo +stable test --locked --test upgrade` vaqtinchalik bazalarda ishlaydi.
- Telefonda Matchlar → Oxirgi importlar bo‘limini oching. Import vaqtida boshqa sahifaga o‘tib qayting. Tayyor match ochilsin. Xatoli demoni qayta tahlil qilish tugmasini ikki marta tez bosing. Bir so‘rov ketishini, internet uzilganda tugma qayta ishlashini va fon rejimida so‘rov jo‘natilmasligini tekshiring.
- Bir xil sinov demosini ikki akkauntdan turli nomlar bilan yuboring. Tarix tartibi har akkauntning import vaqtiga mos bo‘lsin. Telefon, web, match va eksportda oldingi akkauntning fayl nomi chiqmasin. Har kim faqat o‘zining tayyor kliplari sonini ko‘rsin. Jurnalga fayl nomlari, tokenlar va mahalliy yo‘llarni yozmang. [O‘lchov va qaytish tartibi](PRODUCTION_PLAN.md).

### 3D kamera va tarif limitlari

- [#75](https://github.com/ikromovvv/demo/pull/75) 9eda1cc · [PR CI](https://github.com/ikromovvv/demo/actions/runs/50292805068) va [main CI](https://github.com/ikromovvv/demo/actions/runs/50293726682) 11/11 o‘tdi.
- `codex/replay-camera-and-resource-limits` · Windows brauzerida haqiqiy ruxsatli matchda 3D ko‘rinishni oching. Kamerani aylantiring, yaqinlashtiring va yo‘nalish tugmalari bilan siljiting. Ikki o‘yinchini navbat bilan kuzating. Halok bo‘lish, ma’lumoti yo‘q vaqtga o‘tish va erkin rejimga qaytishda oldingi nuqta saqlansin.
- Oynani toraytirib, «Replayni ekranga sig‘dirish» tugmasini sichqoncha va klaviaturada sinang. Kuzatuv tugasin va ko‘rinish yangi o‘lchamga moslansin. Yangi raund o‘z chegaralariga mos ochilsin. WebGL xatolari, brauzer, GPU va ekran o‘lchamini yozing. Bu ko‘rinishda o‘yinchining aniq vertikal qarash burchagi mavjud emas.
- Oxirgi bo‘sh joy uchun parallel yaratishni vaqtinchalik PostgreSQL bilan `python manage.py test accounts.test_developer_quota_concurrency` orqali tekshiring. Test tashqi webhook yubormaydi. Haqiqiy token va manzillarni ishlatmang. SQLite ikkita parallel sinovni o‘tkazib yuboradi.
- CPU va virtual xotira chegaralari [Linux CI](../.github/workflows/ci.yml) da tekshiriladi. Bu tekshiruvni Windows GPU natijasi sifatida yozmang. [Mahalliy dalillar va qaytarish](PRODUCTION_PLAN.md).

### Alohida hisob · tashqi qabuldan oldingi ishlar

Foydalanuvchi so‘ragan alohida hisobda [ochiq bandlar](OPEN_REQUIREMENTS.md) raqamlari ishlatiladi. 3, 4, 5, 6, 7, 14, 16 va 18-bandlar jonli manba, qurilma, mustaqil baho yoki tashqi qarorga bog‘liq bo‘lgani uchun maxrajdan chiqarildi. Ushbu 8 band ochiqligicha qoladi. Qolgan 48 banddan 38 tasida asosiy yechim bor (79,2%). Yana 10 band (20,8%) qisman bajarilgan yoki ochiq. Bu teng vaznli hisob. Ish soatlari ulushi va reliz tayyorligi alohida baholanadi.

- 1, 2, 8, 9, 10 · ruxsatli match tarixi va demo olish, uzilishdan tiklash hamda qo‘shimcha adapterlar. Manba ruxsatisiz avtomatik yuklashni yoqmang.
- 11, 12, 13 · desktop yangilanishi, 3D xarita va kamera, web va mobil imkoniyatlar farqlari.
- 17, 19 · tarif va navbat huquqlari, kichik serverda yuklama va xizmatlarning tiklanishi. Operator renderi huquqini parser yoki AI uchun avtomatik ishlatmang.

## Ishni xavfsiz davom ettirish

1. [AGENTS.md](../AGENTS.md), [TZ §§11–14](PROJECT_REQUIREMENTS.md), [rejaning oxirgi yozuvlari](PRODUCTION_PLAN.md) va ochiq PRlarni o‘qing. Bir ishni ikkita agent parallel boshlamasin. Docker ishlatmang. Prodga chiqarmang.
2. PowerShell’da loyiha ildizidan holatni tekshiring. O‘zgargan fayllar yoki ajralgan tarix bo‘lsa sherik ishini saqlang. Majburiy push, reset va avtomatik tozalash ishlatmang.

```powershell
git status --short --branch
git fetch origin
git log -5 --oneline origin/main
```

3. Toza ish papkasida `git switch main` va `git merge --ff-only origin/main` bilan yangilang. Sinov uchun `git rev-parse HEAD` ni qayd qiling. Tuzatishlarni alohida qisqa `codex/` tarmog‘ida qiling. Reja, regressiya, mustaqil ko‘rik va yashil PR tekshiruvlaridan keyin main’ga birlashtiring.
4. Maxfiy kalitlar, qurilma kodi, cookie, token, haqiqiy demolar, ism va fayl yo‘llarini log yoki Gitga qo‘shmang. Steam parolini so‘ramang. `out/native/` ichidagi mavjud bazani, media va kalitni saqlang.

## Dockersiz Windows sinovi

Yangilanishdan so‘ng birinchi ishga tushirishdan oldin xizmatlarni to‘xtatib, mavjud `out/native/` papkasining yopiq zaxira nusxasini saqlang. Ishga tushirish SQLite migratsiyalarini avtomatik bajaradi. Python 3.12 x64, Node.js 22 va npm kerak. Birinchi o‘rnatishda internet ishlashi kerak. Portlar band bo‘lsa begona jarayonni to‘xtatmang.

```powershell
py -3.12 scripts/native.py setup
if ($LASTEXITCODE -ne 0) { throw "O‘rnatish tugamadi" }
py -3.12 scripts/native.py smoke
if ($LASTEXITCODE -ne 0) { throw "Ishga tushirish sinovini tekshiring" }
py -3.12 scripts/native.py up
```

Boshqa PowerShell oynasida `py -3.12 scripts/native.py check` bajaring. [Bosh sahifa](http://127.0.0.1:13000/), [montaj namunasi](http://127.0.0.1:13000/matches/sample#studio) va [API](http://127.0.0.1:18000/api/v1/ready) ochilsin. Ctrl+C bilan to‘xtatib, qayta ishga tushirganda akkaunt va tarix saqlansin. Namunada video buyurtma qilinmaydi.

| Sinov | Kutiladigan natija |
|---|---|
| [Shaxsiy render agenti](HOME_PC.md#video-yaratish) | Eski importerni to‘xtating. Yangi bo‘sh `RENDER_WORK_DIR` va bo‘sh operator tokeni bilan `agent.py --worker` ishlating. Shunda Downloads skan qilinmaydi. O‘z akkauntingiz bilan ulang. Avval preflight. FFmpeg, FFprobe, NVENC, HLAE, CS2, disk va API tekshirilsin. |
| Bitta qisqa demo | O‘yin yopiq paytda boshlang. Agent CS2’ni `-insecure` bilan ochadi. Faqat oflayn demo ijrosini sinang. MP4 ochilsin, tanlangan raund, HUD hisobi, vaqt, o‘yinchi va ovoz mos kelsin. Keyin uzoqroq klipda agent holatini kuzating. |
| Formatlar | Classic 4:3 asl va cho‘zilgan ko‘rinish, Hype 9:16, Square 1:1. FFprobe bilan o‘lcham, davomiylik, video va audio oqimlarini tekshiring. |
| Bir nechta match | Faqat bog‘langan Steam ID va shu o‘yinchi qatnashgan o‘z demolarida sinang. Intro birinchi, outro oxirgi, logo har ikkala matchda chiqsin. Oddiy lokal email profilida bog‘lanish bo‘lmasa bu sinovni ochiq qoldiring. |
| [Rust CLI](../agent/rust-core/README.md) va [Tauri](../apps/desktop/README.md) | Node 24, stable MSVC Rust, VS C++ va WebView2 kerak. Rust va Tauri bir xil `%LOCALAPPDATA%\DemoLens\LocalQueue` bazasidan foydalanadi. Avval `status`ni ko‘ring. Mavjud navbatga tegmang, zarur bo‘lsa alohida Windows foydalanuvchisida sinang. Boshqa demo papkasi bazani ajratmaydi. Rust `link` uchun ishonchli HTTPS kerak. Skan, takroriy fayl, pauza, davom ettirish va qayta ishga tushirishni tekshiring. Ruxsatni bekor qilish lokal navbat va tahlil xulosalarini o‘chiradi. |
| Telefon | Lokal profil faqat loopback’da. Telefonni shu manzilga yo‘naltirmang. Alohida ruxsatli sinov muhitida qurilma kodi, OAuth huquqlari va uzishni tekshiring. |

Xato bo‘lsa bosqich, kutilgan va amaldagi natija, takrorlash yo‘li, maxfiy ma’lumotsiz xabar va tegishli testni yozing. Tashqi provayderga yoki yangi ruxsatga bog‘liq sinovlarni ochiq belgilang. [Operator GPU rejimi](GPU_WORKER_RUNBOOK.md) shaxsiy PC profilidan alohida.

## Keyingi agent uchun qayd

Har sinovda sana, PR yoki commit, OS, GPU va drayver, bajarilgan buyruqlar, o‘tgan va o‘tkazib yuborilgan testlar, CI havolasi, ochiq muammo va keyingi ishni yozing. Bir xil namunada CPU, maksimal RAM, p95 va tezlikni o‘lchang. O‘lchanmagan qiymatni bo‘sh qoldiring.
