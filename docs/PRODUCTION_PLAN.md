# DemoLens — prodgacha ish rejasi

## 2026-12-19 · TZ §14 qolgan qabul ishlari

§14 qamrovi [42/56 (75,0%)](TZ_AUDIT.md). Yangi Steam matchini kutish qolgan ishlarni to‘xtatmaydi. Quyidagi sinovlar tegishli bandlarning dalillarini kengaytirdi.

| TZ bandi | Tekshirilgan natija | Qabul uchun qolgan ish |
|---|---|---|
| 46 · Mobil | Android va iOS Hermes paketlari hamda Expo web eksporti yig‘ildi. Haqiqiy Mirage MP4 uchun to‘rtta byte range e’lon qilingan chegaralar va fayldagi baytlarga mos keldi. Fayl oxiridan keyingi so‘rov HTTP 416 qaytardi. | Mahalliy reliz konfiguratsiyasida iOS bundle identifikatori, Android package va EAS loyiha UUID yo‘q. Imzolangan buildlarda login, SecureStore, push va galereyani haqiqiy qurilmalarda tekshirish kerak. |
| 50 · Demo adapteri | `Demo.Source` va amaldagi import yo‘llari ko‘rib chiqildi. | Qo‘shimcha platforma uchun tasdiqlangan demo API ruxsati va real sinov materiali kerak. |
| 52 · To‘lov | Billing yo‘llari va qaytarim yozuviga kirish tekshirildi. | Checkout va webhook adapteri, provayderning sinov muhiti hamda qaytarimdan keyingi obuna holati ochiq. |
| 53 · Tarif | Render navbati tarif ustuvorligini qo‘llaydi. Parser bitta umumiy navbatdan foydalanadi, AI so‘rovlari sinxron ishlaydi. | Parser va AI uchun ustuvorlik, Free navbatining chegaralangan kutishi, qayta urinish va joriy huquqni sinash. |
| 55 · Mintaqalar | Haqiqiy klip vaqtida UZ, KZ va KG vaqt ko‘rinishlari mos keldi. KG formatida kun almashishi to‘g‘ri chiqdi. | Mintaqaviy tarmoq kechikishi, qurilmada til va vaqt ko‘rinishi hamda bozor talablarining tasdig‘i kerak. |
| 56 · Yuklama | Linux CI’da 1 CPU va 2 GiB virtual manzil chegarasi bilan 4 yuklama oqimi 640 ta oddiylashtirilgan HTTP so‘rovida 76,40 so‘rov/s berdi. Eng yuqori yo‘nalish p95’i 56,35 ms. HTTP, transport va javob xeshi xatolari 0. Redis qayta boshlanganidan keyin 69,02 ms da tayyor bo‘ldi. | PostgreSQL cheklangan jarayon tashqarisida ishladi. Mustaqil tarmoq mijozi, butun xizmatlar uchun CPU/RAM chegarasi hamda yuklama davomida tiklanish ochiq. |

56-bandning alohida Windows o‘lchovida haqiqiy ochiq Mirage demo izolyatsiyalangan API’da 9 raund va 64 kill sifatida tahlil qilindi. Upload va tahlil 3,307 soniya davom etdi. O‘lchovchi mijoz boshqa jarayondan TCP loopback orqali so‘rov yubordi. Har profilda 384 so‘rov bor. Bitta oqim 131,25 so‘rov/s, to‘rtta oqim 129,55 so‘rov/s berdi. Egasi uchun eng yuqori yo‘nalish p95’i 21,00 ms va 137,22 ms bo‘ldi. Noto‘g‘ri status, javob xeshi va transport xatolari 0. Egasi replay va heatmap’ni oldi, begona Free akkauntga ikkalasi uchun HTTP 404 qaytdi. Alohida API jarayonida CPU sarfi 6,795 va 7,528 ms/so‘rov, butun jarayon davomida tahlilni ham qo‘shgan cho‘qqi xotira 393,26 MiB. Sinov Django WSGI, SQLite va lokal kesh bilan o‘tdi. Kichik Linux serveri, alohida tarmoq, proksi va yuklama ostida tiklanish ochiq.

[Linux CI natijasi](https://github.com/ikromovvv/demo/actions/runs/50371212273/job/155398321484) va [ish jurnali](DELIVERY_UZ.md).



## 2026-12-19 · Replay etaloni va Windows navbati

Haqiqiy ikki FACEIT replay’dan olingan namunada 6/6 mustaqil K/D/A tekshiruvi hamda bitta POV bilan chegaralangan clutch mos keldi. Ma’lumotlar shaxsiy korpusda, Gitdagi natija agregat. Windows Rust CLI bitta haqiqiy Mirage demosini dublikatdan ajratib, 23 raund va 80 lahzani yozdi. Test ruxsati bekor qilindi, demo nusxalari saqlandi. Mavjud Windows agent paketi vaqtinchalik imzo bilan tekshirildi va alohida joyga ko‘chirildi. Bu tajribada nashr kaliti va haqiqiy yangilash ishlatilmadi. [TZ sinov jurnali](DELIVERY_UZ.md).

## 2026-12-18 · U18 web buyurtmasidan POV yuklashgacha

Mahalliy Windows va shaxsiy agent bilan real FACEIT Mirage 17-raund sinovi o‘tdi. Web buyurtma 201, agent yakunlash 200, Chrome MP4 yuklashi va server nusxasi SHA-256 bo‘yicha bir xil. 1440×2560, 120 FPS, stereo AAC. Agent navbatdagi boshqa ishlarni olmasligi uchun bog‘langan qurilmaga klipni ID bo‘yicha tanlash yo‘li qo‘shildi. Windowsda jarayon ro‘yxati [Toolhelp snapshot](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot) bilan tekshiriladi. Ish tugagach sinov qurilmasi uzildi. Ortga qaytishda tanlangan worker’ni to‘xtatib, oldingi agent va API versiyasiga qayting, tayyor video va boshqa buyurtmalarni saqlang. Operator va staging qabuli ochiq. [U18 qabul jurnali](DELIVERY_UZ.md).

## 2026-12-18 · [TZ 1.1 va 35 ta qabul mezoni](PRODUCT_ACCEPTANCE_UZ.md)

[Tasdiq kutayotgan 9 bosqich](SETTINGS_AUDIT_UZ.md) Settings tekshiruvidan boshlanadi. Birinchi qabul zanjiri A02 → M01 → R01–R05 → V02–V04. FACEIT Downloads vakolati, litsenziyalangan xarita, 2D ravonligi va operator navbatidan tayyor MP4 gacha test ochiq. 12 raund uchun Round va Highlight so‘rovlari 36 dan 2 ga tushdi. Bu butun so‘rov tezligi o‘lchovi emas.

## 2026-12-18 · FACEIT huquqlari, match va video

[§14 bo‘yicha hisob](TZ_AUDIT.md) 41/56 (73,2%). 12 band qisman, 3 band ochiq. [Dastlabki ro‘yxat](OPEN_REQUIREMENTS.md) bo‘yicha 3 va 8-bandlar tasdiqlandi. 9-band qisman bajarilgan.

- **Jonli FACEIT.** Data API’dan 71 ta match olindi. Eng so‘nggi matchda o‘yinchi, tugagan holat va demo havolasi tekshirildi. Haqiqiy import takrorlanmadi. Data kaliti bilan imzolash so‘roviga HTTP 403 qaytdi. [FACEIT](https://docs.faceit.com/getting-started/Guides/download-api/) Downloads uchun alohida token talab qiladi va yangi arizalarni vaqtincha qabul qilmayapti.
- **Windows.** Chrome’da **Watch Demo** orqali olingan de_dust2 demosida 22 raund va bog‘langan o‘yinchi uchun K/D/A 10/19/7 tasdiqlandi. [12-raunddagi ikki frag](WINDOWS_HANDOFF.md) mahalliy Django’da yopiq saqlandi. Server avtomatik yuklashi va operator navbati bu sinovga kirmadi.
- **Mahalliy tekshiruv.** Web uchun 196 ta, PostgreSQL bilan 47 ta va Windows profilida 14 ta test o‘tdi. Chrome’da 71 ta o‘yin, Dust2 filtri bilan 23 ta o‘yin ko‘rindi. Video kartasidan 1920×1080 oqim ishga tushdi. [CSdemo bo‘yicha 14 bo‘lim](TZ_AUDIT.md#csdemo-bilan-14-bolim-boyicha-solishtirish) alohida solishtirildi.
- **Keyingi ish.** CI va staging dalillari ochiq. Ruxsat olingach, yangi matchni avtomatik olish, tahlil qilish va qayta ochganda dublikat chiqmasligini jonli tekshiring. Operator navbatida xususiy lavha yaratish va uni faqat ruxsatli akkaunt ko‘ra olishini tekshiring. §13.2 shartlari ochiq.
- **Ortga qaytish.** [Windows profilida](FACEIT_DOWNLOADS_REQUEST.md) Downloads tokenini faol sozlamadan ajrating va `up-faceit` bilan qayta boshlang. Mavjud matchlar, fayllar va OAuth sozlamalarini saqlang.

## 2026-12-18 · FACEIT tarixini tekshirishdan oldingi lokal sinovlar

[ZIP bo‘yicha hisob](TZ_AUDIT.md) 39/56 (69,6%). 14 ta qisman va 3 ta ochiq band bor. §13.2 bo‘yicha relizga ruxsat berilmagan.

- [Windows jurnalida](WINDOWS_HANDOFF.md) HLAE orqali haqiqiy oflayn POV ikki marta yozilgani qayd etildi. Agent testlaridan 171 tasi o‘tdi, 3 tasi o‘tkazib yuborildi.
- PostgreSQL 18 da AI, tarif va heatmap bo‘yicha 102 test o‘tdi. AI so‘rovi boshlanishida akkauntning amaldagi roli va faolligi qayta tekshiriladi. Tashqi modelga so‘rov qilinmadi.
- Real demo asosida kattalashtirilgan 15,17 MB pozitsiyalar uchun 3 o‘lchov medianasi Python bilan 441 ms, avvalgi Go bilan 287 ms, yangi Go bilan 214 ms. Alohida Go jarayoni cho‘qqi xotirasi 58,76 dan 26,52 MiB ga tushdi. Natijalar bir xil. Bazaga so‘rov va HTTP hisobga olinmadi. Kichik demo va lokal SQLite Python yo‘lida qoladi. PostgreSQL ishchilarida qaytarish uchun HEATMAP_GO_BINARY sozlamasini olib tashlab qayta ishga tushiring.
- Steam kirishi akkauntni tasdiqladi. [Tarix sinovi](../scripts/steam_history.py) ruxsatli lokal terminal uchun, faqat natija holatini qaytaradi. Haqiqiy tarix, GC va avtomatik demo olish tasdiqlanmagan. Sakkiz tilda qo‘lda import yo‘li ko‘rsatiladi. 188 web testi, TypeScript va tarjima tekshiruvlari o‘tdi.
- Windows FACEIT profilida rasmiy Data API orqali CS2 ma’lumoti olindi (HTTP 200). OAuth boshlanishi, PKCE S256 va HTTPS orqali bekor qilish javobi tekshirildi. Terminaldan kirish sahifasiga murojaat Cloudflare brauzer tekshiruviga tushdi. Haqiqiy foydalanuvchi roziligi, token almashinuvi, match tarixi va Downloads huquqi hali tekshirilmagan. Alohida PostgreSQL bazasida 42 ta FACEIT testi va 18 ta lokal sozlash hamda Steam testi o‘tdi.

2026-12-16 · Asos `c14b021` · [TZ](PROJECT_REQUIREMENTS.md) §§12–16 · [Funksiyalar ro‘yxati](STATUS_AND_NEXT.md)

**Qaror — ishlab chiqishni davom ettirish, ommaviy relizni kutish.** Upload → parser → statistika → replay zanjiri bor. [ROADMAP](ROADMAP.md) tarixiy qaydlarida ayrim tayyor funksiyalar ham navbatda turibdi. Foizlar reliz mezoni sifatida ishlatilmaydi. Quyidagi jadval ustuvor ishlarni ko‘rsatadi. Har bir relizda TZ va funksiyalar ro‘yxati bo‘yicha qamrovni qayta tekshiramiz.

## 2026-12-18 · Haqiqiy Mirage demo va HLAE sinovi

Asos `3761fbc`, lokal `codex/windows-acceptance`. Foydalanuvchi disklarida yaroqli shaxsiy match topilmadi. [demoparser ochiq test demosi](https://github.com/LaihoE/demoparser/blob/2e83bd2b0308d7e04e45067b476441b2026ad3c4/src/parser/test_demo.dem) Git obyekt xeshi bilan tekshirildi. Demo va render fayllari Gitga kiritilmadi.

- 60 601 900 bayt, de_mirage, 64 tick/s. Parser 10 o‘yinchi, 9 raund, 64 ta kill va 28 ta highlight topdi. Lokal HTTP orqali birinchi import 201 va 2,992 s, restartdan keyin takrori 200 va 0,261 s. Bitta match saqlandi. Ikkinchi raund pozitsiyalari, heatmap, iqtisod va granata so‘rovlari ikkala ishga tushirishda ham HTTP 200 qaytardi.
- [Takroriy test](../services/core-api/matches/test_real_demo.py) SQLite va alohida PostgreSQL 18 klasterida o‘tdi. Ikki egaga bitta tahlil, begona foydalanuvchi uchun 404, 9 raund bo‘yicha vaqt ketma-ketligi, kill va heatmap yig‘indilari tekshirildi. Statistikalar shu namunadagi regressiya uchun. Mustaqil ekspert yorliqlari bilan aniqlik o‘lchanmadi.
- Ikkinchi raunddagi haqiqiy pozitsiyalardan lokal 4× tezlikda ovozsiz 2D ko‘rinish olindi. RTX 5080, H.264, 1280×720, 30 FPS, 529 kadr, 17,633 s. FFmpeg dekodlashdan o‘tdi. Bu alohida sinov artefakti. CS2 ichida POV yozish ochiq.
- [HLAE 2.193.2](https://github.com/advancedfx/advancedfx/releases/tag/v2.193.2) ZIP SHA-256 tekshirildi. CS2 1.41.3.5 oflayn ishga tushdi. AfxHookSource2 xatolari chiqdi, 160 soniyada yozuv olinmadi. O‘yin yopildi. Agent 0.8.12 da profil alohida, Steam Cloud yozuvi o‘chiriladi. FFmpeg konfiguratsiyasi tekshiriladi. O‘yin ichidagi moslik alohida tekshirilishi kerak. 171 render testidan 168 tasi o‘tdi, 3 tasi o‘tkazib yuborildi. Maxfiylik bo‘yicha ko‘rikdan so‘ng yo‘llar xatolardan olib tashlandi va 16 ta jarayon testi qayta o‘tdi.
- Operator navbatini ishga tushirmang. Mos HLAE relizida oflayn yozuv, POV va audio sinxronligini qayta tekshiring. Qaytishda agentni to‘xtating, sozlamalarni saqlang. 0.8.11 da profil ajratilmaydi, shuning uchun eski paketda yozuvni o‘chiq qoldiring. CI, staging, Steam/GC va FACEIT jonli tekshirilmadi. §14 hisobidagi 18 ochiq band saqlandi.

## 2026-12-18 · Windows sinovi, FACEIT va tarif limitlari

Asos `73061d5`, lokal tarmoq `codex/windows-acceptance`. [Windows jurnali](WINDOWS_HANDOFF.md) va [ochiq bandlar](OPEN_REQUIREMENTS.md). TZ §14 bo‘yicha 38/56 hisobi o‘zgarmadi.

- FACEIT tarixida tasdiqlanmagan K/D/A, natija, hisob va sana noma’lum qoladi. Haqiqiy nol saqlanadi. Noto‘g‘ri match ID chiqarilmaydi. K/D/A to‘liq bo‘lmasa mavjud baho o‘zgarmaydi. Eski mijozlarga faqat to‘liq qatorlar beriladi. Web va mobil mijozlar `?sparse=1` bilan qo‘shimcha yozuvlarni oladi. Yangi kesh avvalgi noto‘g‘ri nollarni qayta ishlatmaydi. Oldingi tekshiruv yozuvlari ommaviy o‘zgartirilmadi.
- Tarif pasayganda eng oldin yaratilgan, bekor qilinmagan kalitlar va eng eski webhooklar limit doirasida ishlaydi. O‘chirilmagan nofaol webhook ham joy egallaydi. Ortiqcha resurslar `suspended` deb ko‘rsatiladi. Joy bo‘shasa yoki tarif oshsa huquq tiklanadi. Boshlangan so‘rov tugashi mumkin. Cheklov paytida o‘tkazib yuborilgan xabarlar avtomatik qayta jo‘natilmaydi. Tarixni ko‘rish va resursni olib tashlash mumkin.
- Windows agenti 0.8.11 da NVENC tekshiruvi va HUD manzillari tuzatildi. RTX 5080 da sintetik ikki klipdan 16:9, 4:3, cho‘zilgan 4:3, 9:16 va 1:1 MP4 yaratildi. FFprobe va to‘liq dekodlash orqali 720p, 60 FPS, H.264, 1,25 soniya, 48 kHz stereo AAC hamda ovoz oralig‘i tekshirildi. Zaxira sinovi media ildizi va ichki papkalarda symlink hamda Windows reparse point orqali boshqa papkaga o‘tishni rad etadi.

| Lokal tekshiruv | Natija |
|---|---|
| PostgreSQL 18.0, `manage.py test --noinput` | 805 dan 800 o‘tdi, 5 tasi o‘tkazib yuborildi, 175 s. Vaqtinchalik klaster to‘xtatildi. Alohida 79 ta limit va import testi ham o‘tdi. |
| Django va SQLite | Dastlabki to‘liq sinovda 804 dan 767 o‘tdi, 37 tasi o‘tkazib yuborildi. Yakuniy FACEIT tekshiruvida 35 ta o‘tdi. `check` va `makemigrations --check --dry-run` o‘tdi. |
| Web va mobil | 188 va 294 test, ikkala TypeScript tekshiruvi, til kataloglari, 6 ta katalog testi, Next.js production build va Expo orqali Android, iOS hamda web eksporti o‘tdi. |
| Windows agenti | 167 dan 164 o‘tdi, 3 tasi platforma va symlink ruxsati tufayli o‘tkazib yuborildi. ZIP checksum, yangilash va ikki PowerShell versiyasida tiklash sinovi o‘tdi. |
| Parser, skript va SDK | Parser 76 o‘tdi, 2 tasi o‘tkazib yuborildi. Skriptlar 32 o‘tdi, 3 tasi o‘tkazib yuborildi. Python va JS SDK uchun 4 tadan o‘tdi. |
| HTTP, SQLite va mahalliy Django serveri | Alohida vaqtinchalik profilda ro‘yxatdan o‘tish, restart va sessiyani yopish o‘tdi. 4 parallel mijoz bilan ready, profil, kalitlar va ulanmagan FACEIT tarixi uchun 120 GET so‘rovning barchasi 200. p95 28,64 ms, 406,18 so‘rov/s. CPU va maksimal RAM o‘lchanmadi. |

Mustaqil ko‘rikda eski mijozlarga moslik va ID tekshiruvi tuzatilib qayta ko‘rildi. Migratsiya yo‘q. Avval API, keyin mijozlar yangilanadi. Qaytarishda agentni to‘xtating, navbat va import tarixini saqlang. Oldingi paketda NVENC tekshiruvi xato berishi mumkin. API ortga qaytarilsa tarifdan tashqari kalitlar va webhooklar yana ishlashi mumkin. Avval bunday resurslarni tekshiring.

Yangi branch uchun CI va staging bajarilmadi. FACEIT javoblari va tashqi webhooklar testda modellashtirildi. HLAE, haqiqiy demo, mobil qurilma, litsenziyali xarita, jonli provayderlar va cheklangan serverdagi yuklama sinovi ochiq. §13.2 bo‘yicha relizga ruxsat berilmadi.

## 2026-12-18 · §5.2 · FACEIT import tarixi

- [Render agenti 0.8.3](../services/render-agent/README.md) brauzerdan olingan faylni UUID va SHA-256 bilan ajratadi. API manzili va akkauntga bog‘langan yozuv birinchi yuborishdan oldin saqlanadi. Operator rejimi alohida. Fayl o‘zgarishi har bir bo‘lak yuborilishidan oldin tekshiriladi. Tarixda token va ism saqlanmaydi.
- Birinchi marta ko‘rilgan faylning egasi noma’lum. Har akkaunt uchun alohida yopiq papka ishlating. O‘tishdan oldin eski agentni to‘xtating va tarix hamda qayta urinish faylini zaxiralang. Eski egasiz yozuvlar bo‘yicha matchlar avtomatik yuborilmaydi. Ortga qaytishda skanerni to‘xtating, yangi tarixni asrang va eski versiyaga bo‘sh papka bering.
- macOS’da 200 MiB sintetik fayl va tarmoq o‘rniga lokal qabul qiluvchi bilan birinchi skan 402 ms, CPU 397 ms bo‘ldi. O‘zgarmagan fayl bilan 100 takroriy skanda p95 0,37 ms, jami CPU 24,9 ms, 4 015 skan/s va jarayonning eng yuqori RSS qiymati 35,4 MiB bo‘ldi. Jami bitta yuborish qayd etildi. Bu o‘lchov kichik server yoki haqiqiy tarmoq tezligini ko‘rsatmaydi.
- 8–9-bandlar qisman. Mos matchni ruxsatli manbada aniqlash, avtomatik olish, jonli FACEIT, staging va Windows CS2/GPU ochiq. §14 hisobi 38/56.
- Mustaqil qayta ko‘rikdan o‘tdi. Lokal 116 testdan 115 tasi o‘tdi. Windows uchun ChangeTime sinovi lokal o‘tkazib yuborildi. Windows CI paket yig‘ishdan oldin import testlarini ham bajaradi.

## 2026-12-16 · main bilan integratsiya

- 1dde592 gacha bo‘lgan mobil pleyer, galereya, highlight filtri va raqib rakursi Studio, HUD va ko‘p matchli montaj bilan birlashtirildi. Asl 4:3 va 16:9 gacha cho‘zilgan 4:3 alohida. Hype 9:16 qoladi.
- Lokal PostgreSQL 18 + Redis va SQLite sinovlarida 358 tadan test, mos ravishda 1 va 2 tasi o‘tkazib yuborildi. Parser 22, render 35, SDK 4+4, mobil 22 va typecheck, ishga tushirish va tiklash 12, web 20 test va 28 sahifali build o‘tdi. Playwright 390 px da cho‘zilgan format va raqib rakursi tanlandi. CI PostgreSQL 16 va Redis’ni bevosita runnerda ishga tushiradi. CI natijasini PR tekshiruvlaridan tekshiring.
- Reliz oldidan yozishni to‘xtating, zaxira oling va eski agentlarni o‘chiring. 0016 faqat Studio’dan oldingi victim_pov maydoni bor 4:3 yozuvlarni cho‘zilgan deb belgilaydi. template va victim_pov yo‘q eski 4:3 yozuvlarda fayl DAR qiymatini FFprobe bilan, navbatdagilarni agent tarixi bilan tekshiring. Audit tugamaguncha bunday bazada eksportni yoqmang.
- Ortga qaytishda navbatni to‘xtating va yangi yozuvlarni saqlab oling. Oldingi API, agent va bazani bitta tekshirilgan zaxiradan tiklang. Windows CS2, HLAE, GPU, telefon aylanishi va galereya ruxsatlari, staging va jonli provayderlar alohida tekshiriladi.

## 2026-12-16 · §11.1 · Render serveri bilan oxirgi aloqa

- [PR #1](https://github.com/ikromovvv/demo/pull/1) tekshiruvlarining beshalasi ham GitHub Actions’da o‘tdi. Docker ishlatilmadi. Integratsiya main’ga 57600a6 sifatida qo‘shildi.
- Operator uchun `demolens_render_operator_last_seen_seconds` qo‘shildi. O‘yinchining shaxsiy agenti umumiy ko‘rsatkichni yangilaydi. Operator ko‘rsatkichi server ish so‘raganda yoki aktiv topshiriqni uzaytirganda yangilanadi. Kuzatuv bo‘lmasa qiymat −1.
- Lokal SQLite tanlangan 41 testdan 40 tasi o‘tdi, bittasi PostgreSQL talab qiladi. Keshga yozish xatosi simulyatsiya qilinganda ham agent topshiriqni oldi va muddatini uzaytirdi. Django check va migratsiya tekshiruvi o‘tdi.
- [Staging sinovi](GPU_WORKER_RUNBOOK.md#verify-operator-activity) uchun umumiy Redis, haqiqiy operator va o‘yinchi qurilmasi kerak. Ogohlantirish chegarasi o‘lchovdan keyin belgilanadi. Navbatchiga yetkazish sinovi ochiq. Ortga qaytishda yangi ko‘rsatkichga bog‘liq qoidalarni olib tashlab, oldingi API versiyasini tiklang.

## Hozirgi dalillar

- Lokal Compose portlari faqat 127.0.0.1 ga bog‘landi. Ishlayotgan serverlar o‘zgartirilmadi.
- CI konfiguratsiyasiga mobil typecheck va testlar, ikkala SDK hamda render-agent testlari qo‘shildi. Render-agent disk testi 19 va 20 GB chegaralarini simulyatsiya qiladi.
- Lokal tekshiruvlar — Django 326 (SQLite va PostgreSQL 15 + Redis 7 da alohida, Celery eager), mobil 6 va typecheck, parser 22, render-agent 20, Python va JS SDK 4 tadan. Web typecheck va Next production build o‘tdi. Django migration o‘zgarishi yo‘q.
- Django deploy tekshiruvida W005 va W021 ochiq. Subdomenlar HTTPS va preload bo‘yicha qarorni domen egasi bilan tekshirish kerak.
- GitHub Actions (PostgreSQL 16), real Celery worker, staging, Windows GPU, telefon va pullik provayder natijalarini alohida qayd qilish kerak.

## 1. Birinchi sprint — ma’lumot va ishonchlilik

Har satr alohida PR. P0-1 va P0-2 mustaqil boshlanadi. P0-3 parser o‘zgarishlarini P0-2 dan keyin oladi.

| ID va TZ | Kod va vazifa | Qabul sinovi |
|---|---|---|
| P0-1 · §§5,10 | apps/mobile/src/logic.ts, screens/Login.tsx va API klientida release uchun HTTPS, dev uchun aniq lokal istisno. Web buildda API manzilini tekshirish. | Release HTTP orqali login yoki saqlangan tokenni yubormaydi. HTTPS login ishlaydi. Web localhost bilan prodga chiqmaydi. |
| P0-2 · §5.2 | matches/tasks.py da PARSING holatini qayta olish muddatini belgilash. Vaqtinchalik xatolarga chegaralangan retry va backoff, eski worker natijasini rad etish. | PostgreSQL va Redis bilan worker uzilishi, ikki marta yetkazish va eskirgan urinishni sinash. Bitta natija va xabar, doimiy xatoda aniq FAILED. |
| P0-3 · §§9–10 | matches/tasks.py lokal file.path ga bog‘langan. Obyekt omboridan vaqtincha yuklash, hash tekshirish, tozalash. accounts/privacy.py uchun saqlanadigan o‘chirish navbati. | MinIO bilan upload, parse, yopiq video Range, retention va delete. Ombor uzilib qaytsa o‘chirish takrorlanadi, umumiy demo saqlanadi. |
| P0-4 · §§1,5 | Web dashboard/page.tsx va lib/data.ts da API xatosi, bo‘sh ro‘yxat, is_me yo‘qligi va durangni ajratish. Mobil upload.tsx da barcha yakuniy holatlar va timeout. | 500 xatosida qayta urinish chiqadi. Boshqa o‘yinchi statistikasi foydalanuvchiga yozilmaydi. Durang, unavailable va needs_attention alohida ko‘rinadi. |

## 2. Staging va yopiq beta

1. **Platforma · §§9–12.** Hosting va domenni tanlash. API, web, Celery worker va scheduler uchun versiyalangan build, xususiy PostgreSQL/Redis, S3, HTTPS, sirlarni boshqarish, DJANGO_DEBUG=0. CD orqali stagingga chiqarish. Readiness, migratsiya va oldingi versiyaga qaytishni tekshirish.
2. **Operatsiyalar · §11.** Navbat yoshi, parse xatolari, 5xx, disk va backup uchun monitoring. Sinov alertini navbatchiga yetkazish. DB va fayllarni yangi muhitga tiklash, vaqt va yo‘qotishlarni o‘lchash, RTO/RPO ni kelishish. Incident va rollback yo‘riqnomasini sinash.
3. **Sifat · §§5,8,13.** Ruxsatli real demolar bilan parser regressiyasi, K/D/A tafovutlari, team flash va highlight precision/recall. Web E2E, maxfiylik, accessibility, iOS/Android qurilmalarida login → upload → replay → video. Windowsda o‘rnatish, avto-start va yangilanishda navbat saqlanishi.
4. **Beta.** Huquqiy tekshiruv va ma’lumot saqlash qoidalaridan keyin 20–50 o‘yinchi bilan yopiq sinov. Xatolar, xarajat va kechikishlarni yozish. KPI chegaralarini o‘lchovdan chiqarish.

## 3. To‘liq mahsulot qamrovi

| TZ §14 | Hozir bor | Qolgan ish va yakuniy dalil |
|---|---|---|
| 0–2 | Auth, qo‘lda import, qurilma bog‘lash, integrity, bildirishnomalar, Windows ZIP | Steam/Premier va FACEIT Downloads ruxsatlari, avtomatik aniqlash, real demo etaloni, Rust/Tauri desktop, imzolangan installer va avtomatik yangilash. Haqiqiy import, email, Telegram va push sinovlari. |
| 3–4 | Dashboard, jamoa taqqoslash, feed, bloklash, web va mobil jonli yangilanish, 2D replay, 3D prototip, ko‘p matchli montaj, HUD | §6.6 bo‘yicha 8 til va inglizcha standart, radar huquqlari, 3D geometriya, GPU sig‘imi, 4K narxi va imkoniyati, maxsus grafikalar. Haqiqiy MP4 sifati va narxini o‘lchash. |
| 5 | Qoidalar, Anthropic va OpenAI-mos gateway, oqimli chat, raund tahlili va mashq progressi | Real API, mustaqil etalon, tillar bo‘yicha aniqlik, xarajat va maxfiylik tekshiruvlari. Sonning aynan qaysi ko‘rsatkichga tegishli ekanini tekshirish. |
| 6 | Expo, mobil push, social login, heatmap, jamoaviy turnirlar, OAuth boshqaruvi, yordam fayllari, SDK va webhooklar | Mobil agentlarni haqiqiy telefonda boshqarish, OAuth va push provayderlari. Store buildlari, yangi adapterlar va SDK paketlari toza muhitda sinaladi. |
| 7 | Free/Pro, parallel demo importi kvotalari, promo, eksport | Replay va MP4 hajmlarini alohida hisoblash. Provayder, narx, Team, trial, kreditlar, reklama va mintaqalar. Sandboxda checkout, qayta kelgan webhook, refund, bekor qilish va hisob-faktura tekshiriladi. |

## 4. Reliz qarori

- Egasi bilan §16 dagi hosting va GPU budjeti, saqlash muddati, provayderlar, tariflar, litsenziya va tashqi akkauntlarni kelishish. Ruxsati olinmagan integratsiyalar yopiq qoladi.
- Har PR uchun [agent tartibi](../AGENTS.md), test loglari, mustaqil review, monitoring, staging dalili va qaytarish rejasi. Ma’lumot o‘zgargan bo‘lsa forward-fix yoki tekshirilgan restore.
- §13.2 bo‘yicha kritik testlar, xavfsizlik auditi va pentest, yuklama, restore, alert, incident rejasi va rollback tasdiqlanadi. Blocker/critical nuqsonlar nol bo‘lishi kerak.
- Versiya va release notes bilan canary. KPI buzilsa tarqatishni to‘xtatish va tekshirilgan versiyaga qaytish. To‘liq qamrov bo‘yicha ochiq ishlar yopilgach full platform relizini alohida tasdiqlash.

## 2026-12-16 — birinchi sprint natijalari

- P0-1 va P0-4 kodga kirdi. Release HTTPS, web same-origin, login va saqlangan token, yuklash holatlari, haqiqiy o‘yinchi, durang va xatodan qaytish tekshirildi. Expo web sinovida test serveri ishlatildi.
- P0-2 da DB orqali urinish boshqaruvi, 16 daqiqali lease, 30 va 120 soniyadan so‘ng qayta urinish, 30 soniyalik Beat tiklashi bor. Real PostgreSQL 15 + Redis 7 + Celery bilan worker uzilishi tekshirildi. Test parser natijasi sun’iy, lease muddati testda tezlashtirildi.
- P0-3 da private S3, lokal vaqtinchalik parser fayli, SHA-256, imzolangan klip havolalari va DB’da o‘chirish navbati bor. Izolyatsiyalangan MinIO sinovida upload, test parser, 206 Range, imzosiz 403 va o‘chirish o‘tdi. R2/B2, real retention va avariyadan keyingi to‘liq restore ochiq.
- [Uy PC profili](HOME_PC.md) bilan API, web, PostgreSQL 16, Redis 7, worker va Beat ishga tushdi. Lokal HTTP smoke testi o‘tdi. Bu ommaviy hosting sinovi o‘rnini bosmaydi.
- Web va mobil Super montaj bir matchdan 6 ta eng yaxshi raundni taklif qiladi, qo‘lda 12 tagacha tanlanadi. Web’da 2D ko‘rib chiqish uchun positions kerak. Hype 9:16, Puls, Kino, Klassik, HUD, original ritm, kamera silkinishi va stop-kadr bor. FFmpeg sinovi sun’iy kadrlar va CPU bilan bajarildi. Bir xil parallel so‘rov, kredit qaytarish, eski agentlar va shaxsiy klip ruxsatlari tekshirildi.
- Sinovlar ketma-ket turli commitlarda bajarildi. PostgreSQL 16 + Redis 7 bilan 344 testdan 343 tasi o‘tdi, 1 ta MinIO testi alohida o‘tdi. Render agent 29, web 8, mobil 14. Yakuniy holat uchun GitHub Actions natijasini ham tekshiring.

### Navbat

1. Windowsda real o‘yin yozuvi bilan HLAE/NVENC, 60/120 FPS, kadr markazi, HUD va audio vaqtini tekshirish. Haqiqiy telefonda video va upload. Disk, CPU va GPU xarajatlarini o‘lchash.
2. Bir nechta matchdan montajni Windows GPU’da sinash. Litsenziyasi ruxsat etilgan audio va maxsus shablonlar. Avtomatik tanlov bitta match ichida, bir nechta match uchun qo‘lda tanlash ishlaydi.
3. §11 bo‘yicha izolyatsiyalangan backup/restore mashqi, alertlar va rollback. §13 bo‘yicha E2E, accessibility va yuklama sinovlari. Keyin yuqoridagi staging, beta va to‘liq qamrov ro‘yxati. Har bir vazifa faqat o‘z dalillari bilan yopiladi.

### 2026-12-16 · Web va Windows lokal profil · §§6, 12–13

- [CSDEMO](https://csdemo.uz/) va [NOSCOPE](https://noscope.gg/) ochiq sahifalaridagi natijani oldindan ko‘rsatish va namunaga tez kirish g‘oyalari asosida o‘z grafikamiz va anonim demo ishlatildi. Bosh sahifadan tahlil yoki montaj namunasiga o‘tiladi. 16 raundning har birida vaqtni surish, 4× ijro, kill va HS voqealari, raund oxirida hisob yangilanishi bor. Bu voqealar vaqt chizig‘i, videoyozuv emas.
- Dashboard’da kirish, bo‘sh tarix va o‘yinchi aniqlanmagan holatlar ajratildi. Qidiruv aniq foydalanuvchi nomi bilan ishlaydi. Mobil menyuda do‘stlar, jamoa, murabbiy va turnirlar bor. Chrome’da 320–1440 px oralig‘idagi ekranlarda UZ/EN, raund tanlash, ijro, Escape bilan fokus qaytishi, “+” belgili profil manzili, mobil studiya va TikTok/Reels → Hype 9:16 sinandi.
- [Uy PC](HOME_PC.md) uchun Python 3.12, SQLite, lokal fayllar, sinxron Celery va Next dev. macOS’da avvaldan o‘rnatilgan venv bilan migratsiya, API va web ishga tushishi, ikkala ready manzili, to‘xtatish va qayta ishga tushirish tekshirildi. Review’da topilgan ikki muammo tuzatildi. Yuklash bevosita Django’ga boradi (CORS, 11 MiB sun’iy fayl, 31 s sun’iy parser kechikishi, 201 va mos SHA-256). Lokal kalit saqlanadi, ikki alohida Python jarayonida TOTP shifrlash va ochish o‘tdi. To‘liq 2FA login hali sinalmagan.
- Lokal natija — npm ci, TypeScript, web 14/14, Next production build (28/28 statik sahifa), launcher 5/5. Mustaqil review tuzatishlardan keyin lokal sinov uchun ma’qulladi. Django check va migratsiya tekshiruvi o‘tdi. SQLite’da 342 test o‘tdi, 2 tasi o‘tkazib yuborildi. Test to‘plamida AI sozlamasi odatiy holatda, haqiqiy provayder kalitlari yo‘q. Uy profilida AI o‘chiq, AI yoqilishini kutadigan testlar bu rejimda o‘tmaydi.
- CI uchun PostgreSQL va Redis konteynerlari kerak. Shu pushda CI o‘tkazib yuboriladi. Staging, tashqi provayderlar, Windows’da noldan o‘rnatish, real demo, HLAE/NVENC, yuklama va §13.2 release mezonlari tasdiqlanmagan. Email akkauntida namuna ishlaydi, haqiqiy avtomontaj uchun matchdagi o‘yinchi akkauntga bog‘langan bo‘lishi kerak.
- Video kartalari va 4:3 bo‘yicha integratsiya natijalari yuqorida.

### 2026-12-16 · 4:3 va bir nechta matchdan Super montaj · §§5.7, 10, 12–13

- origin/main dagi 6ea3a8f, 48a6fe6 va 5747f0d birlashtirildi. Web, mobil, API va render agentda 4:3 qo‘shildi. Hype 9:16 qoladi. Mobil video kartalari, yangi belgi, format bo‘yicha nusxalar va yopiq posterlar saqlandi. Eski videolar va masofaviy omborda poster bo‘lmasligi mumkin.
- [Sinov tartibi](HOME_PC.md). Web va mobil 2–12 ta egasiga tegishli match, jami 12 tagacha raund, bitta bog‘langan o‘yinchi bilan ishlaydi. Bitta montaj narxi avvalgi tarif bo‘yicha. Birinchi match eksport egasi. API davomiylik va narxni qayta hisoblaydi, imzolangan tasdiq 15 daqiqa amal qiladi. Agent manbalarni tekshiradi va har birini o‘z vaqt shkalasi va HUD’i bilan yozadi. Natija bitta MP4. Saqlash muddati hisoblanganda navbatdagi barcha manbalar himoyalanadi.
- Lokal macOS — PostgreSQL 18 va Redis bilan 350/351, SQLite bilan 349/351 test o‘tdi. Qolgan testlar o‘tkazib yuborilgan. Redis unix manzilini Celery transporti tanimadi, alohida loopback portda to‘liq qayta sinov o‘tdi. Django check, migratsiya tekshiruvi, render-agent 32/32, web 17/17, mobile 19/19, ikkala TypeScript tekshiruvi va Next build o‘tdi. Mustaqil review’dan so‘ng mobil nusxalar, noma’lum natija, narx va vaqt, poster yaratish va o‘chirish poygasi tuzatildi. Qayta review ma’qulladi.
- Brauzer → lokal API → render agent → Chrome sinovi. Ikki sun’iy demo, ikkala matchdan R1, 4:3, 1080p, 60 FPS. Tasdiqdan oldin 16,25 s. Agent haqiqiy HTTP orqali ikkala manbani oldi va birlashtirdi. O‘yin tasviri o‘rniga sun’iy kadr va audio, NVENC o‘rniga libx264 ishlatildi. FFprobe H.264 1440×1080 16,267 s va AAC 16,266 s ko‘rsatdi. Chrome yangilangan imzoli URL orqali videoni ochdi. Haqiqiy HLAE, Windows GPU va jismoniy telefon tekshirilmagan.
- Rollout — avval 0015_clip_sources migratsiyasi va barcha API nusxalari, keyin agent va mijozlar. Eski agentlar yangi topshiriqlarni olmaydi. Rollback oldidan yangi buyurtmalarni to‘xtatish va navbatni tugatish yoki kreditni qaytarish kerak. Manbalar saqlangan ustunni o‘chirmang. 300 MiB limit, bir nechta o‘yin seansi narxi va har match boshidan boshlanadigan ritmni real muhitda baholang.
- Docker ishlatilmadi. Shu push uchun konteynerli CI o‘tkazib yuborildi. Staging va live-provider sinovlari bajarilmadi. npm audit web’da 2 ta, mobil ilovada 7 ta ogohlantirish qaytardi. Keyingi ish — bog‘liqliklar, backup/restore, yuklama, monitoring va §13.2.

### 2026-12-16 · Web bog‘liqliklari va mahalliy yuklama

- Next uchun PostCSS 8.5.34 belgilandi. Tailwind ham shu versiyada. Toza npm ci, npm ls postcss, web typecheck, 17/17 test, production build va mustaqil review o‘tdi. npm audit web uchun 0 ta ogohlantirish qaytardi.
- Production build lokal Chrome’da 1280 px va 360 px ekranlarda tekshirildi. Lokal Next serveriga 8 parallel oqim bilan /, /dashboard va /matches/sample bo‘yicha jami 240 ta HTML so‘rovi berildi. Isitilgan serverda 240/240 HTTP 200, median 17,2 ms, p95 34,3 ms, p99 83,9 ms. API, aktiv sessiya, tarmoq, parser va GPU yuklamasi bundan tashqarida. Reliz chegaralari hali belgilanmagan.
- Mobil npm audit 7 ta moderate ogohlantirish ko‘rsatdi. Expo fingerprint uchun minimatch 10.x va react-native-svg → css-select uchun css-what 6.x diapazonida mos tuzatish topilmadi. Major versiyalarni majburan almashtirishdan oldin Metro, SVG va haqiqiy qurilma sinovlari kerak.
- Staging, live va konteynerli CI ishga tushirilmadi. Rollback uchun avvalgi tekshirilgan web build va unga mos dependency lock saqlanadi.

### 2026-12-16 · PostgreSQL va media fayllarini tiklash mashqi · §11.2

- macOS/Linux’da PostgreSQL 18 server va klient dasturlari, API virtual muhiti kerak. Repo ildizida `services/core-api/.venv/bin/python scripts/restore_drill.py --pg-bin /Library/PostgreSQL/18/bin` buyrug‘ini ishlating. Linux’da katalogni o‘zgartiring. Skript yangi vaqtinchalik klaster va faqat mahalliy Unix socket ishlatadi. Mavjud bazaga ulanmaydi. Lokal profil va mashqda .env o‘qilmaydi.
- Migratsiyalardan so‘ng sun’iy foydalanuvchi, demo, match va klip yaratildi. pg_dump arxivi va media fayllari SHA-256 orqali tekshirildi. Xuddi shu klasterda yangi bazaga pg_restore qilindi. Django orqali bog‘lanishlar, saqlangan baytlar, imzolangan 206 Range va ruxsatsiz 404 tasdiqlandi. Ikki lokal sinovda zaxira olish 0,06–0,07 s, tiklash 0,17–0,20 s bo‘ldi. Kichik sun’iy namuna production RPO yoki RTO uchun asos bo‘la olmaydi.
- Xatoda faqat vaqtinchalik klaster to‘xtatiladi. To‘xtatish muvaffaqiyatsiz bo‘lsa, ko‘rsatilgan katalogni saqlang va jarayonni tekshiring. Ushbu skript live bazani zaxiralash uchun mo‘ljallanmagan. WAL/PITR, tashqi shifrlangan zaxira, S3 versiyalari, boshqa hostga tiklash, failover, monitoring, navbatchi javobi va staging sinovlari ochiq. CI va tashqi xizmatlar ishlatilmadi.
- Ishchi branchga 5747f0d gacha bo‘lgan main olindi. Keyin main’da f57c07c (4:3 tasvirni 16:9 gacha kengaytirish) va 447a6ac (qo‘shimcha POV va qayta yozish) paydo bo‘ldi. Keyingi alohida integratsiyada haqiqiy 4:3 eksportni saqlash, kengaytirishni alohida variant sifatida baholash, eski agent bilan moslik va to‘lovni qayta tekshirish kerak.
- Mustaqil review’da topilgan bo‘sh xato matni tuzatildi. SIGTERM bilan to‘xtatilganda jarayon 1 kodi va “interrupted” xabari bilan yakunlandi, vaqtinchalik katalog olib tashlandi. Native va restore testlari 12/12, .env o‘qilmasdan Django SQLite 349/351, ikkita test o‘tkazib yuborildi. Django check va makemigrations --check --dry-run o‘tdi.

### 2026-12-16 · [Tanlangan 25 band](SELECTED_WORK.md) · mobil replay, parser va kichik server sinovlari

- Lokal mobil typecheck va 29 test, Android va iOS Hermes hamda web eksportlari o‘tdi. Expo fingerprint va SVG selector uchun bog‘liqliklar aniq versiyaga biriktirildi. Toza npm ci va audit 7 ta moderate ogohlantirishdan 0 ga tushdi. Radar tasviri uchun ruxsatli manba va telefon kerak.
- Parser 0.1.1, rules-v2, 29 test. Hozirgi workspace’da inson tekshirgan etalon va haqiqiy demo topilmadi. Real precision, recall va team flash aniqligi ochiq. Yangi API kelishidan oldin null qiymatlarni tushunadigan web va mobil mijozlarni yangilang. Oldingi statistikalar qayta tahlil qilinmaguncha saqlanadi.
- [Go opscheck](../tools/opscheck/README.md) bilan lokal Django runserver, PostgreSQL 18 va Redis readiness so‘rovlari tekshirildi. Har bir profilda 120 so‘rov, jami 360 so‘rovda 0 xato. 1, 4 va 8 parallel so‘rovda p95 mos ravishda 2.46, 14.59 va 24.04 ms. Har profildan so‘ng API jarayoni RSS 90 256, 90 608 va 91 712 KiB. Bu raqamlar lokal tekshiruvga tegishli. Operator kuzatilmaganda tekshiruv xato kodi bilan chiqdi. Go race testi o‘tdi.
- Alohida PostgreSQL 18.1 klasterida sintetik baza va yopiq fayllar tiklandi, Range va ruxsat tekshiruvi bilan jami 7.20 s. CI ga PostgreSQL 16 tiklash sinovi qo‘shildi. CI natijasi PR’da. Haqiqiy zaxira, staging, jonli ogohlantirish va yuklama mezonlari ochiq.
- Rollback uchun oldingi mijoz, parser va API versiyalarini mos holda tiklang. Yangi heatmap keshining muddati 120 soniya. Tekshiruv jadvalini o‘chirib, oldingi lockfile bilan buildni tiklash mumkin.

### 2026-12-16 · Go heatmap, OAuth va mobil integratsiyalar

- [PR #3](https://github.com/ikromovvv/demo/pull/3) barcha CI tekshiruvlaridan o‘tdi, main f1d0e34. Shu jumladan PostgreSQL 16 va yopiq media tiklash mashqi.
- Lokal PostgreSQL 18 va Redis bilan bir xil sintetik pozitsiyalar uchun 12 tadan so‘rov medianasi quyida. [Go yordamchisi](../services/heatmap-go/README.md) 2 MiB dan boshlab ixtiyoriy. Standart holatda Python va kesh ishlaydi. Kichik serverdagi real RAM va CPU chegaralari alohida o‘lchanadi.

| Pozitsiya soni | Avvalgi API | Python | Go | Kesh |
|---|---|---|---|---|
| 57 600 | 280.02 ms | 129.40 ms | 145.24 ms | 15.41 ms |
| 144 000 | 708.52 ms | 365.29 ms | 303.37 ms | 13.00 ms |

- Lokal Go va Python natijalari 12 ta filtr holatida teng. Buzilgan javob va ishga tushmagan yordamchida Python qayta hisoblaydi. Orqaga qaytish uchun HEATMAP_GO_BINARY qiymatini olib tashlab API’ni qayta ishga tushiring.
- Mobil FACEIT import va Telegram ulanishi uchun mahalliy API testlari 15/15. Mobil ilova faqat sozlangan botning bir martalik havolasini ochadi. Uchinchi tomon xizmatlari, telefon va bildirishnoma yetkazilishi alohida tekshiriladi.
- OAuth va API kalitlari uchun 39 lokal test, web typecheck, 22 test va production build o‘tdi. PostgreSQL’da bir vaqtda sirni yangilash va token olish bo‘yicha 10 sinovda eski tokenlar bekor qilindi. 0023 migratsiyasidan keyin barcha eski API jarayonlarini almashtirib, keyin moderatsiya va rotatsiyani ishlating. Bekor qilingan ruxsatlar avtomatik tiklanmaydi. Rollbackda bloklangan ilovalarga kirishni yopiq saqlang.

### 2026-12-16 · Akkaunt, yordam, demo holati va AI

- [PR #4](https://github.com/ikromovvv/demo/pull/4) va main e8248e7 uchun beshta CI tekshiruvi o‘tdi. Quyidagi yangi ishlar uchun CI alohida hisoblanadi.
- API va support.0002 migratsiyasini web va mobil ilovalardan oldin chiqaring. Har xabarga 3 tagacha 2 MiB fayl, ochiq yozishmalar va ichki qaydlar uchun alohida 12 MiB, yuklovchiga 24 MiB chegara bor. PostgreSQL zaxiralariga ham shu fayllar kiradi. Rollbackda avval mijozlarni qaytaring, fayllar saqlanadigan jadvalni qoldiring.
- Demo uchun 50 tagacha ID bitta so‘rovda tekshiriladi. Yashirin sahifada so‘rovlar to‘xtaydi. WebSocket hali ochiq. Akkauntdan o‘chirilgan ma’lumot va bekor qilingan kalitlar rollbackda tiklanmaydi.
- [AI sozlamalari](../services/core-api/aigw/README.md) operator tanloviga bog‘liq. Jonli provayder, staging, qurilma va Windows GPU sinovlari o‘tkazilmadi.
- Lokal typecheck va testlar web 29/29, mobil 41/41, akkaunt va demo holati 61/61, yordam 10/10, AI 34/34. Expo 58 multipart sinovida fayl nomi, turi va baytlari saqlandi. Kechikkan tiket javobi boshqa tiketdagi biriktirmani o‘zgartirmasligi tekshirildi. Fayl turi va hajmi tekshiriladi, antivirus skaneri yo‘q. Jonli sinovdan oldin saqlash muddati va fayllarni xavfsiz ochish tartibini belgilang.

### 2026-12-16 · Ijtimoiy kirishda ikki bosqichli tekshiruv

- [PR #5](https://github.com/ikromovvv/demo/pull/5) uchun beshta CI tekshiruvi o‘tdi, main bfac71b. Lokal PostgreSQL 18 va Redis bilan 389 testdan 388 tasi o‘tdi, 1 tasi o‘tkazib yuborildi. Bu sinov davomida AI tekshiruvlari kengaytirildi, yangilangan AI to‘plami alohida 34/34 o‘tdi. Next.js build hamda Expo Android, iOS va web eksportlari o‘tdi.
- Webdagi kod kiritish oynasini API bilan birga yoki undan oldin chiqaring. Eski web mijozida ikki bosqichli kirish uchun qayta urinish kerak bo‘ladi. Rollback paytida yangi sessiya ochishdan avval 2FA va bir martalik kod tekshiruvini saqlang. Zarur bo‘lsa tashqi provayder orqali kirishni vaqtincha yoping.
- Mobil brauzer oqimi, jonli provayderlar va staging sinovi ochiq. Ilova yaratgan tasdiqlash qiymatiga bog‘langan kod va oldindan belgilangan qaytish manzilini tekshirish keyingi ish.
- PostgreSQL 18 va Redis bilan 48/48 test o‘tdi. Ikki yo‘l orqali bir vaqtda kelgan kod faqat bitta sessiya ochdi va bitta tiklash kodini ishlatdi. Web typecheck va 35/35 test o‘tdi. Muddati tugagan kod, noto‘g‘ri tasdiqlash, buzilgan javob va brauzerda saqlash xatosi tekshirildi.

### 2026-12-16 · Do‘stlar lentasi va bloklash

- Lenta do‘stning o‘zi yuklagan va Steam ID orqali qatnashgani aniqlangan o‘yinlardan vaqti ma’lum bo‘lganlarini yuklash tartibida ko‘rsatadi. Har sahifada do‘stlik, ikkala tomon bloklari va profil hamda o‘yinlar uchun ruxsatlar qayta tekshiriladi. 20 qator va keyingi sahifa belgisi bitta SQL so‘rovida olinadi. Match havolasi, Steam ID, o‘yinchi statistikasi va demo berilmaydi.
- Bloklash do‘stlik, so‘rovlar va ikki tomon orasidagi bevosita jamoa takliflarini bekor qiladi. Blok olib tashlansa ham ular avtomatik tiklanmaydi. Mavjud jamoa a’zoligi saqlanadi. Ommaviy profil tizimga kirmaganlarga ham ko‘rinadi. Eksportga faqat foydalanuvchining o‘z bloklari kiradi.
- Lokal PostgreSQL 18 bilan bir do‘stning 60 sintetik o‘yini, har birida 2500 hodisa, 21 qator natijasi tengligi tekshirildi. Alohida Python jarayonlarida bir qizdirishdan so‘ng 40 tadan ketma-ket ORM o‘qish natijalari quyida. CPU va maksimal RSS faqat Python jarayoniga tegishli. Bu HTTP yoki kichik serverdagi yuklama sinovi o‘rnini bosmaydi.

| Tanlov | CPU ms/so‘rov | Maksimal RSS MiB | p95 ms | So‘rov/s |
|---|---|---|---|---|
| To‘liq bog‘liq modellar bilan solishtirish | 26.58 | 267.4 | 60.01 | 21.74 |
| Lentaga kerakli 5 ustun | 2.70 | 72.9 | 10.25 | 119.96 |

- Avval accounts.0024 migratsiyasi va barcha API jarayonlari, so‘ng mijozlar yangilanadi. Eski API jarayonlariga trafik qolmasin. Rollbackda lentani yoping, bloklar jadvali va ruxsat tekshiruvlarini saqlang. Stagingda ikki akkaunt bilan bloklash, sahifalash, ruxsatni qaytarish va telefonda ilovani qayta ochishni sinang.
- [PR #6](https://github.com/ikromovvv/demo/pull/6) hamda main 4c4f9bb uchun CI muvaffaqiyatli yakunlandi. Ushbu yangi o‘zgarishlar uchun lokal PostgreSQL 18 va Redis bilan 83/83 test, Django check va migratsiya tekshiruvi, web 40/40, mobil 45/45, ikkala typecheck, Next.js build va Android, iOS, web Expo eksportlari o‘tdi. Bildirishnoma jo‘natish tranzaksiyadan keyin boshlanadi. Oldin yuborilgan xabar va muddati tugamagan imzolangan media havolasi bloklash bilan qaytarib olinmaydi.

### 2026-12-16 · Jamoa va o‘yinchilarni taqqoslash

- [PR #7](https://github.com/ikromovvv/demo/pull/7) va main d92ba38 uchun CI o‘tdi. Bu bo‘limdagi yangi taqqoslash funksiyasi alohida tekshiriladi.
- Jamoa egasi yoki murabbiy bir jamoaning ikki o‘yinchisini yoki o‘zi boshqaradigan ikki jamoani solishtirishi mumkin. Har ikki tomon uchun bitta UTC vaqt oralig‘i qo‘llanadi. 7, 30 va 90 kunlik davrlar mavjud. Match va o‘yinchi qatorlarida hltv_1_0 formulasi talab qilinadi. O‘yin vaqti noma’lum bo‘lsa, import sanasi bilan almashtirilmaydi.
- Jamoa natijasi hozirgi tarkibdagi ruxsat bergan faol o‘yinchilarning o‘zlari yuklagan, bog‘langan Steam ID orqali tasdiqlangan o‘yinlaridan hisoblanadi. Murabbiylar va ikki tomonlama bloklangan juftliklar chiqariladi. Jamoa sifatida birga o‘ynaganlik shart emas. O‘yin va o‘yinchilar takrorsiz sanaladi. Rating va KAST mavjud o‘yinchi-match qiymatlari bo‘yicha o‘rtachadir. K/D, ADR va HS foizi yig‘indilar nisbatidan olinadi. Maxraj nol bo‘lsa qiymat ko‘rsatilmaydi.
- Murabbiy paneli uchun avvalgi va yangi hisobni PostgreSQL 18 da bir xil 10 o‘yinchi, har biriga 12 ta sintetik o‘yin, o‘yinda 500 ta hodisa bilan tekshirdik. Har o‘yinchining barcha o‘yinlari, oxirgi beshtasi, oldingi beshtasi va umumiy natijalar teng chiqdi. Alohida Python jarayonlarida bir qizdirishdan so‘ng 40 tadan ketma-ket hisoblash o‘lchandi. CPU va maksimal RSS Python jarayoniga tegishli. HTTP, qurilma va ishlab turgan kichik serverdagi ko‘rsatkichlar alohida o‘lchanadi.

| Murabbiy paneli hisobi | CPU ms/hisob | Maksimal RSS MiB | p95 ms | Hisob/s |
|---|---|---|---|---|
| Har o‘yinchi bo‘yicha to‘liq matchlar | 41.91 | 88.1 | 98.37 | 11.55 |
| Bitta so‘rovda kerakli ustunlar | 1.49 | 73.4 | 3.44 | 354.75 |

- Migratsiya talab qilinmaydi. Avval API, keyin web va mobil mijozlar yangilanadi. Rollbackda taqqoslash boshqaruvlarini va yangi marshrutni olib tashlang. Bloklar, ulashish roziligi va murabbiy roli tekshiruvlari saqlanishi kerak.
- Lokal PostgreSQL 18 va Redis bilan 36/36, web 45/45, mobil 53/53 test o‘tdi. Django check, migratsiya holati, ikkala TypeScript tekshiruvi, Next.js build va Expo Android, iOS hamda web eksportlari o‘tdi. Playwright lokal sinov ma’lumotlari bilan 360 va 1280 piksel kenglikda o‘yinchilar jadvalini ko‘rsatdi. Davr o‘zgartirilganda oldingi jadval yopildi. Haqiqiy telefon, serverdagi yuklama va stagingda rollarni almashtirish alohida qoladi.

### 2026-12-16 · 1:1 MP4 va Kvadrat shabloni

- [PR #8](https://github.com/ikromovvv/demo/pull/8) beshta CI tekshiruvidan o‘tdi va main 29c8224 ga qo‘shildi.
- Avval API va 0.4.0 agentni, so‘ng web va mobil mijozlarni yangilang. 1:1 uchun square_v1, Kvadrat shabloni uchun qo‘shimcha studio_v1 va bir nechta match uchun multi_match_v1 talab qilinadi. Mos agent yo‘q bo‘lsa ish navbatda qoladi. Orqaga qaytishda yangi kvadrat buyurtmalarni to‘xtating. Mos agentlar bilan navbatni tugating yoki bajarilmagan ishlar kreditlarini qaytaring. Eski API kvadrat ishni eski agentga berishi mumkin.
- Kvadrat shabloni 16:9 tasvirni ramka ichida saqlaydi, pastki chiziq lavha davomida siljiydi. Asl 4:3, cho‘zilgan 4:3 va Hype 9:16 avvalgidek ishlaydi. Kvadrat format uchun alohida ustama yo‘q. Bitta va bir nechta match uchun narx va takroriy buyurtma sinovlari qo‘shildi.
- Lokal PostgreSQL 18 va Redis bilan 49/49, agent 37/37, web 46/46 va mobil 56/56 test hamda ikkala TypeScript tekshiruvi o‘tdi. Lokal FFmpeg va libx264 bilan sintetik 60 FPS HUD, ritm va animatsiya sinovida 720², 1080², 1440² kadrlar, 1:1 SAR, ikkala chet va markazdagi kvadrat shakli saqlandi. Ikki xil lavha kerakli tartibda chiqdi. Video va audio har biri 2 soniya. Bu tekshiruv Windows yozuvi yoki GPU tezligini baholamaydi.
- [Uy kompyuteridagi qabul sinovi](HOME_PC.md) uchun Windows, CS2, HLAE va NVENC kerak. Staging, haqiqiy demo, 4K va foydalanuvchi saqlaydigan shablonlar ochiq.
- Next.js build, ikkala typecheck va Expo Android, iOS, web eksportlari o‘tdi. Web tarixidan ko‘p matchli versiyani ijro etish mumkin. Shu yerdan bevosita qayta tahrirlash hali ochiq.

### 2026-12-16 · Reyting tezligi va sahifalash

- [#8](https://github.com/ikromovvv/demo/pull/8) va [#9](https://github.com/ikromovvv/demo/pull/9) uchun main dagi beshtadan CI tekshiruvi o‘tdi (29c8224 va d90e855).
- Reyting har bir o‘yinchi uchun alohida tarix yuklash o‘rniga bitta so‘rovdan 256 qatorlab o‘qiydi. Faol bo‘lmagan profillar va ikkala yo‘nalishdagi bloklar chiqarib tashlanadi. Web va mobil ilovada o‘z o‘rniga o‘tish, xatodan so‘ng qayta urinish va eski API bilan mahalliy sahifalash ishlaydi.
- Lokal PostgreSQL 18 va Redis, autentifikatsiyalangan Django APIRequestFactory, HTTP qatlamisiz. 100 o‘yinchi, 100 ta umumiy demo, 1 000 statistika qatori, har birida 10 o‘yindan 7 tasi hisoblandi. d90e855 va yangi to‘liq JSON teng. 25 qatorli javobda foydalanuvchining 100-o‘rni saqlandi. Har variant uchun alohida Python jarayonida 5 ta qizdirish va 30 ta ketma-ket o‘lchov olindi. CPU va maksimal RSS faqat Python jarayoniga tegishli.

| Variant | SQL | Bayt | CPU ms/so‘rov | p50 ms | p95 ms | So‘rov/s | RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| d90e855 | 104 | 10627 | 218.24 | 283.46 | 1046.77 | 2.40 | 89.7 |
| Yangi to‘liq | 1 | 10627 | 8.05 | 23.46 | 25.34 | 44.24 | 83.7 |
| 25 qator | 1 | 2848 | 5.91 | 16.12 | 20.47 | 60.50 | 83.9 |

- Mashina yuklamasi o‘zgarib turdi. Dastlab 1 000 qatorlik paket bilan RSS 74.4 dan 84.1 MiB gacha oshgan. Xotira tejalishi tasdiqlanmadi. Har sahifa uchun barcha ko‘rinadigan statistika o‘qiladi va reyting saralanadi. Kichik serverda parallel yuklama, staging va haqiqiy qurilmada ekran o‘quvchi sinovi ochiq.
- Lokal API 41/41, web 52/52, mobil 63/63, Django va migratsiyalar tekshiruvi hamda ikkala typecheck o‘tdi. Web build dastlabki tahrirda o‘tdi. Yakuniy build CI orqali tekshiriladi.
- Migratsiya kerak emas. Avval API, keyin mijozlarni yangilang. Sahifalash ixtiyoriy, limit 1–100 va offset 0–1000000. Orqaga qaytishda avval mijozlarni qaytaring. API qaytarilsa ham profil maxfiyligi va faol bo‘lmagan hisoblar filtrini saqlang.

### 2026-12-16 · Shaxsiy montaj uslublari (21)

- [Reyting yangilanishi](https://github.com/ikromovvv/demo/pull/10) main dagi 1177749 commitiga qo‘shildi. [Beshta CI tekshiruvi](https://github.com/ikromovvv/demo/actions/runs/49859892193) o‘tdi.
- Web va mobil ilovada akkaunt va server bo‘yicha 5 tagacha uslub saqlash, qo‘llash va o‘chirish mumkin. Nom 1–24 belgidan iborat. Brauzerda localStorage, mobil qurilmada SecureStore ishlatiladi. Boshqa qurilmaga sinxronlash yo‘q. Umumiy qurilmada shablon nomiga shaxsiy ma’lumot kiritmang. Chiqishda uslublar saqlanib qoladi.
- Uslub shablon, format, HUD va effektlarni saqlaydi. Web sifat va FPS ni ham tiklaydi, shuning uchun kredit narxi o‘zgarishi mumkin. Uslub qo‘llanganda eski narx tasdig‘i bekor qilinadi. Raundlar, matchlar, ustuvorlik va raqib kamerasi joriy tanlovda qoladi. Shablon ma’lumotida token, buyurtma yoki narx tasdig‘i yo‘q.
- Saqlash va o‘chirish serverga so‘rov yubormaydi. Backend, parser va agent o‘zgarmadi. Versiyani qaytarish uchun mijozni oldingi versiyaga qaytaring. Saqlangan uslublar eski versiyada o‘qilmaydi. Migratsiya kerak emas.
- Staging va jismoniy qurilmada bir nechta akkaunt bilan qayta kirish, xotiraga ruxsat bo‘lmaganda xabar, ko‘p matchli montaj narxini yangilash va ekran o‘quvchi sinovlari ochiq. Maxsus logo, rang, intro/outro, 4K va Windows GPU sinovlari ham qolgan.
- Lokal web 57/57 va mobil 67/67 test, ikkala typecheck o‘tdi. Dastlabki Next.js build vaqtida pages-manifest.json topilmadi. Ketma-ket qayta ishga tushirilgan build va typecheck o‘tdi. Review vaqtida kechikkan profil javobi montaj oynasini qayta ochib, tanlovni tozalashi aniqlandi. Endi muharrir faqat sessiya o‘zgarganda yangilanadi. Regressiya testi va takroriy review o‘tdi.

### 2026-12-16 · Raund tahlili (18)

- [Shaxsiy shablonlar](https://github.com/ikromovvv/demo/pull/11) main dagi c97180b commitiga qo‘shildi. [Besh tekshiruv o‘tdi](https://github.com/ikromovvv/demo/actions/runs/49863554667).
- Foydalanuvchi o‘zi yuklagan va qatnashgan matchdagi raundni tanlaydi. Coach o‘yinchining qayd etilgan voqealari va tahlil savolini ko‘rsatadi. Vaqt muzlatish davri tugaganidan hisoblanadi. Tickrate noma’lum bo‘lsa faqat tick ko‘rsatiladi. Dalil kam bo‘lsa sabab yoki natija taxmin qilinmaydi. Savollar qoidalar asosida tanlanadi. Alohida AI izohi butun matchga tegishli.
- GET /matches/{id}/coach javobiga round_analysis qo‘shildi. Raundni almashtirish qo‘shimcha so‘rov yoki provayder chaqiruvini talab qilmaydi. PostgreSQL replay JSON maydonidan faqat utility qismini qaytaradi. Bu o‘zgarish bitta match sahifasiga tegishli.
- Lokal PostgreSQL 18 va Redis, Django APIRequestFactory, 24 raund, 24 voqea, 548 976 baytlik sintetik JSON. c97180b bilan avvalgi maydonlar teng, yangi 24 raund tekshirildi. Har variant alohida Python jarayonida 5 ta qizdirish va 30 ketma-ket chaqiruv bilan sinaldi. CPU va maksimal RSS faqat Python uchun.

| Variant | SQL | Javob bayt | CPU ms/so‘rov | p50 ms | p95 ms | So‘rov/s | RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| c97180b | 5 | 176 | 29.46 | 33.84 | 100.31 | 22.78 | 130.9 |
| Raund tahlili | 5 | 2313 | 10.37 | 15.86 | 23.43 | 59.44 | 83.4 |

- Lokal SQLite 49/49. PostgreSQL sinovida avval AI_ENABLED=0 sozlamasi provayder o‘rniga test javoblarini ishlatuvchi gateway sinovlariga to‘sqinlik qildi. Test rejimida AI_ENABLED=1 bilan 62/62, Django va migratsiya tekshiruvlari o‘tdi. Jonli provayder chaqirilmadi. Web 60/60, mobil 69/69 va ikkala typecheck o‘tdi.
- Avval API, keyin mijozlarni yangilang. Eski API bilan raund tanlovi yashiriladi. Migratsiya yo‘q, mijozlarni mustaqil qaytarish mumkin. Staging, haqiqiy demo etaloni, kichik serverda HTTP yuklamasi va qurilmada ekran o‘quvchi sinovi ochiq.

### 2026-12-16 · Mashq rejasini kuzatish (19)

- [Raund tahlili](https://github.com/ikromovvv/demo/pull/12) main dagi a7de122 commitiga qo‘shildi. [Besh tekshiruv o‘tdi](https://github.com/ikromovvv/demo/actions/runs/49866519024).
- Web va mobil ilova mashq holatini server tasdiqlaganidan keyin ko‘rsatadi. Bajarilgan mashqlar soni foydalanuvchi belgilagan holatni aks ettiradi. Bu belgidan mahorat oshgani haqida xulosa chiqarilmaydi. Belgi foydalanuvchi uni olib tashlaguncha saqlanadi. Rejaga qaytgan mashqning oldingi holati ham qaytadi.
- POST /coach/progress faqat tizimdagi yetti mashq turidan biri va mantiqiy qiymat qabul qiladi. Qayta yuborish natijani takrorlamaydi. Yozish vaqtida matchlar qayta hisoblanmaydi. GET /coach joriy reja bo‘yicha belgilarni ko‘rsatadi. Akkaunt eksporti barcha saqlangan belgilar va vaqtlarni qamrab oladi. AI provayderiga belgilash tarixi yuborilmaydi.
- Lokal PostgreSQL 18 va Redis, Django APIRequestFactory, 20 ta sintetik match, har birida 24 raund va 548 976 baytlik replay JSON. a7de122 va yangi javobning avvalgi maydonlari teng. Har bir variant alohida Python jarayonida 5 ta qizdirish va 30 ketma-ket chaqiruv bilan tekshirildi. CPU va maksimal RSS faqat Python uchun.

| Variant | SQL | Javob bayt | CPU ms/so‘rov | p50 ms | p95 ms | So‘rov/s | RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| a7de122 | 61 | 223 | 475.78 | 588.59 | 1549.91 | 1.32 | 603.9 |
| Mashq holati bilan | 5 | 245 | 7.79 | 13.60 | 17.10 | 73.61 | 84.3 |

- Avvalgi o‘lchovda kompyuter yuklamasi yuqoriroq bo‘lib, p95 mos ravishda 5532.59 va 193.88 ms bo‘ldi. API endi barcha matchlarga tegishli raund va o‘yinchilarni guruhlab oladi, replay JSON ichidan faqat utility ma’lumotini oladi. Kichik serverdagi HTTP yuklamasi alohida tekshiriladi.
- Django va migratsiya tekshiruvlari, PostgreSQL 77/77, SQLite 62/62, web 63/63, mobil 72/72 va ikkala typecheck o‘tdi. Staging, real qurilmada ekran o‘quvchi va qurilmalararo tekshiruv ochiq. Jonli AI chaqiruvi bajarilmadi.
- Joriy etishda avval matches.0017 migratsiyasi, keyin barcha API jarayonlari, so‘ng mijozlar yangilanadi. Eski API bilan belgilash tugmasi yashiriladi. Saqlangan yozuvlar bo‘lsa orqaga qaytishda mijozlar va coach ko‘rinishlarini qaytaring. Jadval, Django modeli va akkaunt eksportini saqlang. Modelni olib tashlash akkaunt o‘chirilishiga to‘sqinlik qilishi mumkin.
- Vaqtinchalik PostgreSQL bazasida eski CareerCoachView va yangi model bilan sinov o‘tdi. Test akkauntining mashq belgisi eksportga kirdi va akkaunt bilan birga o‘chirildi.

### 2026-12-17 · Jamoaviy turnirlar va nizolar (13)

- [Mashq rejasi](https://github.com/ikromovvv/demo/pull/13) main dagi 36e394c commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/49871068694).
- Yakka tartibdagi turnirlar saqlanadi. Jamoa egasi turnirga bitta jamoa bilan yoziladi va kapitan sifatida hisob yuboradi. Turnir boshlanishida egalik qayta tekshiriladi. Tarqalgan jamoa ro‘yxatdan chiqariladi. O‘yinlar boshlangach, jamoaning ro‘yxatdan o‘tgan paytdagi nomi va kapitaniga tayaniladi. Tarkib avtomatik tekshirilmaydi.
- Hisob A va B tartibida, 0 dan 99 gacha, durangsiz kiritiladi. Ikkala tomon bir xil hisob yuborsa g‘olib aniqlanadi. Farq bo‘lsa ikkala hisob ko‘rsatiladi. Tashkilotchi yakuniy hisobni bevosita belgilashi mumkin. Hisob xabarlarini tozalash uchun alohida reports=1 ishlatiladi. Eskirgan sahifadan yuborilgan tozalash so‘rovi tasdiqlangan natijani bekor qilmaydi.
- Natijani qaytarishda boshqa uchrashuvlar hisobi saqlanadi. Keyingi uchrashuv xabarlari avval tozalanishi kerak. Chempion tuzatilganda ilova ichidagi eski bildirishnoma olib tashlanadi. Allaqachon yetkazilgan tashqi bildirishnomalarni qaytarib bo‘lmaydi.
- PostgreSQL 18 va Redis bilan 39/39, SQLite turnirlar 22/22, web 67/67 va mobil 76/76 test, ikkala typecheck, Django va migratsiya tekshiruvi o‘tdi. Dastlabki solishtirishda turnirlarning tartibi o‘zgargani aniqlandi. Yangi turnirni birinchi chiqarish tartibi tiklandi va regressiya testi qo‘shildi.
- Lokal Django APIRequestFactory orqali 60 ta turnir, har birida 8 ishtirokchi. Har variant uchun alohida Python jarayonida 5 ta qizdirish va 30 ketma-ket so‘rov. Yangi mode maydonidan tashqari javoblar 36e394c bilan teng. CPU va RSS faqat Python jarayoniga tegishli.

| Variant | SQL | Javob bayt | CPU ms/so‘rov | p50 ms | p95 ms | So‘rov/s | RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 36e394c | 61 | 9822 | 17.84 | 20.47 | 23.17 | 46.84 | 83.9 |
| Turnirlar ro‘yxati | 1 | 10662 | 6.08 | 6.69 | 7.80 | 131.29 | 84.0 |

- So‘rovlar soni qisqardi, xotira sarfi deyarli o‘zgarmadi. Kichik serverda HTTP yuklamasi, staging, real qurilma va jonli yetkazish sinovlari ochiq.
- Avval tournaments.0003_team_scores migratsiyasi va barcha API jarayonlari, so‘ng mijozlar yangilanadi. Eski API modes=1 ga oddiy ro‘yxat qaytarsa, jamoaviy turnir yaratish ko‘rinmaydi. Orqaga qaytishda yangi yozuvlarni saqlash uchun mos API va sxemani qoldiring. Eski API jamoa va nizolarni tekshirmaydi. Yangi turnirlarni eski API orqali boshqarmang.
- Next.js build o‘tdi. Chrome 360 px da sintetik API bilan faqat egasi bo‘lgan jamoani tanlash, 13–9 ga javoban 13–15 yuborish va tashkilotchi sifatida nizoni yopish tekshirildi. Sahifa gorizontal chegaradan chiqmadi.

### 2026-12-17 · Mobil push (2)

- [Jamoaviy turnirlar](https://github.com/ikromovvv/demo/pull/14) main dagi 7dea82a commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50002111706).
- [Mobil ilova qo‘llanmasi](../apps/mobile/README.md#mobile-push) bo‘yicha sozlamalardan push yoqiladi. Ilova tizim ruxsatini faqat foydalanuvchi so‘raganda oladi. Expo Go va brauzerda telefon push kanali ishlamaydi. Telegram, web push va email alohida kanallar.
- Bir akkauntga beshtagacha sessiya bog‘lanadi. Xabar turi o‘chirilsa, sessiya bekor qilinsa yoki eskirsa, yangi xabar yuborilmaydi. Ekranda faqat umumiy matn ko‘rinadi. Expo tokeni server bazasida saqlanadi. Navbatga token va o‘yin tafsilotlari yuborilmaydi. Oflayn chiqishda server avvalgi sessiyani saqlashi mumkin. Uni boshqa qurilmadan bekor qilish mumkin. Expo oldin qabul qilgan xabar yetib kelishi mumkin.
- Avval accounts.0025 va 0026 migratsiyalari, so‘ng API, Celery worker va mobil ilova yangilanadi. Redis va asinxron Celery talab qilinadi. Standart holat MOBILE_PUSH_ENABLED=0. Staging uchun EAS loyiha identifikatori, Android FCM v1 yoki iOS APNs va kerak bo‘lsa worker uchun EXPO_ACCESS_TOKEN sozlanadi. Staging sinovigacha kanalda jonli yetkazish tasdiqlanmagan. Orqaga qaytishda API va workerda funksiyani o‘chiring. Model, sxema va obunani bekor qilish yo‘lini saqlang.
- Akkauntga soatiga 20 ta bildirishnoma chegarasi qo‘yildi. Expo 429 yoki 5xx qaytarsa asinxron worker ikki martagacha takrorlaydi. Javob vaqti tugasa xabar takrorlanmaydi. [Expo yetkazish hisoboti](https://docs.expo.dev/push-notifications/sending-notifications/) 15 daqiqadan keyin tekshiriladi. DeviceNotRegistered qaytsa aynan o‘sha ro‘yxatdan o‘tish bekor qilinadi.
- PostgreSQL 18 va Redis bilan 57/57, mobil 82/82, TypeScript, Django va migratsiyalar tekshiruvi o‘tdi. 0026 orqaga va qayta oldinga qo‘llandi. Celery worker alohida Redis orqali faqat tranzaksiya tugagach sintetik xabarni sinov transportiga yetkazdi. Expo xizmatiga jonli xabar yuborilmadi. Android, iOS va web uchun Expo eksporti o‘tdi. Mobil npm audit 0 ta zaiflik ko‘rsatdi.
- Push o‘chiq bo‘lganda eski va yangi notify bir xil sintetik natija qaytardi, ikkalasida 2 ta SQL so‘rovi. Boshqa yetkazish kanallari taqlid qilindi. Alohida Python jarayonida 5 ta qizdirish va 30 ta o‘lchovda 7dea82a va yangi kod uchun CPU 0.26 va 0.23 ms, p95 0.42 va 0.38 ms, tezlik 2979 va 3289 chaqiruv/s, maksimal RSS ikkala holatda 72.5 MiB. Bu kichik farqdan tezlik oshgani haqida xulosa chiqarib bo‘lmaydi. Push yoqilgan server yuklamasi va haqiqiy qurilmada ruxsat hamda yetkazish ochiq.

### 2026-12-17 · Mobil ijtimoiy kirish (3)

- [Mobil push](https://github.com/ikromovvv/demo/pull/15) main dagi 9f7799f commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50004410471).
- Steam, FACEIT, Google va Discord uchun mobil kirish tizim brauzeridan foydalanadi. Ilova qaytish manzili va state qiymatini tekshiradi. API bir martalik kodni S256 orqali ilovaga bog‘laydi va 2FA talabini saqlaydi. Steam imzolagan qaytish manzili web va mobil sessiyalarda aynan mos bo‘lishi shart.
- Mustaqil tekshiruvda avvalgi urinishning kechikkan javobi keyingi kirish cookie faylini o‘chirishi aniqlandi. Tuzatish va regressiya sinovi qayta tekshirildi. 32-band uchun mobil sessiya tokeni va server manzilini birga saqlash ochiq.
- Lokal PostgreSQL va Redis bilan 235 ta accounts testi, Django tekshiruvi va migratsiya nazorati o‘tdi. Mobil TypeScript, 87 ta test va web, Android, iOS Expo eksportlari o‘tdi. npm audit 0 ta zaiflik ko‘rsatdi. Provayderlar taqlid qilindi.
- 9f7799f va yangi web Steam start javobi vaqt va tasodifiy qiymat bir xil berilganda aynan mos, 552 bayt va 0 SQL so‘rovi. Alohida jarayonlarda 5 ta qizdirish va 30 ta o‘lchovda CPU 0.11 va 0.11 ms, p95 0.14 va 0.15 ms, tezlik 9183 va 9216 chaqiruv/s, maksimal RSS ikkala holatda 75.7 MiB. Tarmoq va so‘rov cheklovi o‘lchovdan chiqarildi. Bu natijalar Go yoki Rustga ko‘chirish uchun asos bermaydi.
- [Mobil yo‘riqnoma](../apps/mobile/README.md) bo‘yicha barcha API jarayonlari yangilanguncha MOBILE_SOCIAL_ENABLED=0 qolsin. Qaytarishda avval funksiyani o‘chiring va brauzer holati eskirishi uchun 10 daqiqa kuting. Domen egaligi, qayta yig‘ilgan Android va iOS ilovasi, staging, haqiqiy provayderlar va §13.2 ochiq.

### 2026-12-17 · Mobil sessiya xavfsizligi (32)

- [Mobil ijtimoiy kirish](https://github.com/ikromovvv/demo/pull/16) main dagi 1309cf7 commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50006838845).
- Mobil ilova server va tokenni bir yozuvda saqlaydi. Yozish va o‘chirish navbat bilan bajariladi. Avval alohida saqlangan token qayta ishlatilmaydi. Yangilanishdan keyin bir marta qayta kirish kerak. Eski server sessiyasi avtomatik bekor qilinmaydi.
- Profil, bildirishnoma, yordam fayllari va demo yuklashda kechikkan javoblar joriy sessiyaga mosligi tekshiriladi. Ekran yopilganda demo holati so‘rovlari to‘xtaydi. Boshlangan fayl uzatish serverga yetib borishi mumkin.
- [Tiklash yo‘riqnomasi](../apps/mobile/README.md) bo‘yicha Android va iOS da tarmoqsiz chiqish, darhol ilovani yopish, qayta ochish va saqlash tizimi xatolarini sinang. O‘chirish va ustiga yozish birga ishlamasa avvalgi yozuv qolishi mumkin. Qaytarishda tegishli sessiyalarni bekor qiling va qayta kirishni talab qiling. Staging, mustaqil xavfsizlik auditi va §13.2 ochiq.
- Mustaqil ko‘rikdan so‘ng login va parol o‘zgargandagi yaroqsiz tokenlar sessiya boshlanishidan oldin rad etiladi. Server afzalligi uchun alohida yangi kalit ishlatiladi. Qayta ko‘rikda to‘siq qolmadi. Node 24 bilan toza npm ci, TypeScript, 102 ta mobil test, Android, iOS va web eksportlari o‘tdi. npm audit 0 ta zaiflik ko‘rsatdi.
- Node 24 da bir xil sintetik server va token xotiradan tiklandi. 1000 ta qizdirishdan so‘ng 10 000 ta tiklashda avvalgi va yangi kod uchun CPU 1.63 va 1.80 µs, p95 1.21 va 1.42 µs, tezlik 853682 va 748209 tiklash/s, maksimal RSS 85.1 va 85.8 MiB. Qo‘shimcha tekshiruv ilovani ochishda bir marta bajariladi. Qurilma xotirasi va server yuklamasi o‘lchanmadi.

### 2026-12-17 · AI chat oqimi (17)

- [Mobil sessiyalar](https://github.com/ikromovvv/demo/pull/17) main dagi 83b9b15 commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50009199661).
- Web chat Anthropic yoki OpenAI-mos provayderdan kelayotgan matn uzunligini ko‘rsatadi. Matnning oxirida ayblov bo‘lsa ham butun javob bekor qilinadi. Tekshirilmagan matn klientga uzatilmaydi. Dalilsiz sonlar bo‘yicha ogohlantirish chiqadi. Mobil ilova va eski klientlar odatdagi JSON javobini oladi.
- Foydalanuvchi to‘xtatganda savol tiklanadi. Avtomatik qayta yuborish yo‘q. Boshlangan so‘rovning tasdiqlangan sarfini hisoblash uchun WSGI jarayoni oqimni o‘qib tugatadi. Yakuniy sarf ko‘rsatilmagan bo‘lsa taxmin yozilmaydi. Provayder hisoboti bilan solishtirish zarur.
- [Yoqish va qaytarish](../services/core-api/aigw/README.md) uchun AI_CHAT_STREAM_ENABLED ishlatiladi. Odatiy qiymat 0. Staging proksisi, jonli provayder, kichik serverda bir vaqtda ishlayotgan so‘rovlar va §13.2 ochiq.
- Mustaqil ko‘rikdan so‘ng 1500 ta oqim xabariga yetmagan 256 KiB chegara o‘rniga butun oqim, har bir xabar va matn uchun alohida chegaralar qo‘yildi. 1500 xabar sinovida javob to‘liq yetdi va sarf bir marta saqlandi. Lokal PostgreSQL va SQLite da 56 tadan AI sinovi, Django va migratsiya tekshiruvlari o‘tdi. WSGI orqali lokal HTTP sinovida mijoz birinchi jarayon xabarini olmaguncha sun’iy provayder javobni yakunlamadi. Natijada bitta sarf yozuvi yaratildi. Web uchun Node 24, npm ci, TypeScript, 73 ta test va production build o‘tdi.
- PostgreSQL bilan bir xil sun’iy natija, ogohlantirish va xarajatni qaytargan JSON va oqimli so‘rovlar solishtirildi. 5 ta qizdirish va 50 ta o‘lchovda mos ravishda CPU 0.482 va 0.501 ms, p95 0.743 va 0.824 ms, tezlik 1730.5 va 1653.7 so‘rov/s, maksimal RSS 74.2 va 73.8 MiB. Tarmoq, haqiqiy AI va o‘yin ma’lumotlarini tayyorlash hisobga olinmadi. Go yoki Rustga ko‘chirish uchun asos topilmadi.

### 2026-12-17 · Mobil AI chat oqimi (17)

- [Web va API oqimi](https://github.com/ikromovvv/demo/pull/18) main dagi c704a5a commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50013559669).
- Mobil ilovada savol yuborilganda provayder yozgan belgilar soni chiqadi. To‘xtatilgan yoki uzilgan savol tahrir uchun qoladi. Yakuniy javob tekshiruvdan o‘tgach suhbatga qo‘shiladi. Sarf va tasdiqlanmagan sonlar suhbat tarixidan alohida ko‘rsatiladi. Eski sessiyadan kech kelgan xabarlar e’tiborga olinmaydi.
- Lokal WSGI, PostgreSQL va Redis bilan mobil klient Node 24 orqali tekshirildi. Sun’iy provayder va haqiqiy HTTP ulanishida oqim yoqilganda ikkita oraliq xabar olindi. Oqim o‘chirilganda JSON javobi keldi. Ikkala holatda ham bitta so‘rov, bitta sarf yozuvi, bir xil javob va dalilsiz son haqida ogohlantirish olindi.
- Node 24 da 100 ta qizdirish va 1000 ta o‘lchov bilan bir xil sun’iy javob solishtirildi. Avvalgi JSON, yangi JSON va 10 ta oraliq xabarli oqim uchun mos ravishda CPU 21.9, 22.7 va 27.2 µs, p95 17.9, 19.0 va 22.3 µs, tezlik 89208, 82149 va 67614 javob/s, maksimal RSS 102.6, 105.6 va 104.0 MiB. Bu mijozdagi javob o‘qish sinovi. Tarmoq va qurilmaning haqiqiy tezligi o‘lchanmadi. Serverga qo‘shimcha jarayon kerak emas.
- [Qurilma sinovi](../apps/mobile/README.md) va proksi orqali Android, iOS, jonli provayder va haqiqiy hisobni tekshirish ochiq. Qaytarish uchun AI_CHAT_STREAM_ENABLED=0 qiymatini tiklang. §13.2 ochiq.
- Mustaqil ko‘rikdan so‘ng yetarli o‘yin bo‘lmaganda chat yashirildi. Noto‘g‘ri savol va so‘rovlar cheklovi uchun alohida xabar beriladi. Qayta ko‘rikda to‘siq qolmadi. Node 24 bilan toza npm ci, TypeScript, 113 ta test va uchala Expo eksporti o‘tdi. npm audit 0 ta zaiflik ko‘rsatdi.

### 2026-12-17 · Demo va bildirishnomalar uchun WebSocket (14)

- [Mobil AI chat](https://github.com/ikromovvv/demo/pull/19) main dagi 126705b commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50017614015).
- Web sahifasi ochiq bo‘lganda demo va bildirishnomalar bitta ulanishdan foydalanadi. WebSocket faqat o‘zgarish turini bildiradi. Ma’lumot ruxsatni tekshiruvchi REST orqali olinadi. Aloqa uzilsa davriy so‘rovlar davom etadi. Yangi ulanish uchun yangi bir martalik kod olinadi.
- Mustaqil ko‘rikda Redis vaqtincha ishlamasa qayta ulanish to‘xtab qolishi va Windows sinovida ochiq fayl qayta o‘qilishi aniqlandi. HTTP 503 va qayta urinish, Origin tekshiruvi va vaqtinchalik fayl sinovi tuzatildi. Qayta tekshiruvda to‘siq qolmadi.
- Lokal PostgreSQL va Redis bilan ikkita alohida akkauntda haqiqiy WebSocket orqali bildirishnoma, demo holati, kodni qayta ishlatish, ruxsatsiz Origin, sessiyani bekor qilish va ulanish holati tekshirildi. API bo‘yicha 393 ta sinovdan 391 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Node 24 da toza npm ci, TypeScript, 82 ta web testi va production build o‘tdi.
- Bir xil bildirishnoma saqlanib, tashqi yetkazish kanallari taqlid qilindi. 5 ta qizdirish va 50 ta o‘lchovda oqim o‘chiq va yoqilgan holatda CPU 0.207 va 0.256 ms, p95 0.366 va 0.591 ms, tezlik 3680 va 2131 amal/s, maksimal RSS 82.7 va 90.1 MiB. Yoqilgan sinov WebSocket xabarini olishni ham kutdi. CPU va maksimal RSS sinov jarayoniga tegishli. Alohida relay jarayoni ikki ulanish bilan 78 MiB RSS ishlatdi. Kichik serverda yalpi yuk va xotira hali tekshirilmagan.
- [Sozlash va qaytarish](REALTIME.md) uchun REALTIME_ENABLED odatda 0. Mobil, render va agent hodisalari, staging proksisi, Windows va §13.2 sinovlari ochiq.

### 2026-12-17 · Render va agent holati (14)

- [WebSocket asoslari](https://github.com/ikromovvv/demo/pull/20) main dagi c108418 commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50021184297).
- Webda render navbati va agent holati mavjud ulanishdan foydalanadi. Xabar turi faqat buyurtmachi yoki qurilma egasiga boradi. Holat ruxsat tekshiriladigan REST orqali olinadi. CPU ko‘rsatkichi o‘zgarishi alohida xabar yubormaydi.
- Ko‘rikdan keyin uzoq renderda qurilmaning oxirgi aloqa vaqti yangilanadi. Faol qurilma ro‘yxati 25 soniyada tekshiriladi. Eski agent yangi agentning vazifasini qaytara olmaydi. Akkaunt o‘zgarsa ketma-ket pullik buyurtmalar to‘xtaydi.
- [Qaytarish tartibi](REALTIME.md) bo‘yicha REALTIME_ENABLED=0 bilan REST ishlaydi. Migratsiya yo‘q. Mobil ulanish, staging proksisi, kichik serverda yuklama va haqiqiy Windows/GPU renderi hali ochiq.
- Qayta ko‘rikdan so‘ng lokal PostgreSQL bilan 502 testdan 500 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Eski agent so‘rovi ketma-ket sinovdan o‘tdi, parallel ikkita tranzaksiya alohida sinalmadi. Node 24 TypeScript, 90 web testi va production build o‘tdi.
- Lokal Redis va WebSocket bilan ikki akkauntda agent va render xabarlari ajratildi. Oddiy heartbeat uchun 5 qizdirish va 100 o‘lchovda oqim o‘chiq va yoqilgan holatda 2 tadan SQL, CPU 0.857 va 0.567 ms, p95 2.496 va 1.086 ms, 871 va 1352 amal/s, maksimal RSS 83.2 va 90.3 MiB. Yoqilgan sinov jarayoniga ikkita mijoz kiradi, alohida relay kirmaydi. Lokal yuk o‘zgaruvchan, tezlik oshgani tasdiqlanmagan.

### 2026-12-17 · Windows sinoviga tayyorgarlik (21)

- [Webdagi agent va render yangilanishlari](https://github.com/ikromovvv/demo/pull/21) main dagi fe54e91 commitiga qo‘shildi. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50023716819) o‘tdi. Qo‘shimcha lokal PostgreSQL tajribasida ikkinchi tranzaksiya yangi agentni yozguncha eski agentning release so‘rovi kutdi. Yangi tranzaksiya tasdiqlangach eski agent 404 oldi, yangi vazifa saqlandi.
- [Uy kompyuteridagi tekshiruv](HOME_PC.md) FFprobe va NVENC bilan bir kadrni p5 rejimida kodlashni tekshiradi. Bir kadrli sinov fayl saqlamaydi. Har bir buyruq 20 soniya bilan chegaralangan. CLI avval .env ni o‘qiydi, PowerShell orqali berilgan yo‘llar ustun turadi. Foydalanuvchi yo‘llari va manzillari xato xabarlariga qo‘shilmaydi.
- Mustaqil ko‘rikda topilgan .env tartibi va fayl turi muammolari tuzatildi. Lokal 41 test va qayta ko‘rik o‘tdi. macOS’da GPU yo‘qligi to‘g‘ri aniqlandi. Windowsda haqiqiy NVENC, CS2, HLAE, 4:3, HUD, ovoz va ko‘p matchli eksportni sinash kerak. Ortga qaytishda agentni to‘xtating va avvalgi versiyada kataloglarni muhit orqali aniq belgilang. Baza o‘zgarmaydi.

### 2026-12-17 · Mobil ilovada jonli yangilanish (14)

- Ochiq mobil ilova bir martalik kod bilan bitta WebSocket ulaydi. Demo, video va bildirishnoma xabarlari ro‘yxatni REST orqali qayta o‘qishga sabab bo‘ladi. Ulanish fon rejimida yopiladi. Faol yuklama holati oldingidek REST orqali olinadi. Qurilmalar ro‘yxati webda qoladi.
- Ko‘rikda javobsiz qolgan so‘rov keyingi yangilanishni to‘xtatishi aniqlandi. Ro‘yxat uchun 15, videolar uchun 5, bildirishnomalar soni uchun 12 soniyalik chegaralar qo‘shildi. Akkaunt almashsa yoki ekran yopilsa eski javob tashlanadi.
- Node 24 da alohida npm keshi bilan toza o‘rnatish, TypeScript va 123 mobil test o‘tdi. Lokal PostgreSQL, Redis va relay bilan mobil TypeScript mijozini Node ws orqali uladik. Bir martalik kod qabul qilindi, ready va clips xabarlari keldi. Ikkinchi akkauntga render xabari bormadi.
- [Mobil sozlash](../apps/mobile/README.md) bo‘yicha Android va iOS qurilmalarida Origin, fon rejimi, qayta ulanish va ikki akkauntni stagingda tekshirish kerak. REALTIME_ENABLED=0 bilan davriy tekshiruvga qaytiladi. Keyingi ishlar TZ §14 bo‘yicha to‘liq qamrov, §16 bo‘yicha ochiq qarorlar va §13.2 reliz tekshiruvlarini o‘z ichiga oladi.
- Mustaqil qayta ko‘rikda to‘siq qolmadi. Toza o‘rnatishda Android, iOS va web uchun Expo eksporti o‘tdi.

### 2026-12-17 · Windows paketini xavfsiz olib tashlash, HUD va AI (20, 21, 32)

- [Render uchun tayyorgarlik va mobil yangilanishlar](https://github.com/ikromovvv/demo/pull/22) main dagi 4fb632d commitiga qo‘shildi. [Beshta CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50025457119).
- Windows agentining eski skripti berilgan papkani to‘liq o‘chirardi. Yangi skript manifestdagi joy va SHA-256 qiymatlarini tekshiradi, o‘zgargan fayllar va .env ni saqlaydi. Ishlayotgan agentni majburan yopmaydi. Eski versiyaga qaytish kerak bo‘lsa saqlangan ZIP ni alohida katalogga oching va avvalgi uninstall skriptini ishlatmang.
- HUD faqat tekshirilgan qarama-qarshi jamoalar uchun kill va assistni qo‘shadi. Noaniq hisoblagich o‘rnida tire ko‘rinadi. Lokal PostgreSQL bilan 53 API testi va sintetik FFmpeg sinovlarini o‘z ichiga olgan 14 ta Studio testi o‘tdi. Haqiqiy demo va Windows GPU tekshiruvi ochiq.
- AI javobida 7 ta kill 700 taga aylanib ketishi yoki mashq soni boshqa dalilsiz raqamga ruxsat berishi tuzatildi. Qayta ko‘rikda topilgan 700ta va 700marta shakllari sinovga qo‘shildi. 62 ta oflayn AI testi o‘tdi. Bir xil qiymatli turli metrikalarni semantik ajratish ochiq. Ortga qaytishda qoidalarga asoslangan tahlilni qoldirish va HUD ni o‘chirish mumkin.
- Lokal PostgreSQL bilan 510 testdan 508 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. PowerShell 7.7.1 bilan macOS’da ikki nusxani alohida olib tashlash, buzilgan paketni rad etish, xatodan keyin tiklash hamda sozlamalarni saqlash tekshirildi. Mustaqil qayta ko‘rik o‘tdi. Windows CI uchun ZIP yig‘ish, tekshirish, o‘rnatish va olib tashlash sinovi qo‘shildi. Haqiqiy Windows profilida avtomatik ishga tushish, Start menyusi va imzolash ochiq.

### 2026-12-17 · Tanlangan ro‘yxatdan tashqari qamrov

Hisob birligi [TZ §14](PROJECT_REQUIREMENTS.md) ichidagi bitta vazifa. 56 ta vazifadan [tanlangan ishlar](SELECTED_WORK.md) bilan bevosita bog‘liq 22 tasini alohida qoldirdik. Quyidagi 34 vazifa §14 dan qayta guruhlangan. Ularning raqamlari eski buyurtma ro‘yxatiga mos kelmaydi. Shu sanada 19 tasida asosiy yechim yoki dastlabki qaror bor, 15 tasi ochiq yoki qisman bajarilgan (15/34 ≈ 44%). Har bir satr ichidagi vazifalar teng og‘irlikda sanaldi. Bu ulushdan qolgan soatlar yoki §13.2 bo‘yicha relizga tayyorlikni chiqarib bo‘lmaydi.

| Bosqich | Asosiy yechim bor | Ochiq yoki qisman | Tanlovga kirgani uchun ajratilgan | Dalil |
|---|---|---|---|---|
| 0 | Dastlabki risk qarori (1) | Steam tarixi, GC, manba saqlash muddatlari, OS mosligi (4) | FACEIT tekshiruvi, parser etaloni, video sinovi (3) | [Phase 0](PHASE0_REPORT.md) |
| 1 | Akkaunt, sxema, API, qo‘lda import, parser, match ma’lumoti, bazaviy tahlil, admin (8) | 0 | CI va monitoring asosi (1) | [API](../services/core-api), [parser](../services/parser-worker) |
| 2 | Qurilma ruxsati, avtomatik tahlil, match ishonchliligi (3) | Desktop agentni tarqatish, match aniqlash, avtomatik olish (3) | Highlight va bildirishnoma (2) | [Agent](../services/render-agent/README.md), [integrity](INTEGRITY.md) |
| 3 | Dashboard, o‘yinchi profili, matchlar tarixi, analitika, highlight kutubxonasi, maxfiylikli profil (6) | 0 | Jamoa va hamjamiyat (2) | [Web](../apps/web/app), [profil](../services/core-api/matches/analytics.py) |
| 4 | 0 | 3D xarita va GPU navbati xarajatlari (2) | 2D, render, MP4, shablonlar (4) | [3D](../apps/web/components/Replay3D.tsx), [GPU](GPU_WORKER_RUNBOOK.md) |
| 5 | 0 | 0 | AI gateway, hisobot, ishonchlilik, routing, etalon, chat (6) | [AI](../services/core-api/aigw) |
| 6 | Reyting (1) | Yangi CS2 manbalari (1) | Mobil platforma, turnir va developer vositalari (3) | [Reyting](../services/core-api/matches/leaderboard.py) |
| 7 | 0 | Reklama, to‘lov, Team huquqlari, tur bo‘yicha kvotalar, mintaqalar (5) | Masshtablash (1) | [Tariflar](../services/core-api/accounts/entitlements.py), [billing](../services/core-api/billing) |

### 2026-12-17 · TZ §14 bo‘yicha umumiy hisob

Asos sifatida `main` dagi `c46d07b` olindi. Yuqorida ajratilgan 22 vazifaning 15 tasida asosiy yechim bor, 7 tasi ochiq yoki qisman bajarilgan. Tanlangan 25 ish bu 22 vazifaga birma-bir mos kelmaydi.

| Bosqich | Ajratilgan vazifalardan asosiy yechim bor | Ochiq yoki qisman |
|---|---|---|
| 0 | — | FACEIT ruxsati, parser etaloni, real video zanjiri (3) |
| 1 | CI va kuzatuv asosi (1) | — |
| 2 | Highlight va bildirishnoma (2) | — |
| 3 | Jamoa va murabbiy, hamjamiyat (2) | — |
| 4 | 2D replay, render agenti, MP4 formatlari (3) | Maxsus grafikalar bilan shablonlar (1) |
| 5 | AI gateway, dalilli hisobot, ishonch izohi, provayder tanlovi, chat va mashq (5) | Mustaqil baholash etaloni (1) |
| 6 | Turnir va developer vositalari (2) | To‘liq mobil qamrov (1) |
| 7 | — | Masshtablash (1) |

Jami 19 + 15 = 34 ta asosiy yechim (34/56 ≈ 61%). 15 + 7 = 22 ta ochiq yoki qisman bajarilgan vazifa (22/56 ≈ 39%). Har bir vazifa bir marta sanaldi. Bu qo‘pol baho, unda qisman yozilgan kodga alohida ball berilmagan. Real tekshiruvning o‘zi maqsad bo‘lgan vazifalar dalil olinguncha ochiq qoladi. TZ §13 bo‘yicha reliz qarori alohida.

### Parallel ish taqsimoti

Har navbatda o‘zaro mustaqil fayllarda ishlang. Oldingi vazifani integratsiya qilishdan oldin mustaqil ko‘rik va tegishli testlarni o‘tkazing. Bitta faylga tegadigan o‘zgarishlarni ketma-ket kiriting.

| Mas’ul worker | Keyingi vazifalar | Qabul uchun dalil |
|---|---|---|
| Server va ma’lumot | Import kvotasi, replay va MP4 hisoblagichlari, saqlash bo‘yicha ogohlantirish, Team huquqlari, to‘lov hodisalari qayta kelishi, mintaqa sozlamalari | Parallel PostgreSQL, saqlangan fayllar, takroriy so‘rovlar, sozlama yo‘q bo‘lganda xavfsiz rad etish |
| Web va mobil | Agentni uzish, OS va brauzer tili, inglizcha standart, qolgan olti til, ekranlar mosligi, mobil imkoniyatlarni tenglashtirish, do‘kon buildlari | Kalitlar va o‘rinbosarlar tengligi, til tanlovi saqlanishi, kichik ekran, akkaunt almashishi, Expo eksporti |
| Desktop va media | Paket tekshiruvi, xavfsiz yangilash va qaytish, Rust orkestratsiyasi, ruxsatli manbalarni ulash, format va grafikalar, 4K imkoniyati, GPU navbati, 3D xaritalar | Eski agent bilan moslik, imzosiz yangilanishni rad etish, FFprobe, GPU bo‘lmaganda to‘lovsiz rad etish, sinov geometriyasi |
| Keyingi bo‘sh worker | AI dalillari va etalon, parser hamda highlight mezonlari, maxfiylik auditi, yuklama, signal va tiklash | Oflayn regressiya, o‘lchovlar, tiklash mashqi va §13.2 dalillari |

§16 bo‘yicha manba ruxsatlari, sertifikatlar, real xaritalar va litsenziyalar, tarif va reklama provayderi, RPO/RTO, bozorlar va yuridik qarorlar tasdiqlanishi kerak. Haqiqiy qurilma, staging va live tekshiruvlari alohida qoladi.

### 2026-12-17 · Import limiti va mobil agentlar (4, 5, 14, 32, 33)

- [Windows paketi va statistika](https://github.com/ikromovvv/demo/pull/23) main dagi d36c875 commitiga qo‘shildi. [Oltita CI tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50028195858). Windows PowerShell 5.1 sinovida qavsli yo‘l uchun junction yaratish tuzatildi. Windows runnerda ikkala PowerShell muhiti, ZIP yig‘ish, SHA-256, o‘rnatilgan EXE va begona faylni saqlagan holda o‘chirish sinaldi. Haqiqiy GPU, tizimga kirish va Start menyusi ochiq.
- PostgreSQL bir xil demo xeshini, keyin mavjud demo va tegishli akkauntlarni tartib bilan qulflaydi. Turgan faylni ayni egasi qayta yuborsa joy ikkinchi marta hisoblanmaydi. Muddati tugagan umumiy demo tiklanishi uchun barcha avvalgi egalarda joy bo‘lishi kerak. Shaxsiy agent egasi qabul qilinmasa import rad etiladi. Tegishli joyi bor FACEIT o‘yinchilarigina yangi faylga bog‘lanadi.
- Lokal PostgreSQL 18 da 10 akkauntga bog‘langan 100 ta sun’iy demo bilan hajmni hisoblash solishtirildi. Har usulda 5 qizdirish va 100 o‘lchov, aynan bir xil natija. Har bir akkauntni alohida so‘rashdan guruhlashga o‘tganda SQL 10 dan 1 ga, bir amal uchun CPU 1.998 dan 0.257 ms ga, p95 2.933 dan 0.523 ms ga, test jarayoni maksimal RSS 82.7 dan 81.5 MiB ga o‘zgardi. Tezlik 372 dan 2284 amal/s ga chiqdi. Bu faqat hajmni hisoblashni o‘lchaydi. To‘liq yuklash va kichik serverdagi umumiy xarajat alohida sinaladi.
- Mobil sozlamalarda qurilmalar holati, vaqt va tasdiqlab uzish mavjud. Ulanish uzilsa REST so‘rovi qoladi. Akkaunt almashishi, kech kelgan javob, 404, ikki marta bosish va oflayn holatdan chiqish sinovlari qo‘shildi. Ortga qaytishda mobil ilovani mustaqil qaytarish mumkin. Serverni qaytarishdan oldin qo‘lda, agent va FACEIT orqali importni to‘xtating, fayllar va akkaunt aloqalarini saqlang. Sxema migratsiyasi yo‘q.
- Ko‘rikdan so‘ng FACEIT identifikatori yuklashdan oldin va akkaunt qulflanganda qayta tekshiriladi. Agent kvota bo‘yicha rad etilgan faylni muvaffaqiyatli importlar ro‘yxatiga qo‘shmaydi. Kutish 5 daqiqadan 24 soatgacha ikki baravar oshadi. Agent qayta ishga tushganda kutish saqlanadi. Fayl hajmi yoki o‘zgartirilgan vaqti o‘zgarsa kutish yangidan boshlanadi.
- Lokal PostgreSQL bilan 519 testdan 517 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Ikkita parallel so‘rov oxirgi joyni bir marta olishi hamda ayni xesh uchun bitta fayl va bitta tahlil vazifasi yaratilishi sinaldi. Agentning 44 ta va mobil ilovaning 128 ta testi, toza npm ci, TypeScript va Expo iOS, Android, web eksporti o‘tdi. Eksportdan so‘ng TypeScript dist fayllarini ham tahlil qilib xotira stekini to‘ldirishi tuzatildi va takroriy tekshiruv o‘tdi. Mustaqil qayta ko‘rikda to‘siq qolmadi. FACEIT taqlid qilindi. Staging, haqiqiy telefon, masofaviy obyekt saqlash tizimi va jonli import ochiq.

### 2026-12-17 · Til tanlash va tarjimalarni tekshirish (15)

- [Import kvotasi va agentni uzish](https://github.com/ikromovvv/demo/pull/24) main dagi 9303b1d commitiga qo‘shildi. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50030459385) oltita tekshiruvdan o‘tdi.
- Web va mobil ilova saqlangan tanlovni, keyin mos brauzer yoki tizim tilini oladi. Mos til bo‘lmasa inglizcha ochiladi. Webda akkaunt almashganda til boshqa akkauntga saqlanmasligi qayta ko‘rikda tekshirildi. Mobil ilovada kech o‘qilgan sozlama yangi tanlovni o‘zgartirmaydi. Ortga qaytishda avvalgi mijozlarni tiklash mumkin, saqlash kalitlari o‘zgarmadi.
- Har ikki mijoz uchun alohida toza npm ci va TypeScript o‘tdi. Web 96 test va production build, mobil 133 test va Android, iOS, web Expo eksporti o‘tdi. [Katalog tekshiruvi](../scripts/LOCALES.md) ikkala ilovada va 4 ta nazorat sinovida ishladi. Yangi CI qadamlari kalitlar, bo‘sh satrlar va o‘rinbosarlarni tekshiradi.
- Hozir inglizcha va o‘zbekcha tanlanadi. Ruscha, turkcha, ispancha, portugalcha, nemischa va fransuzcha uchun asosiy kataloglar, komponentlar ichidagi matnlar, tizim xabarlari va qurilmadagi ko‘rik ochiq. Har bir tilni tarjima va tekshiruvdan keyin yoqing.

### 2026-12-17 · 4K eksport va agent xotirasi (21, 33)

- [Import va mobil agent](https://github.com/ikromovvv/demo/actions/runs/50031469866) main CI tekshiruvidan o‘tdi. [Til tanlovi](https://github.com/ikromovvv/demo/pull/25) 5804d84 commitiga qo‘shildi. [PR tekshiruvi o‘tdi](https://github.com/ikromovvv/demo/actions/runs/50031618773).
- [4K pilot va qaytarish tartibi](GPU_WORKER_RUNBOOK.md#optional-2160p-pilot) bo‘yicha 2160p odatda o‘chiq. Yangi buyurtmaga ruxsat berish uchun operator tarif va qo‘shimcha kredit miqdorini tasdiqlashi, mos agent oxirgi 90 soniyada ulanishi kerak. Har bir operator agentiga alohida nom bering. Bir agent 4K ni o‘chirsa uning imkoniyati darhol olib tashlanadi. Boshqa agentning holati saqlanadi.
- Web va mobil mijoz narxni qayta tekshiradi. Eski 4K eksportni tahrirlashda 4K ni foydalanuvchi qayta tanlaydi. Kech kelgan narx 1080p montaj hisobini o‘zgartirmaydi. Agent montajdan oldin har bir manba o‘lchamini, keyin yakuniy fayl o‘lchamlari va bayt chegarasini tekshiradi. Xatoda shu vazifaning vaqtinchalik yozuvlari tozalanadi.
- 64 MiB sintetik MP4 yuklashda avval va keyin bir xil fayl xeshi tekshirildi. Alohida mijoz jarayonlari va lokal qabul qiluvchi bilan 3 qizdirish, 25 o‘lchovda maksimal RSS 163.8 dan 36.8 MiB ga, o‘rtacha CPU 17.47 dan 17.07 ms ga, p95 80.11 dan 58.97 ms ga o‘zgardi. Tezlik 1252 va 1441 MiB/s. Tartib teskarilanganda RSS 162.1 va 34.8 MiB bo‘ldi. Barqaror foyda xotira sarfida. Internet tezligi va uzoq yozuvning GPU xarajati alohida o‘lchanadi.
- Qayta ko‘rikdan so‘ng lokal PostgreSQL va Redis bilan 524 testdan 522 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. 54 agent testi, jumladan FFmpeg bilan sintetik 2160×3840 klip va ovozli montaj, noto‘g‘ri manbani rad etish va HTTP oqimi o‘tdi. TypeScript, 99 web testi va build, 135 mobil test va Expo eksportlari o‘tdi. Windows GPU, haqiqiy CS2 va HLAE, uzluksiz 60/120 FPS, uzoq video, telefon va staging sinalmagan.

### 2026-12-17 · Hudud, sana va vaqt formati (15)

- [Til tanlash](https://github.com/ikromovvv/demo/actions/runs/50032436614) hamda [4K va MP4 uzatish](https://github.com/ikromovvv/demo/actions/runs/50033491192) uchun `main` CI o‘tdi.
- TZ §6.6 bo‘yicha web va mobil akkaunt uchun hudud, avtomatik yoki qo‘lda tanlangan vaqt mintaqasi, 12 va 24 soatlik ko‘rinish qo‘shildi. Yangi akkaunt ekranda qurilma vaqtini ishlatadi. Avtomatik rejimda email xulosasi UTC bo‘yicha yuboriladi. Mavjud akkauntlarning vaqt mintaqasi, jumladan UTC, saqlanadi. Valyuta almashtirilmaydi.
- Klientlar faqat o‘zgargan maydonlarni yuboradi. API yangilangan profilni qayta o‘qiydi. Ikki sessiya, kredit qoldig‘i, eski API, yozgi vaqt va Toshkentda match keyingi kunga o‘tishi tekshirildi.
- Avval `accounts.0027` migratsiyasi, keyin API va klientlar chiqariladi. Oldingi server yangi ustunlarga qiymat bermasa ham baza standartlari ishlaydi. Muammo bo‘lsa klient va API versiyalarini qaytaring, yangi ustunlarni saqlang. Migratsiya va profil PATCH xatolarini kuzating.
- Dockersiz PostgreSQL va Redis bilan Django tekshiruvi, migratsiya va 530 testdan 528 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Mobil TypeScript, 142 test, Android, iOS va web Expo eksportlari hamda EN/UZ kataloglari o‘tdi. Staging, real brauzer, telefon va qolgan olti til bo‘yicha tekshiruv ochiq.
- Web TypeScript, 108 test va Next.js production build o‘tdi. Mustaqil qayta ko‘rikda eski sessiya, eski API, matchlarni kun bo‘yicha guruhlash va saqlangan qiymatlarni formaga qaytarish tekshirildi.

### 2026-12-17 · Ruscha interfeys va akkaunt xabarlari (15)

- [Hudud va vaqt sozlamalari uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50035279649) o‘tdi. §6.6 bo‘yicha EN, UZ va RU web hamda mobil ilovada tanlanadi. Saqlangan tanlov tizim tilidan ustun. Web ruscha lug‘atni kerak bo‘lganda alohida yuklaydi. Eski so‘rov kechiksa yangi tanlov saqlanadi. Xatoda amaldagi til qoladi va qayta urinish mumkin.
- Ruscha bildirishnomalar, parol tiklash, email tasdig‘i, haftalik xulosa va Telegram uchun akkaunt tili ishlatiladi. Email xotirada va Telegram simulyatsiyada sinaldi. Operator xizmatlariga xabar yuborilmadi.
- Kataloglar uchun [yo‘riqnoma](../scripts/LOCALES.md) yangilandi. Ikkala klientda ham yangi lug‘atlar alohida tekshiriladi. CI takroriy va yetishmayotgan kalitlar, ortiqcha matnlar, yo‘qolgan o‘rinbosarlar, lug‘atni butunligicha inglizchadan ko‘chirish va bo‘sh qiymatlarni tekshiradi. Tarjimani ekranda tekshirish alohida talab.
- TR, ES, PT, DE va FR tarjimalari, ruscha AI javoblari va etalonlari, desktop hamda video matnlari ustida ishlash kerak. Ruscha huquqiy sahifalarda asl inglizcha hujjat ko‘rsatilishi belgilangan. Haqiqiy brauzer, telefon, staging va jonli xizmatlar sinovi ochiq.
- Muammo bo‘lsa oldingi klient va API versiyasini tiklang. Ma’lumotlar bazasi sxemasi o‘zgarmadi. Til tanlovlarini o‘chirmang. Oldingi klientlar tizimdagi qo‘llab-quvvatlanadigan tilga yoki inglizchaga, eski server inglizchaga qaytadi. Lug‘at yuklanishi va profilni saqlashdagi xatolarni kuzating.
- Mustaqil ko‘rikdan so‘ng avtomatik aniqlangan tilni ham ikkala klientdan akkauntga saqlash, eskirgan javoblarni rad etish va ruscha haftalik xulosani mahalliy sanalarda ko‘rsatish tekshirildi. Avtomatik rejimdagi email UTC da qoladi. Sana formati hisobotga kiradigan o‘yinlar oralig‘ini o‘zgartirmaydi.
- Dockersiz PostgreSQL va Redis bilan 537 ta Django testidan 535 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya o‘zgarishi yo‘q. Node 24 da alohida toza npm ci, ikkala auditda 0 zaiflik, 5 katalog testi, TypeScript, 112 web va 147 mobil test, Next.js build va Expo Android, iOS, web eksportlari o‘tdi. Asosiy ruscha lug‘atlarda 1 176 web va 529 mobil kalit tekshirildi. Bir xil lokal Next buildda dashboard dastlabki JS hajmi 169 dan 171 kB ga, sozlamalar 173 dan 174 kB ga o‘zgardi. Umumiy JS 103 kB bo‘lib qoldi.

### 2026-12-17 · Turkcha interfeys va akkaunt xabarlari (15)

- [Ruscha interfeys uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50038876258) o‘tdi. §6.6 bo‘yicha web va mobil ilovada Türkçe tanlovi qo‘shildi. Web RU va TR lug‘atlarini alohida yuklaydi. Saqlangan tanlov brauzer yoki qurilma tilidan ustun.
- 1 176 web va 529 mobil kalit tarjima qilindi. CI alohida lug‘at boshqa tilni to‘liq takrorlasa xato beradi. Alohida fayldagi yetishmayotgan kalit uchun tegishli lug‘at manzili ko‘rsatiladi.
- Avval API, so‘ng klientlarni yangilash kerak. Profilni saqlash, til faylini yuklash va xabar yetkazish xatolarini kuzating. Ortga qaytish uchun oldingi klientni, keyin avvalgi API versiyasini tiklang. Baza o‘zgarmaydi. Saqlangan til kodini o‘chirmang.
- ES, PT, DE, FR, ruscha va turkcha AI javoblari, haqiqiy huquqiy tarjimalar, desktop hamda video matnlari ochiq. Turkcha interfeysda huquqiy hujjatning inglizcha ekani ko‘rsatiladi. Brauzer, jismoniy telefon, staging va jonli xizmatlar sinovi alohida qoladi.
- Akkaunt emaili, parol tiklash, tasdiqlash, haftalik xulosa va Telegram matnlari uchun mintaqaviy til kodlari tekshirildi. Xabarlar xotiradagi pochta va Telegram simulyatsiyasi bilan sinaldi. UTC da 17-dekabr 22:30 bo‘lgan video Istanbulda 18-dekabrga o‘tishi hamda vaqtsiz sana o‘zgarishsiz qolishi tekshirildi. Mobil lavhalar, qurol kliplari va montajdagi sanalar akkaunt vaqt mintaqasiga moslandi.
- Dockersiz vaqtinchalik PostgreSQL va Redis bilan 544 testdan 542 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Django migratsiya farqi yo‘q. Node 24 bilan toza npm ci, har ikki auditda 0 zaiflik, 6 katalog testi, TypeScript, 116 web va 149 mobil test, Next build hamda Android, iOS va web uchun Expo eksportlari o‘tdi. Avvalgi va yangi buildda dastlabki JS hajmlari bir xil yaxlitlandi. Dashboard 171 kB, sozlamalar 174 kB, umumiy qism 103 kB.

### 2026-12-17 · Ispancha interfeys va akkaunt xabarlari (15)

- [Turkcha interfeys uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50042122423) o‘tdi. §6.6 bo‘yicha Español web va mobil ilovaga qo‘shildi. 1 176 web va 529 mobil kalit tekshirildi. Webda ispancha lug‘at alohida yuklanadi. Kechikkan javob, qayta urinish, saqlangan tanlov va akkauntga yozish sinaldi.
- Email, parol tiklash, email tasdig‘i, Telegram va haftalik xulosa ispancha matn oldi. Akkauntda saqlangan hudud haftalik xulosada til kodidagi hududdan ustun. Hisobot davri saqlandi. Klientda qurilma tili es-MX bo‘lsa, til es deb tanlanadi. Meksika formatlarini ishlatish uchun hududni MX qilib belgilang. Webdagi o‘yinchi profili va qurol kliplari endi tanlangan hudud va vaqt mintaqasida ko‘rsatiladi.
- Lokal Node 24 sinovida bir xil es-MX qiymatlari va natijasi bilan 100 ta sonni formatlash 10 marta qizdirilib, 150 marta o‘lchandi. Oddiy son, ikki kasr xonali qiymat va USD navbatlashtirildi. Har bir hudud sozlamasi uchun 8 tagacha Intl.NumberFormat qayta ishlatilganda CPU 186,8 dan 7,9 ms ga, 100 sonlik guruh uchun p95 1,43 dan 0,043 ms ga, jarayonning eng yuqori RSS ko‘rsatkichi 99,9 dan 81,1 MiB ga o‘zgardi. Tezlik soniyada 81 mingdan 2,35 million qiymatgacha ko‘tarildi. Teskari tartibda 84 ming va 2,05 million. Bu faqat son formatlash o‘lchovi. Sahifa tezligi va kichik server yuklamasi alohida sinaladi.
- Dockersiz PostgreSQL va Redis bilan 551 Django testidan 549 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Baza sxemasi o‘zgarmadi. Node 24 toza npm ci, ikkala auditda 0 zaiflik, 6 katalog testi, TypeScript, 124 web va 152 mobil test, Next build va Android, iOS va web uchun Expo eksportlari o‘tdi. Dashboard dastlabki JS hajmi 171 dan 172 kB ga o‘zgardi. Sozlamalar 174 kB va umumiy qism 103 kB bo‘lib qoldi.
- Avval API, keyin klientlar chiqariladi. Profil saqlash, tarjima faylini yuklash va xabar yetkazish xatolarini kuzating. Ortga qaytishda saqlangan tilni o‘chirmang. Oldingi klientlar va so‘ng oldingi API versiyasini qaytaring. Email xotirada, Telegram simulyatsiyada sinaldi. Jonli provayder, brauzer, haqiqiy telefon va staging tekshiruvi ochiq. PT, DE, FR, qo‘shimcha AI tillari, huquqiy tarjimalar, desktop va video matnlari qolgan. Ispancha interfeysda huquqiy hujjat inglizcha ekani ko‘rsatiladi.

### 2026-12-17 · Portugal, nemis va fransuz tillari (15)

- [Ispancha interfeys uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50044878480) o‘tdi. §6.6 bo‘yicha web va mobil ilovada sakkiz til tanlanadi. Portugalcha matnda Braziliya varianti ishlatildi. PT, DE va FR har biri uchun 1 176 web hamda 529 mobil kalit tekshirildi. Web yangi kataloglarni til tanlanganda yuklaydi.
- [Brauzer tekshiruvi](../scripts/LOCALES.md) fr-CA tilidagi yangi kontekstda bosh sahifa va kirish oynasini ochadi. OAuth provayderlar ro‘yxati simulyatsiya qilinadi. Birinchi tekshiruvda 320 pikselda nemischa va fransuzcha kirish tugmalari ekran chegarasidan chiqdi. 390 pikseldan tor ekranlarda til tanlovi va kirish tugmasi alohida qatorga o‘tkazildi.
- Avval API, keyin klientlarni yangilang. Katalog yuklash, tilni saqlash va yetkazish xatolarini kuzating. Kerak bo‘lsa oldingi klientlarni, so‘ng API versiyasini qaytaring. Til kodlarini saqlab qoling. Baza sxemasi o‘zgarmaydi.
- Qolgan §6.6 ishlari yangi tillardagi AI javoblari va etalonlari, huquqiy tarjimalar, desktop va video matnlarini qamraydi. Mintaqa tanlanmasa klient tilning standart formatidan foydalanadi. Foydalanuvchi hududni alohida belgilashi mumkin. Jismoniy telefon, Windows GPU, staging, haqiqiy kirish va jonli xabar yetkazish sinalmagan.
- Mustaqil qayta ko‘rikda nemischa narx birliklari va portugalcha 2FA matnlari tekshirildi. Chrome va Playwright bilan tuzatishdan so‘ng 2 sahifa × 8 til × 7 kenglik (320, 360, 375, 390, 768, 1024, 1440) bo‘yicha 112 holatda gorizontal toshish yoki tugma kesilishi aniqlanmadi. Qo‘lda tanlangan til sahifa qayta ochilganda saqlandi. Bu tekshiruv autentifikatsiyadan keyingi sahifalarni qamramaydi.
- Dockersiz PostgreSQL va Redis bilan 557 Django testidan 555 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya farqi yo‘q. Sakkiz tilning email, parol tiklash, email tasdig‘i, haftalik xulosa va Telegram shablonlari solishtirildi. Yangi tillar uchun xotiradagi pochta va Telegram simulyatsiyasi, mintaqa, vaqt mintaqasi va hisobot davri tekshirildi.
- Node 24 da toza npm ci va ikkala audit 0 zaiflik bilan yakunlandi. 6 katalog testi, TypeScript, 140 web va 155 mobil test, Next build, Expo Android, iOS va web eksportlari o‘tdi. Dastlabki JS hajmi dashboard uchun 172 dan 173 kB ga, sozlamalar uchun 174 dan 175 kB ga o‘zgardi. Umumiy qism 103 kB bo‘lib qoldi.

### 2026-12-17 · Sakkiz tilda AI Coach (15, 20)

- [Interfeys uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50048530935) o‘tdi. Coach chat, oqimli javob va match izohida tanlangan tilni ishlatadi. Til berilmasa profil, noma’lum kod uchun ingliz tili tanlanadi. Til almashganda klient so‘rovni to‘xtatib, qoralamani qaytaradi. Yangi so‘rovni foydalanuvchi boshlaydi. Boshlangan so‘rov uchun provayder haq olishi mumkin.
- Chatdagi sonlar faqat server dalillari bilan solishtiriladi. Keshdagi matn ham qayta tekshiriladi. Mustaqil ko‘rikdan keyin tartib sonlari, ayblov iboralari va hududga mos USD ko‘rinishi tuzatildi. Bir xil qiymatli boshqa statistika yoki yangi iboralar xato natija berishi mumkin.
- Lokal, dockersiz PostgreSQL 18 va Redis bilan 573 Django testidan 571 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya farqi yo‘q. SQLite AI testlari 78/78. Sun’iy provayder bilan xarajat hisobi va 32 sintetik misol tekshirildi. Ikkala npm auditida 0 zaiflik, 6 katalog testi, 142 web va 159 mobil test, TypeScript, Next build va Expo eksportlari o‘tdi.
- Mac’da eski va yangi tekshiruvchi bir xil hukm bergan 20 sintetik misol 1000 martadan alohida Python jarayonlarida tekshirildi. CPU vaqti 0,449 → 0,545 s, maksimal RSS 21,75 → 21,84 MiB, p95 43,58 → 44,58 µs, tezlik 42 980 → 36 198 tekshiruv/s. Qo‘shimcha qoidalar CPU sarfini oshirdi. Bu qisqa matnlar bo‘yicha lokal o‘lchov. Kichik serverdagi API yuklamasi alohida tekshiriladi.
- Avval API, keyin klientlar yangilanadi. Xatoda AI_ENABLED ni o‘chirib, sarf yozuvlarini saqlagan holda klient va API versiyalarini qaytaring. CI natijasi PR va main tarixida tekshiriladi. Staging, real demo, jonli provayder va mustaqil til ekspertizasi ochiq. Keyingi ishlar desktop hamda video matnlari va Windows sinoviga tayyorgarlik.

### 2026-12-17 · Windows render agenti va video HUD tili (15, 21, 33)

- [AI Coach uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50051814035) o‘tdi. §6.6 bo‘yicha render agenti 0.5.0 da yordam, holat, avtomatik ishga tushirish va ulanish ko‘rsatmalari sakkiz tilda. Konsol va HUD tili alohida tanlanadi. [Windows sinov tartibi](HOME_PC.md) yangilandi.
- Web va mobil ilova eksport tilini buyurtmada saqlaydi. Saqlangan uslub joriy tilni almashtirmaydi. Ko‘rikda topilgan uslubni ketma-ket almashtirish xatosi uchun regressiya qo‘shildi. Video ro‘yxatida til ko‘rinadi. Inglizcha va panelsiz buyurtmalar avvalgi kalit va narxni saqlaydi.
- API kredit yechishdan oldin oxirgi 90 soniyada til, format va qolgan parametrlarni birgalikda tasdiqlagan mos agentni tekshiradi. Aloqa shundan so‘ng uzilishi mumkin. Agent eski yoki shrift yetarli bo‘lmasa tarjimali ishni olmaydi. Bir va ko‘p match, qayta buyurtma, kesh xatosi, agentni uzish va tarjima uchun boshqa foydalanuvchi qurilmasini hisobga olmaslik tekshirildi.
- Dockersiz PostgreSQL 18 va Redis bilan 577 Django testidan 575 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya farqi yo‘q. Pillow bilan sakkiz tilda 4:3, 1:1, 9:16 Hype va 16:9 matn chegaralari tekshirildi.
- Mac’da bir xil PNG xeshli 960×720 inglizcha sintetik HUD uchun 5 × 200 saqlash medianasi bo‘yicha CPU 0,6529 → 0,6655 s, maksimal RSS 33,80 → 33,50 MiB, p95 3,584 → 3,526 ms, tezlik 305,72 → 299,13 kadr/s. PNG kodlash ham o‘lchandi. Bu CS2 yoki GPU tezligi haqida xulosa bermaydi.
- Avval mos agentlarni, keyin API va klientlarni yangilang. Navbat yoshi, mos agent yo‘qligi va shrift xatolarini kuzating. Orqaga qaytishda yangi tarjimali buyurtmalarni to‘xtating, navbatni mos agent bilan tugating yoki kreditlarni qaytaring, shundan keyin eski API va agentga o‘ting.
- §14 bosqichlari 2 va 4 qisman ochiq. §4.2 dagi Rust/Tauri ilovasi, lokal navbat, OS sinovlari, maxsus grafikalar, GPU xarajati va navbat boshqaruvi qolgan. Haqiqiy Windows/CS2/GPU, mobil qurilma, staging va §13.2 qabul tekshiruvlari ochiq.
- Lokal Node tekshiruvlarida 6 katalog testi, 145 web testi, 160 mobil testi, TypeScript, Next build va Expo Android, iOS, web eksportlari o‘tdi. Ikki toza npm o‘rnatishda 0 zaiflik qayd etildi. Agentning 64 ta testi Pillow va FFmpeg bilan o‘tdi. Lokal PowerShell mavjud emas. Windows paketidagi kirillcha holat tekshiruvi CI ga qo‘shildi. PR va main natijalari GitHub Actions tarixida alohida kuzatiladi.

### 2026-12-17 · Rust’da lokal demo topish va oflayn navbat (§4.2, §5.2, §14, §18)

- [Render agenti uchun main CI](https://github.com/ikromovvv/demo/actions/runs/50055383113) o‘tdi. [Rust CLI](../agent/rust-core/README.md) alohida chaqiriladi. U faqat ruxsat berilgan papkaning bevosita ichidagi .dem fayllarini o‘qiydi. Tarmoqqa yubormaydi. Eski Python Downloads kuzatuvchisi bilan birga ishga tushirmang.
- SQLite navbati SHA-256 bo‘yicha takroriy ishni ajratadi. Jarayon uzilganda 120 soniyadan keyin vazifani qayta olish mumkin. Xatoda 15, 30, 60 soniya kutib, jami to‘rt marta uriniladi. Pauza ruxsat avlodini yangilaydi. Revoke navbat yozuvlarini o‘chiradi, demo fayllarini saqlaydi. Navbat OS foydalanuvchisi katalogida saqlanadi va alohida shifrlanmagan.
- Mustaqil ko‘rikda tanlangan papka o‘rniga shu nomli boshqa papka qo‘yilishi aniqlandi. Endi ruxsat bilan fayl tizimidagi papka identifikatori ham saqlanadi. Takroriy tekshiruvda ochilgan papka identifikatori mos kelishi shart. Symlink, junction, nom almashtirish, parallel olish, eskirgan ruxsat, qayta urinish va qayta ishga tushirish regressiyalari qo‘shildi.
- Lokal macOS ARM64 da Rust 1.100.1 bilan format, Clippy, 17 test va release build o‘tdi. Vaqtinchalik foydalanuvchi katalogida CLI orqali uchta sun’iy fayldan ikkita noyob vazifa yaratildi, takroriy skan 0 ta qo‘shdi. Sakkiz tilda holat, pauza, davom ettirish va ruxsatni bekor qilish tekshirildi. Windows, Linux va macOS CI alohida kuzatiladi.
- [Sintetik o‘lchov](../agent/rust-core/examples/measure_discovery.rs) 8 × 4 MiB, 40 marta skan, 3 ishga tushirish medianasi. Har safar 4 xil SHA-256 chiqdi. Rust sha2 0.10 dan 0.11 ga o‘tganda CPU 2,49 → 0,61 s, maksimal RSS 2,16 → 2,16 MiB, p95 63,06 → 16,13 ms, tezlik 511 → 2109 MiB/s. Shu fayllarni 64 KiB bo‘laklarda o‘qigan Python hashlib taqqoslashida CPU 0,62 s, RSS 21,30 MiB, p95 15,12 ms, tezlik 2245 MiB/s. Python tekshiruvi katalog himoyasi bo‘yicha soddaroq. CPU va RSS butun jarayonga, p95 va tezlik faqat skanga tegishli. SQLite, haqiqiy demo, kichik server va parser xarajati o‘lchanmagan.
- §14 ikkinchi bosqich ochiq. Keyingi qadamlar Python parserga uzatishdan avval ruxsat va xeshni qayta tekshirish, akkaunt va manba bo‘yicha ruxsatli sinxronlash, Tauri/React boshqaruvi va haqiqiy OS sinovlari. FACEIT va Steam integratsiyalari uchun tashqi qarorlar saqlanadi. Orqaga qaytishda CLI chaqiruvini to‘xtating, SQLite katalogini saqlang. Staging, jonli xizmatlar va Windows GPU sinovi bajarilmadi.
- Dastlabki PR CI da Ubuntu va macOS o‘tdi. Windows Clippy UTF-16 bo‘laklari va katalog yaratishdagi ortiqcha o‘zgaruvchanlikni ko‘rsatdi. Ikkalasi tuzatildi. Kirill va emoji qatnashgan yo‘l uchun Windows regressiyasi qo‘shildi. macOS da Windows MSVC targeti uchun alohida nusxada tizim SQLite bilan Clippy o‘tdi. Asosiy paket ichki SQLite bilan mahalliy Windows runnerda tekshiriladi.

### 2026-12-17 · Bitta demoni lokal Python parserga uzatish (§4.2, §5.2, §14)

- [Rust navbati PR CI](https://github.com/ikromovvv/demo/actions/runs/50059438791) to‘qqizta tekshiruvdan o‘tdi. Windows testida yo‘lni tuzishda yo‘qolgan `..` komponenti asl ko‘rinishida sinovga berildi. PR #34 mainʼga qo‘shildi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50065568434) alohida kuzatilmoqda.
- [parse-one](../agent/rust-core/README.md) aniq ko‘rsatilgan ishonchli Python muhitida bitta ishni bajaradi. Tarmoq yoki eski kuzatuvchi ishga tushirilmaydi. Jarayonlararo qulf, versiyali tayyorlik belgisi, papka ruxsati, identifikator, fayl holati va SHA-256 tekshiriladi. Parserga faqat xususiy nusxa beriladi. 25 soniyada ish muddati yangilanadi. Natija 4096 baytgacha, oltita maydon bilan cheklangan. SQLite’da natija va ish holati bitta tranzaksiyada yoziladi.
- Mustaqil ko‘rikdan so‘ng ishga tushmaydigan parser urinishni sarflamasligi, tekshiruv vaqtida ruxsat o‘zgarsa boshqa navbatdan ish olinmasligi, Ctrl+C va avariyadan keyingi tozalash tekshirildi. Keskin to‘xtashdan keyin nusxa keyingi status, scan yoki revoke chaqiruvigacha qolishi mumkin. Windows’da jarayonlar Job Object ichida ishga tushadi.
- Dockersiz macOS da 37 Rust testi, format, Clippy, release build va 38 Python testi o‘tdi. Windows MSVC uchun tizim SQLite bilan alohida nusxada Clippy o‘tdi. Sun’iy Python moduli bilan muvaffaqiyatli javob tekshirildi. O‘rnatilgan haqiqiy parser buzilgan faylni rad etdi. Lokal release CLI bilan noto‘g‘ri bajariluvchi fayl urinish hisobini 0 da qoldirdi, buzilgan demo esa bitta urinish sarfladi. Haqiqiy demo aniqligi, staging, jonli xizmat va Windows GPU sinovi ochiq.
- [Nusxalash o‘lchovi](../agent/rust-core/examples/measure_handoff.rs) 8 MiB sun’iy fayl, 40 nusxa, 3 ishga tushirish medianasi. SHA-256 bir xil. Rust CPU 0,22 s, maksimal RSS 3,77 MiB, p95 11,68 ms, 1072 MiB/s. Soddaroq Python hashlib tekshiruvida 0,22 s, 21,19 MiB, 8,19 ms, 1194 MiB/s. Rust kamroq xotira sarfladi. Raqamlar faqat faylni o‘qish, xeshlash va nusxalashga tegishli. Haqiqiy parser va server yuklamasi alohida o‘lchanadi.
- §14 ikkinchi bosqichi ochiq. Akkauntga bog‘langan ruxsatli sinxronlash, Tauri boshqaruvi va haqiqiy demo kerak. Eski CLI ga qaytishda parserni to‘xtating, status orqali vaqtinchalik nusxalarni tozalang va SQLite bazasini saqlang. Qo‘shimcha jadval eski navbat yozuvlarini o‘zgartirmaydi. Revoke barcha vazifa va xulosalarni o‘chiradi.

### 2026-12-17 · Rust agentini akkauntga ulash (§4.2, §5.2)

- [#35](https://github.com/ikromovvv/demo/pull/35) barcha 9 ta PR tekshiruvidan o‘tdi va main’ga qo‘shildi. #34 main tekshiruviga macOS runner berilmadi, yangi [main CI](https://github.com/ikromovvv/demo/actions/runs/50070293023) uning o‘rnini oldi.
- [Qurilma buyruqlari](../agent/rust-core/README.md#optional-device-pairing) HTTPS orqali bir martalik kod, akkaunt va qurilma tekshiruvi, kalitni yangilash va uzishni qo‘llaydi. Server faol akkauntni tekshiradi. Bir kodni faqat bir akkaunt tasdiqlashi mumkin. Limit kalit berishda ham tekshiriladi. Lokal tahlil va papkaga ruxsat alohida qoladi.
- Mustaqil ko‘rikdan so‘ng Windows uchun o‘rnatishga xos identifikator, sekin javobga umumiy vaqt chegarasi, mos kelmagan qurilmani uzmaslik regressiyalari qo‘shildi. Takroriy ko‘rikda bloklovchi xato qolmadi. Windows kalitlarining qurilmalar orasida ko‘chishi tizim siyosatiga bog‘liq.
- Dockersiz macOS, Rust format, Clippy, 57 test va release build o‘tdi. Vaqtinchalik PostgreSQL 18 va Redis bilan Django check, migratsiya tekshiruvi va 582 testdan 580 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. PostgreSQL qurilma sinovlari 11/11, jumladan parallel tasdiq va kvota. Tarmoq testlari lokal, kalitlar sun’iy. Haqiqiy OS ombori, staging, jonli login va Windows GPU hali tekshirilmagan.
- Ortga qaytish uchun avval unlink yoki sayt orqali qurilmani uzib forget-local ishlating. Baza migratsiyasi yo‘q. Keyin aniq tasdiq bilan shaxsiy xulosa yuborish, Tauri va avtomatik sinxronlash kerak.
- #36 Windows Clippy ko‘rsatgan platformaga xos shart soddalashtirildi. macOS’da parallel jarayon qulf deskriptorini meros olganda qulf darhol bo‘shatilishi uchun alohida regressiya qo‘shildi. Mustaqil qayta ko‘rik va toza build bilan 58 ta Rust testi o‘tdi. Sherikning FACEIT mobil yangilanishi ham saqlandi.

### 2026-12-17 · Bitta shaxsiy xulosani yuborish (§4.2, §5.2, §7.4)

- [sync-one](../agent/rust-core/README.md#send-one-private-summary) terminalda akkaunt, qurilma, server va oltita maydonni ko‘rsatadi. Faqat SEND tasdig‘idan keyin ruxsat, xulosa va akkaunt qayta tekshiriladi. Xom fayl va yo‘l yuborilmaydi. SHA-256 bir xil faylni aniqlashi mumkin. Yuborilgan so‘rovni ortga qaytarib bo‘lmaydi.
- Serverda 0028 migratsiyasi alohida shaxsiy jadval qo‘shadi. Akkaunt, xesh va parser versiyasi takroriy yozuvni cheklaydi. 4096 baytdan katta, takroriy yoki noma’lum maydonli so‘rov rad etiladi. Xulosa tekshirilmagan, reyting, AI va renderga ta’sir qilmaydi. O‘chirish va eksport faqat egasiga ochiq. Akkauntni o‘chirish va parallel yozish PostgreSQL tranzaksiyasida muvofiqlashtiriladi.
- Mustaqil ko‘rikdan o‘tdi. Dockersiz macOS toza build, Rust format, Clippy, 64 test va release build o‘tdi. Vaqtinchalik PostgreSQL 18 va Redis bilan Django check, migratsiya tekshiruvi, 594 testdan 592 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Sun’iy xulosa, ikki qurilmadan parallel yuborish va akkaunt o‘chirish tekshirildi.
- LOCAL_SUMMARY_SYNC_ENABLED=0 standart va ortga qaytish rejimi. Yozish to‘xtaydi, jadval, eksport va o‘chirish saqlanadi. Haqiqiy HTTPS, OS kalitlar ombori, saqlash muddati, real demo, avtomatik sinxronlash, Tauri, staging va Windows GPU alohida ochiq.
- [#36 PR CI](https://github.com/ikromovvv/demo/actions/runs/50071242823) 9/9 o‘tdi, main’ga qo‘shildi. ARM64 runner kechikishlari sabab keyingi PRlarda macOS Intel sinovdan o‘tkaziladi, main’da macos-latest saqlanadi. Qaytish uchun desktop-queue matritsasida uchinchi qiymatni macos-latest qiling.

### 2026-12-17 · Desktop oflayn boshqaruvi (§4.2, §5.2, §6)

- [Tauri va React oynasi](../apps/desktop/README.md) va CLI bitta Rust kutubxonasi orqali navbatni boshqaradi. Papkani OS dialogi ochadi. Interfeysga faqat sonlar, holat va tasodifiy ruxsat identifikatori chiqadi. Tilni tizimdan aniqlash va sakkiz tildan tanlash mumkin.
- Mustaqil ko‘rikdan so‘ng release build ichki UI bilan cheklangan. Ruxsat har bir demo ochilishidan oldin, keyin har 1 MiB yoki 50 ms o‘qishdan so‘ng tekshiriladi. Avvalgi oynadan tasdiq boshqa papkadagi navbatni o‘chirmaydi. Ikki SQLite ulanishi, katta faylda pauza, dialog va eskirgan javob regressiyalari qo‘shildi.
- Dockersiz macOS Rust 67 test, Tauri 4 test, format va Clippy, npm ci, TypeScript, 7 frontend testi va Vite build o‘tdi. Playwright 920×760 oynada native ulanishsiz holatni, 420×520 oynada sun’iy IPC bilan o‘zbekcha pauza, Escape, klaviatura fokusi va tasdiqni tekshirdi. Haqiqiy papka dialogi, Windows GPU, Linux oynasi, staging va imzolangan installer ochiq.
- [O‘lchov](../agent/rust-core/examples/measure_discovery.rs) 8 × 4 MiB, 40 skan, 3 martadan mediana. Oddiy skan va --check-grant bilan bir xil 4 ta noyob SHA-256. CPU 0,57 va 0,57 s, maksimal RSS 3,69 va 3,69 MiB, p95 14,43 va 14,76 ms, tezlik 2254 va 2235 MiB/s. Rust jarayoni o‘lchangan. Tauri oynasi, real disk va Python parser alohida qoladi.
- Ortga qaytishda oynani yoping, CLI va mavjud SQLite bazasini saqlang. Parser, akkaunt amallari va bitta tasdiqlangan xulosani yuborish CLI orqali bajariladi. Avtomatik sinxronlash, fon rejimi va xavfsiz yangilash hali ochiq.
- [#37 PR CI](https://github.com/ikromovvv/demo/actions/runs/50072761924) 9/9 o‘tdi va main’ga qo‘shildi. macOS ARM64 da ichki UI bilan optimallashtirilgan Tauri release build yaratildi. Yangi Windows CI ishi UI va native shellni birga yig‘adi.

### 2026-12-17 · Uzilgan renderlarni tiklash (§5.7, §11, §14)

- [GPU navbati](GPU_WORKER_RUNBOOK.md#recovering-disconnected-workers) uchta urinishdan keyin yangi ish bermaydi. Qurilma faqat o‘z egasining ishlarini tiklaydi. 3 va 15 daqiqalik chegaralar saqlandi. Umumiy tiklash tranzaksiyasi egani, keyin ishni qulflaydi. Kredit bir marta qaytadi. Yangi eksport avvalgi xato bilan birlashtirilmaydi.
- Mustaqil ko‘rik topgan takroriy bildirishnoma va sekin kanal muammolari tuzatildi. Ilova ichidagi xabar qaytarish bilan birga saqlanadi. Kanalga yetkazish Celery orqali, broker ishlamasa kafolatsiz. Eager rejimda tiklash tashqi xabar yubormaydi. Takroriy ko‘rikda bloklovchi xato qolmadi.
- Dockersiz PostgreSQL 18, operator uchun bo‘sh ClaimView.claim_job, har bir variantda 20 qizdirish va 300 ta chaqiruv, 3 ishga tushirish medianasi. Avval va keyin bir xil bo‘sh javob. SQL 5 → 1, Python CPU 1,254 → 0,099 ms/amal, jarayon maksimal RSS 85,28 → 83,52 MiB, p95 1,809 → 0,172 ms, tezlik 583 → 6929 amal/s. Birinchi o‘zgarishda p95 yomonlashgani sabab ishlar borligini alohida tekshirish qo‘shildi. Tarmoq, autentifikatsiya, PostgreSQL jarayoni CPU va haqiqiy GPU bu o‘lchovga kirmaydi.
- Ortga qaytishda claimni to‘xtatib API va Celery’ni birga oldingi versiyaga qaytaring. Qaytarilgan kreditga tegmang. Operator limiti, staging, haqiqiy qurilma va narx qarorlari qolgan.
- [#38 PR CI](https://github.com/ikromovvv/demo/actions/runs/50074290567) Windows Tauri build bilan 10/10 o‘tdi va main’ga qo‘shildi. #39 vaqtinchalik PostgreSQL va Redis bilan Django check, migratsiya tekshiruvi, 610 testdan 608 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Avvalgi operator heartbeat xato sinovi bo‘sh navbat uchun ham saqlandi.

### 2026-12-17 · Operator GPU navbatini cheklash (§5.7, §7.3, §7.5, §11, §14)

- [#39 PR CI](https://github.com/ikromovvv/demo/actions/runs/50075508737) 10/10 o‘tdi va main’ga qo‘shildi. [Operator yo‘riqnomasi](GPU_WORKER_RUNBOOK.md#limit-concurrent-operator-work) faol ishlar va ularga ajratilgan kreditlar chegarasini tushuntiradi. Haqiqiy narx yoki limit kiritilmadi. 0018 migratsiyasida eski ishlarning turi noma’lum qoladi. Faol eski ishlar operator limitiga kiradi.
- Ko‘rikdan so‘ng limit narxdan past, operator pauzada, noto‘g‘ri sozlangan yoki limit yoqilganida tokensiz bo‘lsa, mos shaxsiy agent xabari tekshiriladi. U bo‘lmasa kredit yechilmaydi. Vaqtincha bandlik yangi buyurtmani to‘xtatmaydi. Web va mobil ilova sakkiz tilda tushuntiradi. Operator va shaxsiy qurilma bir xil nom bilan ham bir-birining yangi ishini o‘zgartirmaydi. Mustaqil qayta ko‘rikdan o‘tdi.
- PostgreSQL 18 bilan sun’iy bitta joy va to‘rtta parallel so‘rovda 30/30 holatda bir ish olindi. ClaimView.claim_job uchun 10 qizdirish va 150 ta chaqiruv, 3 martadan mediana. Bo‘sh va to‘liq navbatda mos ravishda SQL 1 va 7, Python CPU 0,095 va 1,962 ms/amal, maksimal RSS 84,17 va 85,02 MiB, p95 0,161 va 2,528 ms, tezlik 6846 va 418 amal/s. Bu server ichidagi tekshiruv. GPU ishlashi, haqiqiy xarajat, staging va jonli xizmatlar baholanmadi.
- Ortga qaytishda ikkala limitni ham olib tashlang, nullable ustunni saqlang. Barcha nusxalar bir xil versiyaga o‘tmaguncha limitlarni yoqmang. §16 bo‘yicha limitlar, haqiqiy xarajat va SLA hali ochiq.
- Dockersiz vaqtinchalik PostgreSQL va Redis bilan Django check va migratsiya tekshiruvi o‘tdi. 631 testdan 629 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Web 146/146, mobil 161/161, TypeScript, til kataloglari va web production build o‘tdi. Haqiqiy GPU bilan narx va kechikish o‘lchanmadi.

### 2026-12-17 · TZ §14 hisobi va HUD ranglari (§5.7)

[GPU limitlari](https://github.com/ikromovvv/demo/pull/40) bo‘yicha [PR](https://github.com/ikromovvv/demo/actions/runs/50078482719) va [main](https://github.com/ikromovvv/demo/actions/runs/50107007986) tekshiruvlari o‘tdi. b3e6315 holatida 4-bosqichdagi GPU navbati va xarajatni cheklash bandi asosiy yechimlar qatoriga o‘tdi. 34 + 1 = 35/56 (62,5%). Ochiq yoki qisman bandlar 0–7 bosqichlar bo‘yicha 7, 0, 3, 0, 2, 1, 2, 6 — jami 21/56 (37,5%). Desktop oynasi va lokal navbat qo‘shildi, ammo birinchi OS uchun tarqatish, mos matchni topish va manbadan olish hali qisman. Hisob har bir bandga teng vazn beradi. §13.2 reliz dalillari alohida tekshiriladi.

- Web va mobil shablonlar ikkita qo‘shimcha rang juftini saqlaydi. Rang narxni o‘zgartirmaydi. Maxsus rang so‘ralganda bitta agent barcha sozlamalarni qo‘llashi kerak. Oddiy eksportda avvalgi kalit saqlanadi.
- Avval API, keyin 0.6.0 agent va mijozlarni yangilang. Ortga qaytishda yangi rangli so‘rovlarni to‘xtating. Navbatdagi rangli ishlarni mos agent bilan yakunlang yoki kreditni qaytarish tartibini qo‘llang. Shundan keyin API’ni qaytaring.
- Lokal web 147/147, mobil 164/164, TypeScript, sakkiz til kataloglari va web production build o‘tdi. Render agenti 66/66, jumladan 4:3, 9:16 va 1:1 uchun sintetik PNG tekshiruvlari o‘tdi. Windows GPU, haqiqiy mobil qurilma va staging ochiq. Logo, intro va outro shablonlari qolgan.
- Vaqtinchalik PostgreSQL 18 va Redis bilan 633 ta testdan 631 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Django va migratsiya tekshiruvlari o‘tdi. Mustaqil ko‘rikdan so‘ng mobil videolar ro‘yxatiga rang nomi qo‘shildi va qayta tekshirildi.

### 2026-12-17 · Saqlanadigan kirish, yakun va matnli logo (§5.7, §14)

- [#41 tekshiruvlari](https://github.com/ikromovvv/demo/actions/runs/50110520441) 10/10 o‘tdi va 38dd846 bilan main’ga kirdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50111997727) alohida kuzatiladi.
- Web va mobil shablonlar HUDdan mustaqil yozuvlar va monogrammani saqlaydi. API narxni saqlaydi, matnni imzolangan taklifga bog‘laydi va kredit yechishdan oldin bitta mos agentni tekshiradi. Matn FFmpeg buyrug‘iga va agent statistikasiga yozilmaydi. Agent 0.7.0 PNG qatlamlarini mavjud kodlash jarayoniga qo‘shadi.
- Ko‘rikda topilgan shrift va nishon muammolari tuzatildi. Barcha manbalarning yozuvi yuklab olishdan oldin tekshiriladi. Qisqa 1:1 va 4:3 sintetik videoda nishon ochiq. 4:3 sinovida HUD va musiqa bilan audio namunalari teng, davomiylik bir kadr aniqligida saqlandi. Lokal render 72/72, web 148/148, mobil 168/168, sakkiz til kataloglari, TypeScript va web production build o‘tdi.
- API, agent va mijozlarni shu tartibda chiqaring. Ortga qaytishda avval yangi yozuvli buyurtmalarni to‘xtating. Navbatni mos agentlar bilan tugating yoki kreditlarni qaytaring, so‘ng API versiyasini qaytaring.
- §14 hisobi 35/56. Rasmli logo ochiq bo‘lgani uchun maxsus shablonlar qisman bajarilgan. [Windows sinovi](HOME_PC.md#kirish-va-yakun-yozuvlari), haqiqiy telefondagi interfeys va staging alohida qoladi.
- Dockersiz PostgreSQL 18 va Redis bilan Django check, migratsiya tekshiruvi va 636 sinovdan 634 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Qayta ko‘rikda to‘siq qolmadi.

### 2026-12-17 · Bir rangli rasmli logo (§5.7, §14)

- [#41 main](https://github.com/ikromovvv/demo/actions/runs/50111997727) tekshiruvi o‘tdi. [#42 PR](https://github.com/ikromovvv/demo/actions/runs/50112475411) kirish va yakun yozuvlari hamda monogrammani qo‘shdi.
- Web foydalanuvchi tanlagan PNG’ni qurilmaning o‘zida 48×48 bir rangli belgiga aylantiradi. Mobil muharrirda 16×16 katakka chiziladi. Operatorga rang va 288 baytli niqob boradi. API va agent fayl ochmaydi. Narx o‘zgarmaydi. Bir agent barcha imkoniyatlarga ega bo‘lishi kerak. Shablonda matnli yoki rasmli logo saqlash mumkin.
- Ko‘rikdan keyin tasdiqlanmagan rasm bilan shablonni saqlash bloklandi. Chrome’da mahalliy sinov sahifasida 390×844 o‘lchamda PNG tanlash, monogrammani almashtirish, logoni olib tashlash va buzilgan faylni rad etish tekshirildi. Mobil saqlash xatosida eski nusxa saqlanadi. Oxirgi shablon o‘chirilganda ikkala to‘plam ham tozalanadi. Bu holat xotiradagi sinov omborida tekshirildi.
- 300 satrli sun’iy ro‘yxatni Python JSON formatiga o‘tkazish, 30 qizdirish va 600 takror. Oddiy va har satrda alohida logoli variantlarda hajm 17 591 va 139 391 bayt, CPU 0,083 va 0,331 ms, p95 0,095 va 0,408 ms, tezlik 11 914 va 2 977 ro‘yxat/s, maksimal RSS 18,42 va 18,97 MiB. Qo‘shimcha maydon hajmi o‘lchandi. Bu API, baza, tarmoq yoki GPU tezligini anglatmaydi.
- Chiqarishda avval API, keyin 0.8.0 agent va mijozlar yangilanadi. Orqaga qaytishda yangi logoli buyurtmalarni to‘xtating va navbatdagilarni tugating yoki kreditlarni qaytaring. Mobil ilovani eski versiyaga qaytarishdan oldin yangi saqlash formatini o‘qish imkonini saqlang. Eski ilova yangi bo‘lingan shablonlarni o‘qimaydi.
- §14 dagi maxsus shablonlar uchun asosiy yechim mavjud. #43 main’ga qo‘shilganda hisob 36/56 (64,3%), qisman yoki ochiq 20/56 (35,7%). 4-bosqichda 3D xarita qisman qoladi. Logo bir rang bilan cheklangan. Haqiqiy Windows GPU, telefon, SecureStore, staging va jonli xizmatlar alohida tekshiriladi.
- Mahalliy PostgreSQL 18 va Redis bilan 639 testdan 637 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya va Django tekshiruvlari, mobil 172/172, web 151/151, TypeScript, web build, sakkiz til va agent 76/76 o‘tdi. FFmpeg bilan sintetik 4:3, 9:16 va 1:1 hamda 4K uchun logo joylashuvi tekshirildi. Mustaqil qayta ko‘rikda to‘siq qolmadi.

### 2026-12-17 · Demo, replay va MP4 hajmi (§7.4, §14)

- Web va mobil akkauntda sakkiz tilda har tur bo‘yicha son, ma’lum hajm va o‘lchanmagan fayllar ko‘rsatiladi. Demo fayli saqlangan yuklovchilarga, replay har bir tegishli yuklovchiga, tayyor MP4 faqat buyurtmachiga hisoblanadi. Replay qiymati ixcham JSON’ning UTF-8 hajmi. Diskdagi jismoniy sarf boshqacha bo‘lishi mumkin.
- Eski storage javobi saqlandi. Yangi limitlar faqat ko‘rsatish va 80% dan boshlab ogohlantirish uchun. Musbat xavfsiz butun bayt qiymati berilmasa limit belgilanmaydi. Yangi cheklov yoki avtomatik o‘chirish yo‘q. §14 da 36/56 asosiy yechim. Majburiy limitlar, Team, narx va saqlash siyosati ochiq.
- PostgreSQL 18 va Redis bilan sun’iy 1 hamda 300 ta match hisobida so‘rovlar soni 4 dan 6 ga chiqdi va hajmga bog‘liq o‘smadi. Fayl va replay tarkibi olinmadi. Uch takrorda eski maydonlar xeshi bir xil. Har takrorda 5 ta qizdirish va 60 ta GET ishlatildi. 300 ta matchda p95 medianasi 2,83 dan 4,26 ms ga, Python CPU 1,34 dan 2,09 ms ga o‘zgardi. Tezlik 502 dan 291 so‘rov/s ga tushdi, RSS ikkala holatda 93 MiB atrofida. Bu lokal o‘lchov.
- Chrome’da 390×844 oynada sinov javobi bilan ogohlantirish, noma’lum hajm va limitsiz tur gorizontal siljishsiz ko‘rindi. Haqiqiy telefon, staging va production sinovi ochiq.
- Lokal web 155/155, mobil 175/175, katalog 6/6, TypeScript va web build o‘tdi. PostgreSQL 18 va Redis bilan 647 testdan 645 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Migratsiya va Django tekshiruvlari o‘tdi. Eski yozuvchi holati va tiklash sinovi qayta ko‘rib chiqildi.

#### §7.4 · Replay hajmini yangilash va ortga qaytish

Avval barcha tahlil yozuvchilarini, jumladan sinxron tahlil va takroriy vazifalarni to‘xtating va joriy ishlar tugashini kuting. 0019 migratsiyasini qo‘llang. Barcha yozuvchilarni hajmni saqlaydigan versiyaga yangilang. Keyin API, web va mobilni chiqaring va tahlilni yoqing. Bir vaqtning o‘zida eski va yangi yozuvchilar ishlamasin.

Qaytishda avval mijozlar va API’ni oldingi versiyaga qaytaring. Ustunni va hajm hisoblaydigan yozuvchilarni saqlang. Eski yozuvchi ishlagan bo‘lsa, keyingi yangilashda barcha yozuvchilar to‘xtatilgan paytda, hisoblagichlarni yoqishdan oldin, services/core-api ichidan quyidagi buyruq bilan eskirgan bo‘lishi mumkin bo‘lgan barcha o‘lchovlarni bekor qiling.

```sh
python manage.py shell -c 'from matches.models import MatchPositions; print(MatchPositions.objects.filter(size_bytes__isnull=False).update(size_bytes=None))'
```

Bu katta bazada yozuvlarni qulflaydi va WAL yukini oshiradi. Texnik xizmat vaqtini tanlang. Demo, replay tarkibi va MP4 saqlanadi. Qayta tahlilgacha hajm noma’lum ko‘rinadi.

### 2026-12-17 · Bir raundning koordinatalarini o‘qish (§5.6, §11, §14)

- [#42 main](https://github.com/ikromovvv/demo/actions/runs/50113683733) va [#43 PR](https://github.com/ikromovvv/demo/actions/runs/50114093048) o‘tdi. #43 bilan §14 asosiy yechimlar soni 36/56. Ushbu tezlashtirish mavjud 2D va 3D replayga tegishli. Hisob o‘zgarmaydi.
- Yangi tahlilda xarita chegaralari barcha raundlar asosida bir marta hisoblanadi. API avval ko‘rish huquqini tekshiradi. PostgreSQL tanlangan raund, voqealar, qadam va chegaralarni Python’ga beradi. Eski satrlarda to‘liq JSON o‘qiladi. Qayta tahlil majburiy emas. Orqaga qaytishda eski API va workerni ishlatish mumkin, yangi kalit eski kodga xalaqit bermaydi.
- [Sinov skripti](../scripts/bench-replay.py) vaqtinchalik bo‘sh PostgreSQL 18 va alohida Redis bilan ishlatildi. Har variant uchun alohida jarayonda 30 raund × 10 o‘yinchi × 240 namuna, 3 qizdirish va 20 ta GET, uch marta takrorlandi. 9 ta sinovda javoblarning kanonik SHA-256 qiymati bir xil, 20 ta javob jami 1 071 297 bayt, so‘rovga 4 ta SQL.
- Uch martalik natijalar medianasi quyida. RSS test ma’lumotini yaratishni ham qamraydi. PostgreSQL CPU ps orqali taxminan o‘lchandi. Haqiqiy tarmoq, diskdan o‘qilgan baytlar va ko‘p mijozli staging tekshirilmadi.

| Variant | Python CPU ms | PG CPU ms | RSS MiB | p95 ms | so‘rov/s |
|---|---:|---:|---:|---:|---:|
| 1ea091b | 41,812 | 14,5 | 285,69 | 62,754 | 17,04 |
| JSON maydonlarini bevosita olish | 5,455 | 11,5 | 122,25 | 26,001 | 52,03 |
| Yakuniy ichki so‘rov | 5,116 | 3,5 | 122,36 | 14,414 | 103,56 |

- Oraliq natijani MATERIALIZED bilan saqlash alohida tajribada p95 ni 24,465 dan 50,496 ms ga oshirdi. Yakuniy variantda bunday saqlash ishlatilmaydi. PostgreSQL yangilansa reja va vaqtni qayta o‘lchang.
- Yakuniy SQL bilan vaqtinchalik PostgreSQL 18 va Redis’da Django va migratsiya tekshiruvlari o‘tdi. 643 testdan 641 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. SQLite analytics va heatmap testlaridan 18 tasi o‘tdi, 3 tasi o‘tkazib yuborildi. SQL va sinov skripti mustaqil qayta ko‘rikdan o‘tdi. Staging va jonli demo alohida qoladi.

### 2026-12-17 · 3D replay va vaqt chizig‘i (§5.6, §14)

- [#44 PR](https://github.com/ikromovvv/demo/actions/runs/50115501824) replay serverini tezlashtirdi. Web’da kamera o‘lchami raunddagi koordinatalar va oyna nisbatiga moslanadi. Yozilgan balandliklar 128 birlikli, 32 birlik balandlik qatlamlaridagi 2 048 tagacha katak bilan ifodalanadi. Kataklar tirik o‘yinchilar qayd etilgan joylarni ko‘rsatadi. Bir xil gorizontal joyda turli balandliklar saqlanadi. Ular bino yoki devor haqidagi ma’lumot emas.
- Kill, granata va bomba voqealariga klaviatura bilan o‘tish mumkin. Ko‘rikda topilgan oxirgi namunadan keyingi bomba va tor oynadagi kamera xatolari tuzatildi. Haqiqiy vaqt belgisi bo‘yicha voqea ko‘rsatiladi, namuna oralig‘idan tashqarida o‘yinchi joylashuvi chizilmaydi.
- Chrome’da alohida sinov sahifasi va sun’iy ikki qavatli raund ishlatildi. 390×844 oynada ikkala nom ko‘rindi. Ikkinchi raund javobi kechikkanida uchinchi raund saqlandi. Oxirgi koordinata 1060 bo‘lgan sinovda klaviatura bilan 1190 dagi zararsizlantirishga o‘tildi. Dastlabki 250 ms dan keyin 1,1 s pauzada takroriy WebGL chizish qayd etilmadi. Kontekstni majburan uzib qayta uringanda bitta canvas tiklandi.
- Qaytishda web buildini avvalgi versiyaga qaytaring. 2D replay va API mosligi saqlanadi. §14 hisobida 36/56 asosiy yechim saqlanadi. §16.6 bo‘yicha haqiqiy demo bilan aniqlik, ruxsatli xarita geometriyasi, o‘yinchining haqiqiy ko‘rish burchagi va Windows GPU ochiq.
- Lokal tekshiruvda web 164/164, katalog tekshiruvlari 6/6, TypeScript va production build o‘tdi. [#43 main CI](https://github.com/ikromovvv/demo/actions/runs/50115313454) muvaffaqiyatli yakunlandi. #44 PR’da FFmpeg paketlarini yuklash 10 daqiqalik chegaraga yetdi. Faqat shu vazifa qayta bajarilgach barcha tekshiruvlar o‘tdi.

### 2026-12-17 · MP4 eksporti va saqlash limiti (§7.4)

- [#46 main CI](https://github.com/ikromovvv/demo/actions/runs/50119743799) #45 va #46 birlashgan holatda o‘tdi. #45 ning alohida main CI jarayonini keyingi push to‘xtatdi. Ikkala PR barcha tekshiruvlardan o‘tdi.
- MP4 nazorati standartda o‘chiq. Sozlangan tarif uchun yangi buyurtma, takroriy urinish va yangi montaj bahosida bo‘sh joy tugagan yoki o‘lchov yetishmasa, kredit olinmasdan 400 qaytadi. Mavjud buyurtma qayta ishlatiladi. Navbatdagi ishlar joyni oldindan band qilmaydi.
- Yuklashda avval egasi, keyin ish qulflanadi. Agent va egasi qayta tekshiriladi. Faqat buyurtmachining tayyor fayllari hisoblanadi. Aniq limitga teng hajm qabul qilinadi. Joy yetishmasa yoki eski o‘lchov noma’lum bo‘lsa 409 qaytadi. Ish yakunlanadi, kredit bir marta qaytariladi va fayl yozilmaydi. Oldingi videolar o‘chmaydi.
- Avval API’ni STORAGE_MP4_ENFORCE=0 bilan yangilang. Eski agentlarni to‘xtating, joriy ishlar tugashini kuting va shaxsiy hamda operator agentlarini 0.8.1 yoki keyingi versiyaga yangilang. Web va mobil mijozlarni yangilang. Eski agentlar ishlayotgan muhitda cheklovni yoqmang.
- services/core-api ichida `python manage.py backfill_mp4_sizes --limit 100` saqlash tizimidan faqat o‘lchamni tekshiradi. Natijani ko‘rib, yozish uchun xuddi shu buyruqqa `--apply` qo‘shing. Bitta akkaunt uchun `--user-id` va sahifalashda `--after-id` bilan last_id qiymatini bering. has_more tugaguncha davom eting. failed va skipped yozuvlarini tekshiring, tuzatgach avvalgi kursordan qaytaring. Noma’lum o‘lchamli foydalanuvchi uchun yangi eksport bloklanadi.
- Faqat tasdiqlangan tariflarga STORAGE_MP4_FREE_BYTES yoki STORAGE_MP4_PRO_BYTES uchun musbat butun bayt qiymatini kiriting. Bo‘sh va yaroqsiz qiymatlar cheklov qo‘ymaydi. Avval sinov muhitida STORAGE_MP4_ENFORCE=1 bilan tekshiring. Xatoda yoki eski agentga qaytishdan oldin uni 0 ga qaytarib API jarayonlarini qayta ishga tushiring. Migratsiya talab qilinmaydi.
- PostgreSQL 18 da egasi qulflangandan keyingi hajm tekshiruvi uch marta, 5 ta qizdirish va 200 ta chaqiruv bilan sinaldi. Cheklov o‘chiq bo‘lsa qo‘shimcha SQL yo‘q. Yoqilganda 1 va 300 ta MP4 uchun bittadan SQL, p95 medianasi 0,43 va 0,48 ms. 300 ta faylda Python CPU 0,29 ms, RSS 85,88 MiB, soniyasiga 2 483 tekshiruv. Bu o‘lchov tarmoq orqali fayl yuklash va qulf kutishni qamramaydi.
- Lokal sinovda 10 bayt joyga ikkita parallel 6 baytli video yuborildi. Bittasi saqlandi va bittasining krediti qaytdi. Windows’da fayl bandligi va Ctrl+C sun’iy takrorlandi. Agent yakunlangan ishni qayta navbatga qo‘ymaydi. Haqiqiy GPU, mobil qurilma, obyekt ombori, staging va jonli xizmatlar ochiq. Replay uchun foydalanuvchilar kesimida ruxsat, Team va aniq tariflar ochiq. §14 hisobi 36/56.
- Yakuniy lokal PostgreSQL 18, Redis va Go heatmap bilan 658 testdan 657 tasi o‘tdi, bittasi o‘tkazib yuborildi. Keyingi ikkita qo‘shimcha holat bilan MP4 bo‘limi PostgreSQL’da 8/8. Dastlabki montaj sinovidagi ortiqcha round_number olib tashlandi. Web 170/170, mobil 176/176, katalog 6/6, TypeScript, web build, agent 78/78, yordamchi skriptlar 13/13, Go test va vet, Django va migratsiya tekshiruvlari, vaqtinchalik bazada backup va tiklash o‘tdi. Mustaqil qayta ko‘rikda to‘siq qolmadi.

### 2026-12-17 · Har bir akkaunt uchun replay ruxsati (§7.3–7.4, §14)

- [#47 PR tekshiruvlari](https://github.com/ikromovvv/demo/actions/runs/50121418200) o‘tdi va 7b25a52 bilan main’ga kirdi. Avvalgi demo hajmi, AI oylik budjeti va render kreditlariga alohida MP4 limiti hamda replay ruxsati qo‘shildi. Replay o‘zgarishi main’ga kirganda 7-bosqichning saqlash va foydalanish kvotalari uchun asosiy yechim mavjud bo‘ladi. §14 bo‘yicha 37/56 (66,1%) asosiy yechim, 19/56 (33,9%) qisman yoki ochiq. Har bir band teng vaznli. §13.2 reliz qarori, barcha xizmatlar bo‘yicha to‘liq sarf tarixi, tariflar, Team va saqlash muddatlari alohida ochiq.
- Yangi akkauntga replay berishda demo va egalar ID tartibida qulflanadi. Tayyor replay hajmi import vaqtida, yangi replay hajmi esa tahlil saqlanayotgan tranzaksiyada hisoblanadi. Eski hajm noma’lum bo‘lsa, nol deb olinmaydi. Joy yetmasa faqat shu akkauntga replay, issiqlik xaritasi va granata koordinatalari berilmaydi. Match statistikasi, iqtisod va boshqa egalar saqlanadi. Coach cheklangan replaydan granata dalillarini olmaydi. Web va mobil ilovada sakkiz tilda sabab ko‘rsatiladi.
- Avval berilgan ruxsatlar qayta tahlilda saqlanadi va replay kattalashsa hisoblangan sarf limitdan oshishi mumkin. Barcha akkauntlarga ruxsat berilmagan holatda ham umumiy tahlil bazada saqlanadi. Jismoniy disk uchun alohida monitoring va saqlash siyosati kerak.
- 0019 dan so‘ng 0020 migratsiyasini qo‘llang. Bazadagi standart qiymatlar eski yozuvchilarga mos. API, tahlil va import workerlarini, web va mobil ilovalarni yangilang. Eski jarayonlar tugamaguncha STORAGE_REPLAY_LINK_ENFORCE=0 qolsin. Faqat tasdiqlangan tarifda STORAGE_REPLAY_FREE_BYTES yoki STORAGE_REPLAY_PRO_BYTES berilgach sinov muhitida STORAGE_REPLAY_LINK_ENFORCE=1 ni tekshiring. Bo‘sh va yaroqsiz qiymatlarda cheklov qo‘yilmaydi.
- Ortga qaytishda avval barcha jarayonlarda bayroqni 0 ga qaytaring, ustunlarni saqlang. Avvalgi rad javobini qayta baholash uchun egasi xuddi shu demoni qayta yuklaydi. Avtomatik import boshqa egalar ruxsatini o‘zgartirmaydi. Eski backendga to‘liq qaytilsa u replay ruxsatlarini tekshirmaydi. Yangi versiyaga qaytganda eski yozuvchilar davrida yaratilgan bog‘lanishlar va kutayotgan ruxsatlarni tekshiring.
- PostgreSQL 18 da uch takrorda 5 ta qizdirish va 200 ta tekshiruvdan so‘ng tayyor replayga ruxsatni hisoblash p95 medianasi 1 ta match bilan 0,90 ms, 300 ta bilan 1,24 ms bo‘ldi. 300 ta matchda Python CPU 0,54 ms, RSS 86,41 MiB va soniyasiga 928 tekshiruv. Parallel testlar paytida p95 3,76 ms bo‘ldi. Qulf kutish va fayl yuklash bu o‘lchovga kirmaydi. Bayroq o‘chirilganda ruxsatni hisoblash uchun qo‘shimcha SQL yo‘q, yoqilganda ikkita so‘rov. Guruhli importda replay JSON olinmaydi.
- Lokal PostgreSQL 18, Redis va Go bilan 677 testdan 676 tasi o‘tdi va bittasi o‘tkazib yuborildi. Bir vaqtdagi ikki import, ikkita yangi tahlil, eski yozuvchi, issiq kesh va qayta ruxsat sinovlari o‘tdi. Django va migratsiya tekshiruvi, web 171/171, mobil 177/177, kataloglar 6/6, TypeScript va web build o‘tdi. Mustaqil ko‘rikdan o‘tdi. Mijoz sinovlarida sun’iy API javoblari ishlatildi. Haqiqiy demolar, Windows GPU, telefon, staging va jonli FACEIT ochiq.

### 2026-12-17 · Operator render navbatida kutish va Team ruxsati (§7.1–7.5, §14)

- [#48 PR](https://github.com/ikromovvv/demo/actions/runs/50123042749) barcha 10 ta tekshiruvdan o‘tdi va 0cac527 bilan main’ga kirdi. #47 main tekshiruvida macOS kutayotgan paytda yangi push avvalgi jarayonni to‘xtatdi. Chrome’da 390×844 oyna va sun’iy 403 javoblari bilan o‘zbekcha 2D, 3D, issiqlik va granata xabarlari tekshirildi. Gorizontal siljish kuzatilmadi.
- Umumiy navbatda avval agent imkoniyati va bo‘sh kredit sig‘imi tekshiriladi. Kutish chegarasidan o‘tgan mos ishlar kelish tartibida olinadi. Qolganlar eksportning tanlangan ustuvorligi, keyin Team, Pro va Free, so‘ng yaratilgan vaqti va ID bo‘yicha saralanadi. Shaxsiy qurilma navbati avvalgidek ishlaydi. Mos qurilma yoki yetarli bo‘sh sig‘im bo‘lmasa ish 24 soatda kreditni qaytarish tartibiga tushishi mumkin.
- billing 0002 migratsiyasini qo‘llang. Akkaunt va jamoa a’zoligini o‘chira oladigan barcha jarayonlarni yangilang. Keyin sinov muhitida RENDER_QUEUE_AGING_SECONDS qiymatini 1 dan 86 399 soniyagacha tanlang. 0 va yaroqsiz qiymatlar eski tartibni saqlaydi. Standart qiymat 0. Dastlabki ko‘rikda 24 soatdan katta chegara muammosi topildi va chegaraviy test bilan tuzatildi.
- Faqat superuser Django admin orqali TeamRenderGrant yaratadi. Aniq a’zolik, akkaunt va amal qilish muddati tekshiriladi. Ruxsat bekor qilinsa, muddati o‘tsa yoki a’zo jamoani tark etsa imtiyoz tugaydi. Qayta qo‘shilish eski huquqni tiklamaydi. Bu ruxsat shu a’zoning operator navbatiga tegishli. Shaxsiy tarif, UHD, kreditlar, reklama, to‘lov va jamoaning boshqa a’zolari o‘zgarmaydi. GET /api/v1/billing javobida operator_queue_tier faqat joriy foydalanuvchi uchun beriladi.
- Ortga qaytishda avval RENDER_QUEUE_AGING_SECONDS=0 qiling. TeamRenderGrant yozuvlari mavjud ekan, bog‘langan yozuvlarni o‘chirishni biladigan backend saqlansin. Eski versiyaga to‘liq qaytishdan oldin ruxsatlar va migratsiyani tiklash rejasini tekshiring. Hech qanday real ruxsat yoki to‘lov yaratilmagan.
- Vaqtinchalik PostgreSQL 18 va Redis bilan umumiy operatorning render ishini olishi uch marta sinaldi. Har safar 5 ta qizdirishdan keyin 40 ta so‘rov. 100 ta Free akkaunt, 300 ta ish, imtiyozsiz bir xil javob xeshlari. Kutish chegarasi 0 va 600 soniya bo‘lganda median p95 mos ravishda 6,69 va 11,50 ms, Python CPU 3,33 va 4,13 ms, RSS 93,08 va 93,23 MiB, tezlik 162 va 93 so‘rov/s. SQL ikkala holatda ham 7 ta, bo‘sh navbatda 1 ta. Bu o‘lchovga GPU ishlovi kirmaydi.
- §14 bo‘yicha 37/56 asosiy yechim. Team uchun boshqa huquqlar, tariflar va qolgan navbatlar bo‘yicha adolatli taqsimot qisman yoki ochiq. Haqiqiy operator, GPU, staging va jonli xizmatlar tekshirilmagan.
- Mustaqil qayta ko‘rik va Django migratsiya tekshiruvi o‘tdi. Lokal PostgreSQL 18, Redis va Go bilan 690 testdan 689 tasi o‘tdi, bittasi o‘tkazib yuborildi. Ikkita parallel agent qulflangan eski ishni o‘tkazib, ikkita alohida ishni oldi. Ruxsatsiz a’zolik almashinuvi, muddat, bekor qilish va qayta qo‘shilish sinovdan o‘tdi.

## 2026-12-17 · §14 · Mustaqil tekshiruvlar

- [19 ochiq band](OPEN_REQUIREMENTS.md) uch guruhga ajratildi. Manbalar va sinovlarda 10 ta, desktop, replay va mobilda 3 ta, AI va xizmatlarda 6 ta. 37/56 bandda asosiy yechim bor. Quyidagi vositalar yakuniy qabul dalilini tayyorlashga yordam beradi.
- 5-band uchun parser endi bir demo yoki bir o‘yinchi ko‘rsatkichini takror hisoblamaydi. Natija manba va versiya bo‘yicha jamlanadi. Faqat muvaffaqiyatli stdout hisobotini ulashing. stderr va demo fayllari lokal qoladi. 14-band uchun AI javoblarini model nomini ochmasdan baholash va ekspertlar fikrini taqqoslash mumkin. Qayta eksport avvalgi paket va indeksni saqladi.
- 11-band uchun Rust yordamchi dasturi ishonchli kalit bilan imzolangan Windows manifesti, versiya, arxitektura, amal muddati va paket xeshini tekshiradi. Paket yuklanmaydi va o‘rnatilmaydi. Sinov kaliti vaqtinchalik. Avtomatik yangilash o‘chiq. Ortga qaytishda ushbu ixtiyoriy buyruqlarni ishlatishni to‘xtating. Migratsiya yo‘q.
- Lokal Rust 73, parser 66, AI SQLite 85 va desktop JS 7 ta testdan o‘tdi. Rust format, Clippy va desktop frontend build o‘tdi. [#49 CI](https://github.com/ikromovvv/demo/actions/runs/50125658199) da 9 ta ish o‘tdi, macOS navbatda. Windows Tauri build CI’da tekshiriladi. Staging, GPU, real demo, sakkiz tildagi ekspert baholari va ishonchli tarqatish ochiq.
- Uchta kamchilik tuzatildi. Mustaqil qayta ko‘rikda 41 ta test o‘tdi.

## 2026-12-17 · §7.2 va §14 · Pro obunasi

- Obuna muddatini uzaytirish, bekor qilish va tugatish avval akkauntni, so‘ng obunani qulflaydi. Takroriy to‘lov hodisasi ikkinchi marta muddat qo‘shmaydi. Boshqa akkaunt yoki summa bilan kelgan takroriy hodisa rad etiladi. Yangi refund hodisasi ham Pro bermaydi.
- Promo kodi va admin amallari tekshirildi. Ma’murdagi bevosita obuna tahriri yopildi. Muddat qo‘shish uchun o‘zgartirish huquqi kerak. Akkaunt bloklangan bo‘lsa, avvalgi sessiya orqali promo va bekor qilish amallari bajarilmaydi.
- Mustaqil qayta ko‘rik o‘tdi. PostgreSQL 18 va Redis bilan 37/37, SQLite bilan 32/37 test o‘tdi. Beshta parallel yozuv sinovi PostgreSQL talab qiladi. Django check va migratsiya tekshiruvi o‘tdi.
- Migratsiya yo‘q. Chiqarishda avval eski API va muddat tekshiruvchi workerlarni to‘xtating. Ortga qaytishda yangi yozuvlarni vaqtincha to‘xtatib, obuna muddatlarini tarix bilan solishtiring. Tasdiqlangan operatsiyalar tarixini saqlang.
- Provayder ulanmagan. Akkaunt o‘chirilganda to‘lov identifikatori ham o‘chadi. Jonli integratsiyadan oldin saqlash qoidasi, pul qaytarish, webhook imzosi va staging sinovi kerak.
- [#50](https://github.com/ikromovvv/demo/pull/50) d9e0959 bilan main’ga qo‘shildi. PR uchun 10/10 tekshiruv o‘tdi. #49 main tekshiruvida macOS ARM uchun GitHub runner ajratilmadi. Yangi main tekshiruvi alohida kuzatiladi.

## 2026-12-17 · §14 · Demo mavjudligi va aralash API yuklamasi

- 4-bandga [oflayn hisobot](../scripts/DEMO_AVAILABILITY.md) qo‘shildi. Muvaffaqiyatli yuklash va aniq yo‘qlik orasidagi vaqt alohida ko‘rsatiladi. Metadata, ruxsat rad etilishi, vaqtinchalik muammo va havola muddati demo o‘chirilganini isbotlamaydi. Chegaralar va maxfiylik tekshirildi. 20 ta yordamchi test o‘tdi. Manbalarning haqiqiy saqlash muddati noma’lum.
- 19-band uchun PostgreSQL 18 da `DEMOLENS_MIXED_LOAD_ROUNDS=40 python manage.py test matches.test_mixed_load` buyrug‘i bilan 4 ta sun’iy akkaunt sinaldi. 1 va 4 oqimning har birida 640 tadan so‘rov. HTTP xatolari va turlicha javob xeshlari 0 ta. Begona demo, replay va heatmap himoyasi hamda yuklamadan keyingi tekshiruv o‘tdi.
- 1 va 4 oqimda mos ravishda 209,8 va 251,94 so‘rov/s, Python CPU 2,63 va 3,11 ms/so‘rov. Jarayonning eng yuqori RSS qiymati 116,91 va 117,48 MiB. Demo holati p95 6,16 va 13,85 ms, tarif huquqlari 17,31 va 44,16 ms, replay 10,69 va 30,45 ms, heatmap 9,10 va 24,66 ms. Lokal Django test mijozi va qizdirilgan LocMem kesh ishlatildi. Haqiqiy tarmoq, Redis va cheklangan serverda alohida o‘lchash kerak.
- #50 va #51 birgalikda lokal PostgreSQL, Redis va Go bilan 711 testdan 710 tasidan o‘tdi, bittasi o‘tkazib yuborildi. Yangi vositalar mustaqil qayta ko‘rikdan o‘tdi. Ortga qaytish uchun test va yordamchi buyruqni CI’dan olib tashlash kifoya. Ilova yoki baza sxemasi o‘zgarmaydi.

### 2026-12-17 · Tarif huquqlarini o‘qish tezligi

- [#51](https://github.com/ikromovvv/demo/pull/51) e8e1095 bilan main’ga qo‘shildi. PR uchun 10/10 tekshiruv o‘tdi. #50 main tekshiruvi yangi push kelganda bekor bo‘ldi.
- Tarif, kredit va sarf hisoboti uchun 6 o‘rniga 2 SQL so‘rovi ishlaydi. 1 va 300 ta replay yozuvida so‘rovlar soni bir xil. Media hajmi, kalitlar va webhooklar mustaqil hisoblanadi. AI xarajati avvalgi funksiya bilan olinadi. Limitni tekshiruvchi yozuvlar o‘zgarmadi. SQLite’da 11 ta test o‘tdi.
- PostgreSQL 18 da eski va yangi kodni navbatma-navbat uch martadan tekshirdik. Har bir variant uchun sinovda 640 tadan 1 va 4 oqimli so‘rov, jami 7 680 ta. HTTP xatosi va javob xeshi farqi kuzatilmadi. Har uchta juftlikda ham p95 pasaydi va tezlik oshdi. Quyida har uch o‘lchovning medianasi keltirilgan. Lokal mashina yuki o‘zgarib turdi.
- 1 oqimda tarif p95 6,26 → 2,01 ms, aralash tezlik 370 → 575 so‘rov/s, Python CPU 2,04 → 1,26 ms/so‘rov, RSS 115,83 → 116,12 MiB. 4 oqimda tarif p95 18,22 → 7,30 ms, tezlik 440 → 636 so‘rov/s, CPU 2,42 → 1,67 ms/so‘rov, RSS 115,83 → 116,58 MiB.
- Sxema o‘zgarganda SQL va ORM natijalarini qayta solishtiring. Tafovut bo‘lsa, tarifni o‘qishda avvalgi ORM chaqiruvlari va ularga tegishli so‘rov soni testini tiklang. Migratsiya yo‘q. Haqiqiy cheklangan serverdagi HTTP sinovi ochiq.

## 2026-12-17 · §4.3, §7.1 va §14 · Mobil eksport va homiy xabari

- [#52](https://github.com/ikromovvv/demo/pull/52) 70241d9 bilan main’ga qo‘shildi. PR 10/10 tekshiruvdan o‘tdi. Lokal API sinovida 713 testdan 712 tasi o‘tdi va bittasi o‘tkazib yuborildi. #51 main tekshiruvi yangi push sabab bekor bo‘ldi.
- 13-bandda mobil sozlamalar orqali akkaunt JSON nusxasi olinadi. Papka tanlash, javobni kutish va yozishdan oldin sessiya va profil tekshiriladi. Fayl yozilmasa ilova yangi faylni o‘chirishga urinadi. Saqlash provayderi o‘chirishni rad etishi mumkin. Katta nusxalar va papka ruxsatlarini iOS va Android qurilmalarida tekshiring. Ortga qaytishda mobil eksport tugmasini olib tashlang.
- 15-bandda Free foydalanuvchi uchun /pro sahifasi oxirida sakkiz tilda belgilangan oddiy matn ko‘rsatilishi mumkin. Pro, faol obuna, staff, administrator va tanlangan tilga matn bo‘lmasa xabar yashirin. Qo‘shimcha so‘rov, kuzatuv, havola va tashqi skript yo‘q. 38/56 bandda asosiy yechim bor (67,9%). Qolgan 18/56 qisman yoki ochiq. [Boshlang‘ich 19 band](OPEN_REQUIREMENTS.md) raqamlari saqlandi.
- Standartda BILLING_SPONSOR_ENABLED=0. Faqat tasdiqlangan ommaviy matnni BILLING_SPONSOR_JSON orqali bering. Yuqori darajada name va messages kalitlari, messages ichida til kodlari bo‘ladi. Nom 64, xabar 280 belgigacha. Provayder, maxfiy qiymat va kuzatuv manzillarini kiritmang. Yoqishdan avval hududiy va maxfiylik talablari tekshirilsin. O‘chirish uchun flagni 0 qilib API jarayonlarini qayta boshlang. Jonli reklama yoqilmadi.
- Mustaqil qayta ko‘rik, web 176 va mobil 184 test, TypeScript, til kataloglari, 28 sahifali web build, iOS va Android Expo eksportlari o‘tdi. Playwright 320 px da sun’iy Free javobi bilan gorizontal chetga chiqish 0 px bo‘ldi. Promo orqali Pro holatiga o‘tganda xabar yo‘qoldi. PostgreSQL 18, Redis va Go bilan 719 testdan 718 tasi o‘tdi, bittasi o‘tkazib yuborildi. Django check va migratsiya tekshiruvi o‘tdi. Haqiqiy telefon, staging, jonli xizmat va reliz tekshiruvlari ochiq.

## 2026-12-18 · §14 · FACEIT importida fayllarni saqlash

- 8 va 9-bandlar uchun render agenti 0.8.2 foydalanuvchi brauzerdan olgan demoni 256 KiB gacha bo‘lgan bo‘laklarda uzatadi. Yondagi .upload fayli ochilmaydi. Yuborish paytida fayl o‘zgarsa yoki server natijasi noto‘g‘ri bo‘lsa, import muvaffaqiyatli deb belgilanmaydi.
- FACEIT vaqtincha ishlamasa API faceit_unavailable kodini qaytaradi. Buzilgan Zstandard oqimi uchun invalid_demo qaytariladi. Agent vaqtinchalik uzilishlar, autentifikatsiya, so‘rov limiti va kvota sababli keyinga qolgan yuklashlarni qayta ishga tushganda ham eslab qoladi. Buzilgan import tarixi qayta yozilmaydi.
- 200 MiB sun’iy fayl va lokal qabul qiluvchi funksiya bilan tarkib xeshi hamda so‘rov hajmi mos tushdi. Yuborish paytida tracemalloc qayd etgan eng yuqori qo‘shimcha Python ajratmalari 660 920 bayt. Bunga butun jarayon xotirasi va tarmoq kirmaydi. Alohida loopback HTTP testi multipart tarkibini tekshirdi.
- Mustaqil qayta ko‘rik va 96 agent testi o‘tdi. PostgreSQL 18, Redis, Go va yangilangan API bilan 721 testdan 720 tasi o‘tdi, bittasi o‘tkazib yuborildi. Migratsiya yo‘q. Ortga qaytishda eski versiyani ishga tushirishdan oldin papka kuzatuvini to‘xtating yoki alohida bo‘sh papka tanlang. Import tarixini saqlang.
- Muvaffaqiyatli va yakuniy yozuvlar hali fayl nomiga bog‘liq. Akkaunt almashishi, avvalgi nom bilan almashtirilgan demo, Windows fayl xususiyatlari va jonli FACEIT ruxsati ochiq. Provayder bilan avtomatik yuklash yoqilmadi.
- [#53](https://github.com/ikromovvv/demo/pull/53) 4f2cc73 bilan main’ga kirdi. 10 ta PR tekshiruvi o‘tdi. Asosiy yechimlar 38/56, ochiq yoki qisman bandlar 18/56.

## 2026-12-18 · §12.1 va §4.3 · Yangilanish paketini saqlash va mobil reliz

- [#54 main CI](https://github.com/ikromovvv/demo/actions/runs/50134046960) 9cdd1b1 uchun muvaffaqiyatli tugadi.
- 11-band uchun [Rust tekshiruvchisi](../agent/rust-core/README.md) ixtiyoriy `--stage` bilan imzo, hajm va SHA-256 tekshiruvlaridan o‘tgan baytlarni yopiq papkada yangi faylga saqlaydi. Mavjud fayl, asl paket va navbat saqlanadi. Dastur uzilib qolsa vaqtinchalik fayl qolishi mumkin. Windows papkasiga kirish huquqlarini operator tekshiradi.
- 13-band uchun [mobil sozlamalar](../apps/mobile/README.md) Android, iOS va EAS identifikatorlarini oflayn tekshiradi. Faqat DEMOLENS_MOBILE_RELEASE=1 bo‘lsa Expo reliz qiymatlarini qo‘llaydi. Haqiqiy qiymatlar kiritilmadi. Sintetik qiymatlar, standart sozlamalar va noto‘g‘ri rejim bilan Expo tekshirildi.
- Mustaqil ko‘rik, lokal Rust format, Clippy, 79 Rust testi, 188 mobil test, til kataloglari va TypeScript tekshiruvi o‘tdi. Ortga qaytishda --stage parametrini va mobil reliz rejimini o‘chiring. Faqat o‘zingiz yaratgan paket nusxasini olib tashlang.
- Avtomatik o‘rnatish o‘chiq. Haqiqiy kalit, uzilgan o‘rnatishni tiklash, Windows va GPU, telefon, do‘kon imzosi, bildirishnomalar va staging ochiq. §14 hisobi 38/56.
- Android va iOS Expo eksportlari standart rejimda lokal yig‘ildi.

## 2026-12-18 · Desktop ruxsati va mobil highlight ro‘yxati

- [#55](https://github.com/ikromovvv/demo/pull/55) va [#56](https://github.com/ikromovvv/demo/pull/56) har biri 10 ta PR tekshiruvidan o‘tdi. #56 Windows runnerida import tarixi, akkaunt almashishi, ChangeTime va agent paketi tekshirildi. [#55 main CI](https://github.com/ikromovvv/demo/actions/runs/50239311762) d2cf360 uchun o‘tdi.
- 6-band uchun Tauri oynasi skanerlash, to‘xtatish va davom ettirishda ko‘rinib turgan papka ruxsatini Rust navbatiga beradi. Boshqa jarayon ruxsatni almashtirsa, yangi papka skanerlanmaydi va faol vazifa saqlanadi. Pauzadan oldingi so‘rov davom ettirilgandan so‘ng ham rad etiladi. Yangi fon kuzatuvi yoqilmadi.
- 13-band uchun mobil videolar va filtrlangan highlightlar 12 tadan ko‘rsatiladi. Avvalgi 60 ta natija chegarasi olib tashlandi. 300 ta alohida video 25 sahifaga sig‘adi. API javobi chegarasi o‘zgarmadi.
- Ortga qaytishda Tauri oynasi va Rust modulini birga almashtiring, mahalliy SQLite navbatini saqlang. Mobil ilovani alohida qaytarish mumkin. Migratsiya yo‘q. Windows va telefon interfeysi, CS2/GPU, staging va jonli provayderlar ochiq. §14 bo‘yicha 38/56 bandda asosiy yechim bor.
- Jonli ro‘yxat yangilanganda ochiq video ruxsatli natijada mavjud ekan, o‘sha sahifada qoladi. Video o‘chsa yoki almashsa pleyer yopiladi. Ko‘rilgan videolarning oxirgi 200 ta raqami qurilma xotirasiga ketma-ket yoziladi. Oldingi tarix o‘qilmasa sessiya davomida faqat tezkor xotira ishlatiladi.
- Mustaqil qayta ko‘rikdan o‘tdi. Lokal macOS’da Rust 81, Tauri 4, desktop interfeysi 13 va mobil 198 test o‘tdi. Rust format va Clippy, Tauri custom-protocol build, desktop build, mobil TypeScript va til kataloglari, Android va iOS Expo eksportlari o‘tdi.

## 2026-12-18 · Jamoa takliflari va HTTP yuklama sinovi

- [#56 main CI](https://github.com/ikromovvv/demo/actions/runs/50239895834) fb11726 uchun o‘tdi. [#57](https://github.com/ikromovvv/demo/pull/57) 10 ta PR tekshiruvidan so‘ng 4ab6238 bilan main’ga kirdi.
- 17-band uchun taklif yuborilganda va qabul qilinganda shu jamoaning faol egasi tekshiriladi. Faqat a’zo yoki murabbiy bo‘lish mumkin. Eskirgan taklif ro‘yxatda ko‘rinmaydi. Taklifni bekor qilish yoki ID orqali rad etish mumkin. Jamoa yaratish va unga kirish bir xil foydalanuvchi qatorini qulflaydi. PostgreSQL’da 31 ta tegishli test o‘tdi. SQLite’da 29 tasi o‘tdi, 2 tasi PostgreSQL talab qiladi.
- Besh jamoada 30 tadan a’zo bilan GET /api/v1/auth/teams tekshirildi. Har bir variant uchun 20 ta tayyorlov va 300 ta o‘lchov so‘rovi uch martadan bajarildi. Lokal sinovda foydalanuvchi oldindan tasdiqlangan, tezlik cheklovi faqat o‘lchov jarayonida o‘chirilgan. Javob baytlarining SHA-256 qiymati bir xil. Boshqa testlar ham ishlayotgan paytdagi medianalar quyida.

| Ko‘rsatkich | Avval | Hozir |
|---|---:|---:|
| SQL so‘rovlari | 6 | 1 |
| p95, ms | 18,76 | 8,37 |
| So‘rov/s | 108,93 | 215,69 |
| Python CPU, ms/so‘rov | 5,89 | 2,74 |
| Python eng yuqori RSS, MiB | 84,56 | 84,00 |

19-band uchun [HTTP sinovi](../services/core-api/matches/test_mixed_http.py) to‘rtta sun’iy akkaunt bilan har bir rejimda 640 ta GET bajardi. Vaqtinchalik lokal PostgreSQL 18 va alohida Redis 8.4 ishlatildi. Quyidagi buyruqni core-api papkasidan vaqtinchalik PostgreSQL bilan ishga tushiring. redis-server dasturi PATH ichida bo‘lishi kerak. Sinov o‘z Redis jarayonini ishga tushiradi. Eski parametr qiymati faqat sinovni yoqadi, undagi manzilga ulanilmaydi.

```sh
DEMOLENS_MIXED_HTTP_REDIS_URL=1 DEMOLENS_MIXED_LOAD_ROUNDS=40 python manage.py test matches.test_mixed_http
```

| Oqim | So‘rov/s | CPU ms/so‘rov | RSS MiB | Demo p95 ms | Tarif p95 ms | Heatmap p95 ms | Replay p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 41,92 | 10,14 | 116,44 | 49,25 | 52,06 | 60,85 | 60,02 |
| 4 | 66,91 | 10,01 | 117,27 | 82,56 | 106,26 | 140,73 | 129,82 |

- HTTP va transport xatosi, xesh farqi kuzatilmadi. Boshqa akkaunt ma’lumoti yashirildi. Chiqish 204, eski token yangi ulanishda 401, yangi sessiya 200 qaytardi. CPU va eng yuqori RSS bitta Python jarayonidagi Django sinov serveri hamda mijozni qamraydi. PostgreSQL va Redis alohida jarayonlar. macOS, 10 mantiqiy yadro, 16 GiB RAM, resurs kvotasi yo‘q. Tashqi tarmoq, kichik server, xizmat uzilishidan tiklash va staging ochiq.
- Tarif, narx va sxema o‘zgarmadi. Ortga qaytishda taklif qabul qilishni vaqtincha to‘xtating. Eskirgan takliflarni tekshirib, avvalgi API’ni tiklang. Sinov uchun ajratilgan xizmatlarni to‘xtating. §14 hisobi 38/56, §13.2 ochiq.
- [#57 main CI](https://github.com/ikromovvv/demo/actions/runs/50241528839) o‘tdi. Joriy bosqichda mustaqil ko‘rik, Go test, vet va build, 20 ta yordamchi test, PostgreSQL va media tiklash, Django check va migratsiya tekshiruvi o‘tdi. 730 ta API testidan 728 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. HTTP sinovi alohida 2 va 40 raundda o‘tdi. CI vaqtinchalik Redis bilan alohida 2 raundni bajaradi.

## 2026-12-18 · §12.1 va §4.3 · Paket tayyorlashni tiklash va mobil bildirishnomalar

- [#58 PR tekshiruvlari](https://github.com/ikromovvv/demo/actions/runs/50253755470) 10/10 o‘tdi, jumladan PostgreSQL va vaqtinchalik Redis bilan HTTP sinovi. 27d4101 bilan main’ga kirdi. Sherikning 8080cd3 va 6e3fd06 o‘zgarishlari saqlandi.
- 11-band uchun [oflayn tekshiruvchi](../agent/rust-core/README.md) imzolangan manifestni tekshirganidan so‘ng yopiq papkada o‘zining avvalgi tugallanmagan nusxalarini aniqlaydi. Faol qulf, noma’lum fayl, havola yoki noto‘g‘ri belgi bo‘lsa nusxa saqlanadi. Navbat va e’lon qilingan paketga tegilmaydi. Belgisi to‘liq yozilmagan bo‘sh papka qolishi mumkin. Windows papkasi huquqlarini operator tekshiradi.
- 13-band uchun mobil bildirishnomalar alohida yoki birgalikda o‘qilgan deb belgilanadi. Ro‘yxat va hisoblagich yangilanadi. Noto‘g‘ri javob yoki 15 soniyalik kutishdan so‘ng qayta urinish mumkin. Akkaunt almashsa avvalgi javob qo‘llanmaydi. Faqat ichki match manzili ochiladi.
- Mustaqil qayta ko‘rik, lokal macOS’da 84 Rust va 205 mobil test, format, Clippy, TypeScript, sakkiz til kataloglari va iOS hamda Android Expo eksportlari o‘tdi. Lokal Windows uchun yig‘ishda oflayn keshda command-group kutubxonasi yetishmadi. Windows CI, haqiqiy o‘rnatish, tarqatish kaliti, telefon, FCM/APNs va staging natijalari alohida.
- Ortga qaytishda --stage parametrini ishlatmang, yopiq papka va navbatni saqlang. Mobil ilovani alohida qaytarish mumkin. Server API va sxemasi o‘zgarmadi. §14 hisobi 38/56, §13.2 ochiq.

## 2026-12-18 · §7.2 va §10 · Obuna tarixi va qaytarim yozuvlari

- [#58 main CI](https://github.com/ikromovvv/demo/actions/runs/50254750667) 27d4101 uchun o‘tdi. [#59 PR](https://github.com/ikromovvv/demo/actions/runs/50255332206) Windows Clippy tuzatilgach 10/10 tekshiruvdan o‘tib, 88348a2 bilan main’ga kirdi. Windows runneridagi Rust sinovlari haqiqiy CS2 va GPU sinovidan alohida.
- 16-bandda Pro muddatini faqat mos manba va amal uzaytiradi. [Ichki funksiya](../services/core-api/billing/service.py) provayder tasdiqlagan qaytarimni asl to‘lovga bog‘laydi. Egasi, valyuta va jami summa tekshiriladi. Bir xil hodisa qayta yozilmaydi. Zid, noma’lum va me’yordan ortiq summalar rad etiladi. Tashqi pul o‘tkazmasi amalga oshirilmaydi. Obuna muddati va rol o‘zgarmaydi.
- [0003 migratsiyasi](../services/core-api/billing/migrations/0003_ledgerentry_refunded_payment.py) eski qatorlarga bo‘sh bog‘lanish qo‘shadi. Zaxira olib, migratsiyani yangi API’dan oldin bajaring. Eski qaytarim asl to‘lovga bog‘lanmagan bo‘lsa, o‘sha akkaunt uchun yangi qaytarim yozilmaydi. Bog‘lanishni faqat operatorning tasdiqlangan dalili bilan tiklang. PostgreSQL 18 da 0002 dagi sinov to‘lovi saqlandi va yangi qaytarim unga bog‘landi.
- Ortga qaytishda avval qaytarim yozuvchilarini to‘xtating. Eski API bilan ham 0003 ni saqlang. Teskari migratsiya sinovida qatorlar va summalar saqlandi, bog‘lanishlar yo‘qoldi. Bunday holatda yozishni qayta yoqishdan oldin bog‘lanishlarni zaxiradan tiklab tekshiring.
- 13-bandda mobil ilova so‘nggi 50 ta yozuvni 10 tadan ko‘rsatadi. Web va mobil qaytarimga qo‘shimcha kun ko‘rsatmaydi. To‘liq tarix eksportida foydalanuvchilar ajratilishi 53 yozuv bilan tekshirildi. Akkaunt o‘chirilganda egasining yozuvlari amaldagi tartibda o‘chadi. Jonli to‘lovlardan oldin saqlash muddati, akkaunt o‘chirilganidan keyin qayta keluvchi hodisalar, provayder va qaytarimning obunaga ta’siri bo‘yicha qaror kerak.
- Mustaqil qayta ko‘rikdan so‘ng PostgreSQL va Redis bilan 742 API testidan 740 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Alohida HTTP sinovi, Django va migratsiya tekshiruvlari, Go test, vet va build, 20 yordamchi test, PostgreSQL va media tiklash o‘tdi. Mobil 213, web 177 test, til kataloglari, TypeScript, web build, Android va iOS Expo eksportlari o‘tdi. Telefon, staging va jonli operator ochiq. §14 hisobi 38/56.

## 2026-12-18 · §§5.2, 5.5, 11.3 va 13 · FACEIT holati va highlight aniqligi

- [#59 main CI](https://github.com/ikromovvv/demo/actions/runs/50256380875) 88348a2 uchun o‘tdi. [#60 PR](https://github.com/ikromovvv/demo/actions/runs/50257232131) 10/10 tekshiruvdan o‘tdi. 5094393 bilan main’ga kirdi va [main CI](https://github.com/ikromovvv/demo/actions/runs/50258010256) ham o‘tdi.
- 5-band uchun [benchmark](../services/parser-worker/BENCHMARK.md) endi ekspert tekshirgan wallbang va no-scope hodisalarini turi, raund, o‘yinchi, aniq tick va takror soni bo‘yicha taqqoslaydi. Tekshirilmagan turlar hisobga kirmaydi. Anonim hisobotda manba va tur bo‘yicha tekshirilgan demo soni va jami TP, FP, FN asosida aniqlik va qamrov beriladi. Raund hisobi alohida saqlanadi.
- Lokal 78 parser testi va 1 000 ta tasodifiy sintetik taqqoslash o‘tdi. Bir xil raund natijasi bilan 10 000 ta taqqoslashda eski va yangi kod uchun mos ravishda CPU 36 va 39 ms, p95 4,21 va 4,58 µs, tezlik 284 639 va 260 954 ta/s bo‘ldi. Bitta Python jarayonida eng yuqori RSS 20,13 MiB gacha yetdi. Bu faqat tayyor lug‘atlar ustida bitta lokal o‘lchov. Demo faylini o‘qish va server yuklamasi o‘lchanmadi.
- 13-band uchun mobil ilova import davomida har 10 soniyada FACEIT tarixini tekshiradi. Ilova fonga o‘tsa so‘rovlar to‘xtaydi. Vaqtinchalik uzilishda oxirgi import holati saqlanadi. Yuklash tugashi tahlil tayyorligini tasdiqlamaydi. Import so‘rovi avtomatik takrorlanmaydi.
- Ortga qaytishda mobil ilovani qo‘lda yangilash versiyasiga qaytarish mumkin. Parser sinovining eski versiyasi yangi hodisalarni baholamaydi. Shaxsiy yorliqlarni saqlang. Server API, detektor va ma’lumotlar sxemasi o‘zgarmadi.
- Haqiqiy demolarni mustaqil belgilash, jonli FACEIT, telefon, Windows CS2/GPU, staging va §13.2 ochiq. §14 hisobi 38/56. Keyingi ishlar jamoada statistikani ulashga rozilik va alohida Redis jarayoni uzilganda tiklanishni tekshirish.
- Mustaqil ko‘rikda sekin javobdan keyin ortiqcha so‘rov ketishi aniqlandi. Tuzatishdan so‘ng qayta ko‘rik, 222 mobil test, TypeScript, til kataloglari va Android hamda iOS Expo eksportlari o‘tdi. Noma’lum import javobi yoki vaqt tugashidan keyin qayta urinishdan oldin tarix tekshiriladi.

## 2026-12-18 · §§1, 10.2 va 11.2 · Jamoa maxfiyligi va Redis uzilishi

- [#61 PR](https://github.com/ikromovvv/demo/actions/runs/50259273146) 10/10 tekshiruvdan o‘tdi. 03462c8 bilan main’ga kirdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50260055989) ham o‘tdi.
- 17-bandda jamoani yaratish, taklifni qabul qilish va qayta qo‘shilishda statistika egaga va murabbiylarga avtomatik ochilmaydi. Har bir a’zo shu jamoa uchun ruxsatni o‘zi beradi yoki bekor qiladi. Profil ko‘rinishi alohida. Eski a’zoliklarning qiymatlari saqlandi. Eski yoqilgan qiymatning o‘zi tarixiy rozilikni tasdiqlamaydi.
- Zaxiradan keyin eski a’zolik yozuvchilarini to‘xtating. [0029 migratsiyasi](../services/core-api/accounts/migrations/0029_teammembership_private_default.py) ORM standartini o‘zgartiradi. Yangi API’ni avval, web va mobil mijozlarni keyin chiqaring. Eski API qaytsa, unda ham yangi yozuvlar uchun share_stats=False ni saqlang. Teskari migratsiya mavjud qiymatlarni saqladi. Rollback paytida eski yozuvchilarni tuzatmasdan yoqmang.
- Lokal PostgreSQL 18 va Redis bilan 745 API testidan 743 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. SQLite’da 711 tasi o‘tdi, 34 tasi o‘tkazib yuborildi. Django va migratsiya tekshiruvlari, Go test, vet va build, 20 yordamchi test hamda PostgreSQL va media tiklash o‘tdi.
- 19-band uchun [HTTP sinovi](../services/core-api/matches/test_mixed_http.py) faqat o‘zi ochgan mahalliy Redis jarayonini uzadi. Uzilish vaqtida health 200, ready 503, baza faol bo‘ldi. Bo‘sh kesh bilan ayni portda API’ni qayta ishga tushirmasdan ready 200 qaytdi. Bekor qilingan token 401 oldi. Boshqa akkaunt ma’lumoti yopiq qoldi. 2 va 40 raundda to‘rtta yo‘nalishning javob xeshlari saqlandi. Sinovni bekor qilish uchun CI’dagi tegishli qadam va sinov faylini birga qaytaring.
- Mustaqil ko‘rikdan keyin web’da egaga ham statistikani ulash va bekor qilish tugmasi ochildi. Mobil ilovada ruxsat bor, ammo hali match yo‘q bo‘lsa, qiymatlar o‘rnida chiziqcha ko‘rinadi. Qayta ko‘rik, 180 web va 223 mobil test, TypeScript, sakkiz til kataloglari, web build hamda ikkala Expo eksporti o‘tdi.
- Uch juft lokal sinov medianasi quyida. Har biri 40 raund, har rejimda 640 GET. CPU va RSS bitta Python jarayonidagi HTTP mijozlar va serverga tegishli. Redis uzilganidan tayyorlik qaytguncha mediana 42,65 ms, yangi jarayonni boshlashdan tayyorlikkacha 40,27 ms. Uzilish yuklama o‘lchovidan keyin sinovdan o‘tkazildi.

| Versiya | Oqim | So‘rov/s | CPU ms/so‘rov | RSS MiB | Demo p95 ms | Tarif p95 ms | Heatmap p95 ms | Replay p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 03462c8 | 1 | 544,31 | 1,231 | 116,59 | 1,585 | 1,829 | 2,215 | 2,473 |
| O‘zgarishdan keyin | 1 | 543,76 | 1,205 | 116,61 | 1,676 | 1,823 | 2,165 | 2,581 |
| 03462c8 | 4 | 735,40 | 1,538 | 117,48 | 5,953 | 5,980 | 7,422 | 8,081 |
| O‘zgarishdan keyin | 4 | 761,53 | 1,523 | 117,56 | 5,433 | 5,983 | 7,277 | 7,613 |

Sinovda kesh konfiguratsiyasi ham o‘zgardi. Natijadan server tezlashdi degan xulosa chiqarilmaydi. Resurslari cheklangan server, haqiqiy tarmoq, telefon, Windows CS2/GPU, staging va §13.2 ochiq. §14 hisobi 38/56. Keyingi ishlar Windows’da CS2 jarayonini asrash, demo hajmini yuklash paytida tekshirish va mobil yuklashni bekor qilish.

## 2026-12-18 · §§4.2, 4.3, 5.7 va 13 · Windows yozuvi va demo yuklash

- [#62 PR](https://github.com/ikromovvv/demo/actions/runs/50261505136) 10/10 tekshiruvdan o‘tdi. Sherikning highlight so‘rovlarini daqiqada bir martaga tushirgan 0ef8e00 o‘zgarishi saqlandi. 9895c32 bilan main’ga kirdi va [main CI](https://github.com/ikromovvv/demo/actions/runs/50262534581) o‘tdi.
- 7-bandda [render agenti 0.8.4](../services/render-agent/README.md) CS2 ochiq bo‘lsa yoki Windows jarayonlarini aniqlay olmasa yozuvni boshlamaydi. HLAE ishga tushirgan o‘yinni nomiga qarab majburan yopmaydi. Uzilishdan keyin faqat o‘zingiz tanigan yozuvni yoping. Qulflangan vaqtinchalik fayllar sababli Ctrl+C xato sifatida qayd etilmaydi.
- Har manba uchun hajm musbat butun son bo‘lishi shart. Content-Length bo‘lsa hajmga mosligi tekshiriladi. Agent 1 MiB gacha bo‘laklar bilan o‘qiydi. Hajm yoki SHA-256 mos kelmasa avvalgi kesh saqlanadi. Bu umumiy disk kvotasini kafolatlamaydi.
- macOS’da 32 MiB sintetik oqimni har rejimda 20 marta sinadik. Har bir natijaning xeshi mos tushdi. Vaqt faqat yuklab olish yoki keshni tekshirish uchun o‘lchandi. Tarmoq qatnashmadi. RSS jarayonning eng yuqori qiymati.

| Agent | Rejim | CPU ms/fayl | RSS MiB | p95 ms | MiB/s |
|---|---|---:|---:|---:|---:|
| 0.8.3 | Yangi fayl | 16,84 | 39,39 | 37,24 | 1 140,3 |
| 0.8.4 | Yangi fayl | 17,22 | 35,53 | 46,27 | 1 235,0 |
| 0.8.3 | Kesh | 14,21 | 39,58 | 15,31 | 2 222,3 |
| 0.8.4 | Kesh | 13,73 | 35,81 | 15,29 | 2 281,3 |

- Yangi faylda p95 oshdi. Bitta lokal sinovga ko‘ra sababni aniqlab bo‘lmaydi. Windows PC’da haqiqiy disk va tarmoq bilan takrorlash kerak.
- 13-bandda mobil ilova .dem faylining dastlabki 8 baytini tekshiradi. Yuborishni bekor qilish va natijani kutishni to‘xtatish alohida. Server allaqachon olgan fayl holatini matchlar bo‘limidan tekshiring. Expo fayl tanlagichi mahalliy keshga nusxa ko‘chiradi. Tanlash uchun yetarli bo‘sh joy kerak.
- Ortga qaytishda navbatni to‘xtating va keshni saqlang. Avvalgi agentga qaytish kerak bo‘lsa, jarayonni nomi bo‘yicha yopishni olib tashlang va yuklash hajmi nazoratini saqlang. Mobil mijoz mustaqil qaytariladi. Migratsiya yo‘q. Windows CS2/HLAE/GPU, haqiqiy telefon, cheklangan server, staging va §13.2 ochiq. §14 hisobi 38/56.
- Ko‘rikda .part fayli qulflansa uzilish o‘rniga xato qayd etilishi aniqlandi. Tuzatishdan keyin qayta ko‘rik o‘tdi. Lokal agent sinovlaridan 128 tasi o‘tdi, Windows ChangeTime sinovi o‘tkazib yuborildi. Python va JavaScript SDK uchun 4 tadan test, Go opscheck, 225 mobil test, TypeScript, kataloglar va ikkala Expo eksporti o‘tdi. Windows CI jarayonlar ro‘yxatini CS2’ni ishga tushirmasdan tekshiradi.

## 2026-12-18 · §§4.2, 5.2 va 11.3 · Qurilma sessiyasi va parallel FACEIT importi

- [#63 PR](https://github.com/ikromovvv/demo/actions/runs/50263947163) 10/10 tekshiruvdan o‘tdi. Windows runnerida tasklist tekshirildi. b07074b sherikning 5b638c0 TrueView o‘zgarishini saqladi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50264733891) va mahalliy agent sinovlari o‘tdi. Haqiqiy TrueView yozuvi hali tekshirilmagan.
- [Agent 0.8.5](../services/render-agent/README.md) bir paytda eskirgan tokenni ko‘rgan so‘rovlar uchun bitta yangilash bajaradi. Lokal HTTP orqali vaqtinchalik akkaunt bilan to‘rtta parallel so‘rov bir marta token yangiladi. Agentni qayta yaratganda yangi token ishladi. Operator kaliti bu jarayonga kirmaydi.
- Saqlashda fayl vaqtinchalik nusxadan almashtiriladi. Windows’da yozishdan avval DPAPI ishlaydi. POSIX fayli 0600 huquqi bilan yaratiladi. Jarayon majburan o‘chsa yoki disk javob bermasa eski token qolishi mumkin. Bunday holatda eski nusxadan token tiklamang. Qurilmani sozlamalarda uzib, qayta ulang. Ortga qaytishda yagona yangilash va xavfsiz yozish tuzatishlarini saqlang.
- [FACEIT importi](../services/core-api/matches/faceit_history.py) akkaunt va match uchun vaqtinchalik bandlikni tarixni so‘rashdan oldin belgilaydi. PostgreSQL qisqa tranzaksiyada kesh o‘zgarishlarini muvofiqlashtiradi. Provayder javobi kutilayotganda bu qulf ushlab turilmaydi. Tarmoq va oqim ishga tushishidagi xatodan keyin qayta urinish mumkin. Eskirgan ishchi yangi bandlikni o‘chirmaydi.
- Bir nechta API jarayoni uchun umumiy Redis va PostgreSQL zarur. SQLite va xotiradagi kesh faqat bitta jarayonli sinov uchun. Yangilash yoki ortga qaytishdan oldin yangi importni to‘xtating, ishlayotganlarini tugating va barcha API yozuvchilarini birga almashtiring. Eski kod yangi bandlik formatini tushunmaydi. Kesh o‘chishi yoki bir soatlik bandlik tugashi qayta so‘rovga yo‘l ochishi mumkin. Bu doimiy navbat kafolati emas. Migratsiya yo‘q.
- Ko‘rikda Ctrl+C saqlashni uzsa sarflangan token faylda qolishi aniqlandi. Tuzatish va qayta ko‘rik o‘tdi. PostgreSQL sinovida oqim ochgan ulanish bazani yopishga xalaqit berdi. Ishchilar chiqishda ulanishlarini yopadi. Takroriy testlarda baza toza yopildi.
- Lokal PostgreSQL va Redis bilan 753 API testidan 751 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Yakuniy o‘zgarishda FACEIT qaytargan va keshdagi katta harfli UUID ham bir xil ishlashi tekshirildi. Import va match taqqoslash bo‘yicha 24 ta alohida test o‘tdi. HTTP 2 va 40 raundda xesh farqi bo‘lmadi. 40 raundda 4 oqim uchun 237,26 so‘rov/s, CPU 4,53 ms/so‘rov, RSS 117,14 MiB, heatmap p95 30,01 ms qayd etildi. Bu umumiy lokal yuklama sinovi FACEIT tezligini o‘lchamaydi.
- Agentning 150 testidan 148 tasi o‘tdi. Windows uchun DPAPI va ChangeTime lokal o‘tkazib yuborildi. Ikkala SDK, Go opscheck, heatmap test, vet va build, Django, migratsiyalar, 20 yordamchi test, PostgreSQL va media tiklash o‘tdi. Jonli FACEIT, Windows CS2/GPU, haqiqiy telefon, kichik server va staging ochiq. §14 hisobi 38/56. Keyingi ishlar mahalliy tahlil navbatidagi xatolarni qayta sinash va telefondan qurilma kodini tasdiqlash.

## 2026-12-18 · Mahalliy navbatni tiklash va telefondan qurilmani ulash

- [#64](https://github.com/ikromovvv/demo/pull/64) uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50266977116) 10/10 o‘tdi, jumladan Windows DPAPI va parallel token yangilash. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50267847379) 479b6b9 da o‘tdi.
- §4.2 va §5.2. Rust va Tauri faqat foydalanuvchi so‘raganda faol papkadan avval xato bilan tugagan demolarni qidiradi. SHA-256 mos kelsa yangi yo‘l va urinishlar soni bitta tranzaksiyada yoziladi. Oddiy skan, band vazifalar, kutish muddati va tayyor tahlillar saqlanadi. Avtomatik tahlil yoki yuborish yo‘q.
- Lokal macOS debug sinovida 1 MiB xatoli vazifa va boshqa hajmdagi 15 ta sintetik fayl (4 MiB + 0…14 bayt) ishlatildi. Vaqtinchalik nusxada hajm filtrisiz va filtr bilan 20 martadan qayta qidirildi. Har safar bitta ish navbatga qaytdi. Filtr bilan o‘rtacha CPU 354,54 dan 6,75 ms ga, p95 381,17 dan 7,03 ms ga, maksimal RSS 4,39 dan 4,27 MiB ga tushdi. Tezlik 2,79 dan 146,65 qidiruv/s ga oshdi. Bir xil hajmli fayllar baribir xeshlanadi. Windows va kichik server natijalari ochiq.
- Mobil ilova kompyuter kodini qo‘lda kiritish, tekshirish va tasdiqlashni ajratadi. Qurilma kompyuter sessiya olganidan keyin ko‘rinadi. 400, 429, kutishni to‘xtatish, ikki marta bosish va akkaunt almashishi sinaldi. Kutishni to‘xtatish avvalgi tasdiqni bekor qilmaydi.
- Mustaqil ko‘rik o‘tdi. Lokal Rust 86, Tauri 4, desktop UI 19, mobil 230 test o‘tdi. SQLite qurilma testlari 9 o‘tdi, 2 o‘tkazib yuborildi. Rust fmt, Clippy, Tauri custom-protocol, TypeScript, sakkiz til katalogi, desktop build va ikkala Expo eksporti o‘tdi. Migratsiya yo‘q. Ortga qaytishda desktopni yopib SQLite bazasini saqlang va avvalgi ilovalarni qaytaring. Ulangan qurilmani uzish uchun akkauntdan ruxsatni bekor qiling.
- §14 bo‘yicha 38/56 asosiy yechim. 6, 11 va 13-bandlarda haqiqiy OS sinovi, imzolangan yangilanishda navbatni saqlash va telefondan PC ulash ochiq. §13.2 uchun Windows CS2/GPU, jonli xizmatlar va staging dalillari ham kerak.

## 2026-12-18 · Bo‘sh navbat, faol o‘yin va mobil OAuth

- [#65](https://github.com/ikromovvv/demo/pull/65) uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50268875906) 10/10 o‘tdi. 4a2c4a5 uchun [main CI](https://github.com/ikromovvv/demo/actions/runs/50269817871) da 9 ish o‘tdi. macOS arm64 runner ajratilmagani sababli GitHub ishni bekor qildi. Faqat shu ish qayta navbatga qo‘yildi.
- §4.2 va §12.1. Rust eski vaqtinchalik nusxalarni tozalaydi va ruxsatni qayta tekshirib muddati tugagan vazifalarni tiklaydi. Ish tayyor bo‘lmasa Python ochilmaydi. Ish tayyor bo‘lsa parser tekshiruvi muvaffaqiyatli tugagachgina urinish hisoblanadi.
- Lokal macOS debug sinovida eski va yangi CLI navbatma-navbat 30 martadan bo‘sh navbat bilan ishga tushirildi. Vaqtinchalik Python 3.14 muhiti faqat tayyorlik belgisini yozdi. Har safar chiqish kodi va javob bir xil. Python chaqiruvlari 30 dan 0 ga, o‘rtacha CPU 36,07 dan 7,08 ms ga, maksimal RSS 16,89 dan 10,14 MiB ga, p95 249,88 dan 25,56 ms ga tushdi. Tezlik 4,44 dan 92,54 tekshiruv/s ga oshdi. Haqiqiy demo tahlili va server yuklamasi bu sinovga kirmaydi.
- §11.1. Windows agenti 0.8.6 o‘yin holatini ish olishdan oldin va preflight paytida tekshiradi. CS2 band yoki holat noma’lum bo‘lsa ish olinmaydi. Ish olingach o‘yin ochilsa yozuv oldidagi himoya saqlanadi, urinish sarflanishi mumkin. Ko‘rikdan keyin tasklist konsoli yashirildi va sessiya bekor bo‘lsa agent fayl qidirishdan oldin to‘xtaydi. Windows jarayon tekshiruvi xarajati va o‘yin yozuvi alohida sinaladi.
- Mobil sozlamalarning uchta asosiy so‘rovi parallel ishlaydi. OAuth ro‘yxati alohida yuklanadi. Akkaunt o‘zgarsa eski javoblar qo‘llanmaydi. Uzishdan oldin ilova nomi tasdiqlanadi. 204 va 404, takroriy bosish va kechikkan 401 sinaldi.
- Mustaqil qayta ko‘rik o‘tdi. Lokal Rust 88, Tauri 4, desktop UI 19, mobil 237, SQLite OAuth 14 test o‘tdi. Render agentida 154 test o‘tdi va Windowsga tegishli 2 tasi o‘tkazib yuborildi. SDKlar, Go opscheck, fmt, Clippy, desktop build, TypeScript, sakkiz til va ikkala Expo eksporti o‘tdi. Migratsiya yo‘q. Ortga qaytishda render navbatini to‘xtatib, lokal bazani saqlab avvalgi ilovalarni tiklang. Bekor qilingan OAuth huquqlari qaytmaydi.
- §14 hisobi 38/56. 6, 7, 11 va 13-bandlarda Windows, tarqatish va haqiqiy qurilma sinovi ochiq. 17 va 19-bandlar uchun navbat huquqlari va cheklangan server dalillari hali kerak.

[Windows agenti uchun ish jurnali](WINDOWS_HANDOFF.md) har PR bilan yangilanadi. Tashqi qabulga ajratilgan sakkiz band chiqarilganda 38/48 (79,2%) asosiy yechim mavjud. To‘liq §14 hisobi saqlanadi.

## 2026-12-18 · Windows lokal profilini tekshirish va navbat darajasi

- [#65 main](https://github.com/ikromovvv/demo/actions/runs/50269817871) qayta urinish bekor bo‘ldi. [#66](https://github.com/ikromovvv/demo/pull/66) d7110c8 uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50272695588) 10/10 o‘tdi. Lokal 88 Rust testi besh marta muvaffaqiyatli takrorlandi. Main a589024 uchun [CI](https://github.com/ikromovvv/demo/actions/runs/50274361109) yozuv paytida davom etmoqda.
- §§12–13. Yangi smoke buyrug‘i odatdagi ishga tushirish yo‘lida lokal parser, migratsiya, bevosita va proksi orqali SQLite tayyorligi, bosh sahifa va montaj namunasini tekshiradi. Windows CI ikki ishga tushirish orasida sinov yozuvini kiritadi va kalit saqlanishi bilan portlar bo‘shashini tekshiradi. Sirlar va baza artifactga chiqarilmaydi.
- Lokal macOS Python 3.12 va Node 24, vaqtinchalik profil va avval o‘rnatilgan paketlar ishlatildi. Dastlab sinov nusxasida packages/design-system yetishmagani uchun web 500 qaytardi. Nusxa to‘ldirildi. Yakuniy CI tekshiruv kodi bilan ikki ishga tushirish, SQLite yozuvi, kalit va portlar sinovi o‘tdi. Windows x64 va Node 22 bilan toza o‘rnatish CI’da tekshiriladi.
- 17-band. Operator render navbati darajasi web va mobil tarif sahifalarida server javobidan ko‘rinadi. Eski yoki noma’lum qiymat yashiriladi. Tarif, huquq va navbat tartibi o‘zgarmadi. Ruxsatni bekor qilishdan keyingi yangilash, promo va akkaunt almashishi sinaldi. Boshqa navbatlar va tarif almashish qoidalari ochiq.
- Mustaqil ko‘rik, actionlint, 25 yordamchi test, web 182, mobil 239, 6 katalog testi, TypeScript, web build va ikkala Expo eksporti o‘tdi. SQLite billing testlaridan 33 o‘tdi va 8 o‘tkazib yuborildi. Qo‘shimcha migratsiya yo‘q. Ortga qaytishda smoke va CI ishini birga qaytaring, out/native saqlansin. Mijozlarni alohida qaytarish mumkin.
- [Windows jurnali](WINDOWS_HANDOFF.md) yangilandi. Haqiqiy GPU, telefon, jonli xizmatlar va staging ochiq. Hisob 38/56 va tashqi qabul ajratilganda 38/48. Keyingi ish 19-band uchun parser navbatidagi kechikishlarni aniqlash va Go orqali ogohlantirish.

## 2026-12-18 · Parser navbatini tiklash va ogohlantirish

- [#66](https://github.com/ikromovvv/demo/pull/66) main a589024 uchun [CI](https://github.com/ikromovvv/demo/actions/runs/50274361109) keyingi merge paytida bekor bo‘ldi. [#67](https://github.com/ikromovvv/demo/pull/67) main 6c26f3b ga qo‘shildi. [PR CI](https://github.com/ikromovvv/demo/actions/runs/50274885641) 11/11 o‘tdi. [Windows smoke](https://github.com/ikromovvv/demo/actions/runs/50274885641/job/155066182874) toza o‘rnatish, parser, ikkita ishga tushirish, SQLite yozuvi, kalit va portlarni tekshirdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50276058366) yozuv vaqtida davom etmoqda.
- §§11.1 va 13. Himoyalangan metrics manzilida `demolens_parse_recovery_due` navbatga qayta yuborish shartiga mos hamma ishlarni paket cheklovidan oldin sanaydi. Dastlabki 60 soniya, faol bandlik, kelajakdagi qayta urinish va tahlil bildirishnomalari chiqariladi. `demolens_parse_expired_leases` va `demolens_parse_overdue_retries` faqat mos parsing yozuvlarini tegishli vaqt belgisi orqali sanaydi. Ularni qo‘shib jami sonni hisoblamang. Metrikalarda foydalanuvchi va demo identifikatorlari yo‘q.
- Avval API’ni yangilang. [Go opscheck](../tools/opscheck/README.md) uchun `-max-parse-recovery-due` standartda o‘chiq. Chegarani staging kuzatuviga qarab tanlang. Uch o‘lchov 16 soniya oraliqda chegaradan oshsa ogohlantirish chiqadi. Ko‘rikda renderdagi muammo parser tekshiruvini to‘sishi aniqlandi. Parser alohida ishlaydi, qo‘shma rejim har bir o‘lchovdagi render ogohlantirishlarini saqlaydi. Mustaqil qayta ko‘rik o‘tdi. Ortga qaytishda avval yangi parametr va parserning alohida tekshiruvini o‘chiring. Migratsiya yo‘q.
- Lokal PostgreSQL 18, 10 000 sintetik yozuv. Har bir variant uch marta 300 tadan takrorlandi. Uchta alohida COUNT bilan bitta agregat natijasi teng (100, 50, 50). Uch o‘lchov medianasida Python jarayoni CPU vaqti 0,521 dan 0,327 ms ga, maksimal RSS 84,50 dan 84,08 MiB ga, p95 0,836 dan 0,494 ms ga o‘zgardi. Tezlik 1320 dan 2308 hisob/s ga oshdi. Bu faqat yangi uch qiymatni hisoblash xarajati. DB jarayoni resurslari va to‘liq HTTP vaqti alohida.
- Go → lokal HTTP → Django → PostgreSQL sinovida 100 vazifa uchun 100 chegarasi o‘tdi, 99 chegarasida 32,045 soniyadan keyin `parse_recovery_backlog` chiqdi. Bu raqamlar sinov uchungina ishlatildi. PostgreSQL 754 test o‘tdi, 2 o‘tkazib yuborildi. SQLite 722 o‘tdi, 34 o‘tkazib yuborildi. HTTP 2 va 40 raund, Redis uzilishi va tiklanishi, 25 yordamchi test, PostgreSQL va media tiklash, Go test, vet, race, heatmap mosligi, Django va migratsiya tekshiruvlari o‘tdi.
- §14 bo‘yicha 38/56, tashqi qabul ajratilganda 38/48. 19-band uchun haqiqiy cheklangan server, staging va navbatchiga ogohlantirish yetishi ochiq.

## 2026-12-18 · Matchlar tarixi, mobil MP4 va uzilgan o‘rnatish

- [#67 main](https://github.com/ikromovvv/demo/actions/runs/50276058366) uchun 10 ish o‘tdi. macOS navbatda qolib keyingi merge paytida bekor qilindi. [#68](https://github.com/ikromovvv/demo/pull/68) b427ee2 uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50276831557) 11/11 o‘tdi. [Main CI](https://github.com/ikromovvv/demo/actions/runs/50277810292) 8eedc93 da boshlandi.
- §9.8. Ro‘yxatda faqat so‘rovchining statistikasi olinadi. Tayyor kliplar va muhim lavhalar alohida hisoblanadi. Bitta va 20 match uchun 5 SQL so‘rov. Batafsil sahifa saqlandi. Lokal PostgreSQL 18 bilan 20 match, har birida 10 o‘yinchi, 40 lavha va 10 klip, katta JSON maydonlari. 8eedc93 va yangi kod navbatma-navbat uch martadan, har safar 30 ta DRF so‘rovida sinaldi. Tartiblangan JSON xeshi mos tushdi. Uch o‘lchov medianasida Python jarayoni CPU vaqti 29,64 dan 3,72 ms ga, maksimal RSS 105,56 dan 86,30 MiB ga, p95 50,16 dan 5,31 ms ga tushdi. Tezlik 28,19 dan 202,58 so‘rov/s ga oshdi. Alohida server, autentifikatsiya va tarmoq xarajati o‘lchanmadi.
- §4.3. Mobil MP4 ulashishda faqat mahalliy fayl tizimga beriladi. Galereya ruxsati faqat saqlash uchun. Android qabul qiluvchi ilovaga faylni ochish uchun 10 daqiqa beriladi. Tizimga topshirilgach bekor qilish kafolatlanmaydi. Ko‘rikdan keyin muddati tugagan havola uchun 404 ham bir martalik yangilashga qo‘shildi. Expo Sharing uchun yangi native build kerak.
- §12.1. Windows render agenti 0.8.7 almashtirish oldidan diskda jurnal va zaxiralarni tayyorlaydi. Uzilishdan so‘ng ayni ishonchli paketni alohida papkadan qayta ishlating. Xesh yoki yo‘l mos kelmasa zaxirani saqlang. Eski installerga qaytishdan oldin faol jurnalni yakunlang. Sozlamalar va yorliqlar alohida tekshiriladi. Rust navbati o‘zgarmadi. API migratsiyasiz, mobil ilova va API alohida qaytariladi.
- Mustaqil qayta ko‘rik o‘tdi. Lokal PostgreSQL 757 test o‘tdi, 2 o‘tkazib yuborildi. SQLite matches 239 o‘tdi, 18 o‘tkazib yuborildi. HTTP 2 va 40 raund, Redis tiklanishi, Go heatmap, Django, migratsiyalar, mobil 247 test, TypeScript, kataloglar va ikkala Expo eksporti o‘tdi. Agent 154 o‘tdi, 2 Windows testi o‘tkazib yuborildi. macOS PowerShell 7.7.1 bilan sintetik paket sinovi o‘tdi. Tayyorlash yoki oxirgi tozalash uzilsa faol bo‘lmagan vaqtinchalik papka qolishi mumkin. Windows PowerShell 5.1 va pwsh CI, GPU, telefon, staging hamda imzolangan tarqatish alohida. Hisoblar 38/56 va 38/48.

## 2026-12-18 · Render uchun yuklashni davom ettirish va mobil tarix

- [#68 main CI](https://github.com/ikromovvv/demo/actions/runs/50277810292) o‘tdi. [#69](https://github.com/ikromovvv/demo/pull/69) ae8deef uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50278655976) 11/11, ef94299 uchun [main CI](https://github.com/ikromovvv/demo/actions/runs/50279630246) o‘tdi.
- §14 ochiq ro‘yxatidagi 9-bandning bir qismi. Faol ishning lokal fayli uchun bitta ochiq bayt oralig‘i, kuchli SHA-256 ETag va mos If-Range ishlaydi. Har urinishda ish, qurilma va montaj manbasi qayta tekshiriladi. Agent 0.8.8 bir va ikki soniyadan so‘ng qayta urinadi. 206 da oraliq, uzunlik va ETag mos kelishi shart. 200 da vaqtinchalik fayl va xesh boshidan boshlanadi. Faqat to‘liq hajm va xesh mos kelsa kesh yangilanadi. Avval API, keyin agent. Qaytarishda avval agentni to‘xtatib 0.8.7 ga qayting. Migratsiya yo‘q.
- §4.3 va 13-band. Mobil tarix sahifalari talab bo‘yicha yuklanadi. SectionList ko‘rinadigan qatorlarni chiqaradi. ID takrorlanishi, kechikkan javob, bo‘sh filtr va uzilish tekshiriladi. Mobil versiyani alohida qaytarish mumkin.
- Windows CS2/GPU, jismoniy telefon, staging va jonli provayderlar ochiq. Yangi manbadan avtomatik olish yoqilmadi. §14 hisobi 38/56. Tashqi qabulga bog‘liq sakkiz bandni chiqarib 38/48, yana 10/48 qisman yoki ochiq. Keyingi ishlar Rust navbatida kutish sabablarini ko‘rsatish, statistik so‘rovlarda xotirani kamaytirish va mobil apellyatsiya.
- Lokal PostgreSQL 18 bilan Django WSGI va agent bitta Python jarayonida, 8 MiB sintetik fayl 6 MiB da uzildi. Har usul uchun 3 × 20 urinish, qizdirish va qayta urinishdagi kutish chiqarildi. 200 bilan qayta boshlashga nisbatan 206 bilan bir xil yakuniy baytlar uchun 14 o‘rniga 8 MiB yuborildi (42,9% kam). Uch natija medianasi bo‘yicha har faylga CPU 29,91 → 21,51 ms, p95 35,13 → 29,01 ms, tezlik 38,81 → 49,45 fayl/s, maksimal RSS 110,34 → 111,25 MiB. Xotira biroz oshdi. PostgreSQL jarayoni CPU va tashqi tarmoq hisobga olinmadi.
- Lokal PostgreSQL sinovida oqimni ikki marta yopish DB ulanishini uzdi. Test Django mijoziga yopishni topshirgach 768 test o‘tdi, 2 tasi o‘tkazib yuborildi. HTTP 2 va 40 raund, Redis tiklanishi, zaxiradan tiklash, Go heatmap hamda agentning 158 testi o‘tdi, agentda 2 Windows testi o‘tkazib yuborildi. Vaqtinchalik xizmatlar to‘xtatildi.
- Ko‘rikda yangi match 20-qatorni siqib chiqarishi va eski demo keyinroq bog‘langanda u tarixda ko‘rinmay qolishi aniqlandi. Birinchi sahifadagi jami son saqlanadi, kerak bo‘lsa ikkinchi sahifa qayta ochiladi. 260 mobil test, TypeScript, sakkiz til katalogi, Android va iOS eksporti va mustaqil qayta ko‘rik o‘tdi.

## 2026-12-18 · Desktop navbati, statistika va mobil apellyatsiya

- [#70](https://github.com/ikromovvv/demo/pull/70) 6de2524 uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50281111807) 11/11 o‘tdi. Main 6d51d18 [tekshiruvlarida](https://github.com/ikromovvv/demo/actions/runs/50281978023) 11/11 o‘tdi.
- §4.2, §11.1. Rust mahalliy navbatni bitta SQLite so‘rovida o‘qiydi. Tayyor, kechiktirilgan, band, bandlik muddati tugagan va tugallangan ishlar ajratildi. Umumiy pending va failed saqlandi. Ko‘rish parserni ishga tushirmaydi. Lokal macOS ARM64 da Rust 89, Tauri 4, desktop 19 test, fmt, Clippy va build o‘tdi. Eski desktop paketini UI bilan birga tiklang, SQLite faylini saqlang.
- §14, ochiq 19-band. Shaxsiy statistika, 300 ta highlight va AWP tarixidan iborat uch so‘rovli to‘plam. Har birida 150 ta hodisa va 10 ta highlight bo‘lgan 30 sintetik match. Bir xil PostgreSQL 18 bazasi, DRF va alohida Python jarayonlarida 6d51d18 va yangi kod 3 × 20 martadan, qizdirishdan so‘ng. Tartiblangan JSON xeshlari har safar teng. Uch natija medianasida to‘plam uchun Python CPU 42,56 → 12,92 ms, maksimal RSS 135,14 → 94,27 MiB, p95 87,23 → 28,95 ms, tezlik 13,14 → 58,52 to‘plam/s. Tarmoq va baza jarayoni CPU hisoblanmadi. Ortiqcha maydonlarni yuklamaslik va voqealarni 16 matchdan o‘qish yetarli bo‘ldi. Cheklangan serverda qabul sinovi ochiq.
- §4.3, §8.2. O‘yinchi apellyatsiyani o‘zi yuboradi. Aloqa uzilsa ilova tarixni tekshiradi. PostgreSQL da tekshiruvchi qaror chiqargan vaqtda parallel ariza ilgari 201 bilan ochildi. Qulflangan satr holati tekshirilgach 400 qaytdi, ariza va ortiqcha audit yozuvi yaratilmadi. API avval, ilova keyin. Migratsiya yo‘q. Mobil va statistika o‘zgarishlarini alohida qaytarish mumkin. API qaytarilsa parallel ariza xatosi qayta paydo bo‘lishi mumkin.
- Mustaqil ko‘rikda uzilgan HTTP 201 javobi tarixga bo‘sh yozuv qo‘shishi aniqlandi. Javob shakli tekshiriladi, noaniq natijada bitta GET bajariladi. Avtomatik qayta yuborish yo‘q. SQL testi ustunlar bilan JOIN shartlarini alohida tekshiradi. Qayta ko‘rik o‘tdi. PostgreSQL 772 test o‘tdi, 2 tasi o‘tkazib yuborildi. Tanlangan SQLite sinovlaridan 78 tasi o‘tdi, 5 tasi o‘tkazib yuborildi. HTTP 2 va 40 raund, Redis tiklanishi, Go heatmap, 25 yordamchi test, zaxiradan tiklash, 273 mobil test, TypeScript, katalog va ikkala Expo eksporti o‘tdi.
- §14 hisobi 38/56. Tashqi qabulga bog‘liq sakkiz band chiqarilganda 38/48. Qurilmalar, jonli xizmatlar, staging va §13.2 ochiq. Keyingi ishlar yakuniy videoni tekshirish, replay so‘rovlarini yengillashtirish va mobil replay boshqaruvi.

## 2026-12-18 · Yakuniy MP4, replay yuklamasi va mobil boshqaruv

- [#71](https://github.com/ikromovvv/demo/pull/71) 4815f7a [PR CI](https://github.com/ikromovvv/demo/actions/runs/50283257218) 11/11 o‘tdi. Main dba2223 [tekshiruvlarida](https://github.com/ikromovvv/demo/actions/runs/50284296688) 10 ish o‘tdi, macOS navbatda.
- §5.7. Agent 0.8.9 yakuniy faylni yuborishdan oldin hajm va FFprobe metama’lumotlarini tekshiradi. Har bir tekshiruvga 20 soniya. Jim audio yo‘li qabul qilinadi. Server barcha yangi ishlarga CLIP_MAX_BYTES qiymatini beradi. Eski agentlardan NaN yoki cheksiz vaqt kelganda oldin JSON javobi 500 qaytargan. Endi yaroqsiz yoki musbat bo‘lmagan qiymat null. API avval, agent keyin. Qaytarishda avval agentni to‘xtating va 0.8.8 ni tiklang. Migratsiya yo‘q.
- Lokal macOS FFmpeg va libx264 bilan ikki sintetik manbadan 720p, 30 fps, 0,8 soniyali montajlar yaratildi. 16:9, 4:3, 4:3-stretched, 9:16 va 1:1 bo‘yicha o‘lcham, ovoz yo‘li, davomiylik va to‘liq dekodlash o‘tdi. Bu tekshiruv CS2 yozuvi, NVENC yoki haqiqiy ovoz sinxronligini tasdiqlamaydi.
- §5.6 va ochiq 19-band. Utility uchun PostgreSQL va SQLite bitta so‘rovda faqat utility va events bo‘limlarini qaytaradi. O‘yinchilar bir marta o‘qiladi. Raund uchun ham faqat zarur maydonlar olinadi. Har bir endpoint to‘rtta SELECT bilan tekshirildi. API o‘zgarishini alohida qaytarish mumkin.
- Lokal PostgreSQL 18, 24 raund, 10 o‘yinchi, har raundda 200 tadan namuna, 809 909 bayt sintetik JSON. Utility va birinchi raund DRF so‘rovlari juftligi dba2223 va yangi kodda qizdirishdan keyin 3 × 20 martadan bajarildi. Har safar tartiblangan JSON xeshlari teng. Uch natija medianasida juftlik uchun Python CPU 15,20 → 2,87 ms, maksimal RSS 117,06 → 88,20 MiB, p95 31,90 → 7,37 ms, tezlik 40,90 → 165,82 juftlik/s. Baza jarayonining CPU va tarmoq vaqti kiritilmadi. Cheklangan serverda sinash ochiq.
- §4.3. Mobil ilovada kill vaqti bo‘yicha o‘tish, fonda ijroni to‘xtatish, uzilishda 15 soniya chegarasi va qayta urinish qo‘shildi. Saqlash ruxsati va ma’lumot yo‘qligi alohida ko‘rsatiladi. Bomba hodisalari har kadrda bir marta tekshiriladi. Mobil versiyani alohida qaytarish mumkin.
- Ko‘rikda noto‘g‘ri ichki hodisa yozuvi mobil vaqt jadvalini buzishi aniqlandi. Tekshiruv va regressiya qo‘shildi. PostgreSQL testida tanlangan ustunlarni tartiblash maydonlaridan ajratdik. Mustaqil qayta ko‘rik o‘tdi. PostgreSQL 776 test o‘tdi, 2 ta o‘tkazib yuborildi. Tanlangan SQLite 88 o‘tdi, 4 ta o‘tkazib yuborildi. Agent 160 o‘tdi, 2 ta Windows sinovi o‘tkazib yuborildi. Mobil 280 test, TypeScript, katalog, Android va iOS eksportlari, Go, SDK, PowerShell paket hayot sikli, HTTP 2 va 40 raund, Redis uzilishi va zaxiradan tiklash o‘tdi. Vaqtinchalik xizmatlar to‘xtatildi.
- §14 hisobi 38/56, tashqi qabul bandlarisiz 38/48. §13.2, staging va haqiqiy qurilmalar ochiq. Keyingi ishlar renderdan oldin diskni tekshirish, reyting sahifalari xotirasini kamaytirish va mobil reytingga izohlar.

## 2026-12-18 · Diskdagi bo‘sh joy va reyting sahifalari

- [#71 main CI](https://github.com/ikromovvv/demo/actions/runs/50284296688) da 10 ish o‘tdi, navbatdagi macOS tekshiruvi keyingi merge paytida bekor qilindi. [#72](https://github.com/ikromovvv/demo/pull/72) edbca5d uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50285548235) va fc0b76d uchun [main CI](https://github.com/ikromovvv/demo/actions/runs/50286507626) 11/11 o‘tdi.
- §5.7. Windows agenti 0.8.10 avval CS2 holatini, keyin ish diskidagi bo‘sh joyni tekshiradi. 20 GiB dan kam joy yoki o‘qish xatosida ish navbatda qoladi. Urinish sarflanmaydi. Aloqa va odatiy import saqlanadi. Diskda joy band qilib qo‘yilmaydi. Ish boshlanganidan so‘ng joy tugashi mumkin. Qaytarish uchun agentni yopib 0.8.9 ni tiklang.
- §4.3 va §8.2. Mobil reytingda faqat foydalanuvchining o‘ziga tegishli sabablar va maxfiylik izohi bor. Eski server qaytarmagan sonlar chiqarilmaydi. 15 soniyadan so‘ng qayta urinish mumkin. Akkaunt yoki sahifa o‘zgargach eski javob ishlatilmaydi. Maxfiylik sozlamasi o‘zgartirilmaydi.
- §14, ochiq 19-band. Bitta SQL so‘rovida do‘stlik va bloklash ikkala yo‘nalishda ham tekshiriladi. Reyting sahifasi uchun offset + limit tagacha natija saqlanadi. So‘rovchi sahifaga kirmasa ham uning o‘rni hisoblanadi. Teng baholarda ID tartibi saqlandi. Chuqur sahifalar va sahifasiz eski so‘rovlar katta xotira talab qilishi mumkin. API va mobilni alohida qaytarish mumkin, migratsiya yo‘q.
- PostgreSQL 18 da 10 000 sintetik foydalanuvchi, har birida uchtadan match. Birinchi 25 o‘rin, so‘rovchi sahifadan tashqarida. fc0b76d va yangi kod uchun qizdirishdan keyin uch martadan 20 ta DRF so‘rovi, har safar tartiblangan JSON xeshlari teng. Faqat saralashni almashtirgan dastlabki variantda tezlik 9,08 dan 8,65 so‘rov/s ga tushdi. So‘rov rejasi tekshirilib, har satrda takrorlangan aloqalar tekshiruvi so‘rovchiga tegishli ID to‘plamlari bilan almashtirildi.

| Uch o‘lchov medianasi | Python CPU, ms | Maksimal RSS, MiB | p95, ms | So‘rov/s |
|---|---:|---:|---:|---:|
| 10 000 ta ochiq hisob | 39,73 → 37,10 | 89,80 → 84,84 | 112,28 → 109,24 | 9,92 → 10,07 |
| 7 400 ta ko‘rinadigan hisob | 30,45 → 28,28 | 88,77 → 84,78 | 338,81 → 77,23 | 3,22 → 13,28 |

Ikkinchi sinovda 2 500 ta hisob faqat do‘stlarga ochiq, 500 tasi yopiq, 500 ta do‘stlik tasdiqlangan, 100 ta taklif javobsiz va 100 ta blok bor. Python o‘lchovlariga PostgreSQL jarayoni CPU va xotirasi kirmaydi. Tashqi tarmoq va cheklangan serverdagi yuklama alohida sinaladi.

- Mustaqil ko‘rik o‘tdi. Lokal PostgreSQL 777 test o‘tdi, 2 ta o‘tkazib yuborildi. Tanlangan SQLite 27 o‘tdi, 1 ta o‘tkazib yuborildi. Agent 162 o‘tdi, 2 ta Windows testi o‘tkazib yuborildi. Mobil 284, TypeScript, 8 til, ikkala Expo eksporti, Go, SDK, PowerShell paket sinovi, HTTP 2 va 40 raund, Redis hamda zaxiradan tiklash o‘tdi. Vaqtinchalik xizmatlar to‘xtatildi.
- Haqiqiy telefon, Windows diski, GPU, staging va §13.2 ochiq. §14 hisobi 38/56, tashqi qabul bandlarisiz 38/48. Keyingi ishlar ruxsatli FACEIT yuklama manzilini tekshirish, desktopda ruxsatli papkani kuzatish va demo tarixidagi ortiqcha ma’lumotlarni kamaytirish.

## 2026-12-18 · Ruxsatli papka, FACEIT va demo tarixi

- [#73](https://github.com/ikromovvv/demo/pull/73) bebffa4 uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50287923088) 11/11 o‘tdi. b6532b3 [main CI](https://github.com/ikromovvv/demo/actions/runs/50288685959) da 10 ish o‘tdi, macOS navbatda.
- §5.2. Foydalanuvchi boshlagan FACEIT importida manba va imzolangan havola uchun HTTPS, faceit-cdn.net yoki uning subdomeni talab qilinadi. Boshqa port, manzildagi login va qayta yo‘naltirish rad etiladi. Ishtirokchi, tugagan match va yuklash huquqi tekshiruvlari saqlanadi. Transport sinovi sun’iy javoblar bilan bajarildi. Haqiqiy imzolangan manzil va ruxsat ochiq. Mos kelmasa foydalanuvchi faylni qo‘lda yuklay oladi. Yangi domen yoki avtomatik yuklash yoqilmadi.
- Demo tarixi endi bog‘langan matchdan faqat ID oladi. 1 va 20 qatorli ro‘yxat uchun ikkitadan, bitta demo va progress uchun bittadan SELECT. API o‘zgarishi mustaqil qaytariladi. Migratsiya yo‘q. Foydalanuvchi yuklamalari doirasi, tahlil xatosini yashirish va qayta tahlildan keyingi ID tekshirildi.
- Lokal PostgreSQL 18, 20 sintetik demo, har birida 200 hodisa va 8 KiB qo‘shimcha JSON. b6532b3 bilan yangi kod navbatma-navbat alohida jarayonlarda 3 × 30 DRF so‘rovida solishtirildi. Qizdirish hisobga olinmadi. Har safar tartiblangan JSON xeshlari teng. Quyida uch o‘lchov medianasi. Python jarayoniga baza CPU va tashqi tarmoq kirmaydi.

| So‘rov | Python CPU, ms | Maksimal RSS, MiB | p95, ms | So‘rov/s |
|---|---:|---:|---:|---:|
| 20 ta demo | 4,31 → 1,01 | 145,34 → 86,64 | 7,28 → 1,75 | 164,01 → 773,37 |
| Bitta demo | 1,12 → 0,59 | 91,91 → 88,33 | 1,55 → 1,12 | 711,27 → 1 305,53 |

- Lokal PostgreSQL sinovlaridan 784 tasi o‘tdi, 2 tasi o‘tkazib yuborildi. Yakuniy tanlangan 34 test o‘tdi. SQLite’da 29 test o‘tdi. Django tekshiruvlari, migratsiyalar, HTTP 2 va 40 raund, Redis tiklanishi, PostgreSQL va media zaxirasidan tiklash, Go heatmap test, vet va build hamda 25 yordamchi test o‘tdi. Vaqtinchalik xizmatlar to‘xtatildi.
- Desktopda papkani kuzatish sukut bo‘yicha o‘chiq. Faqat tanlangan papka va joriy sessiya uchun yoqiladi. O‘zgarmagan fayl qayta xeshlanmaydi. Qo‘lda tekshirish to‘liq skanerlaydi. Parser yoki serverga uzatish avtomatik boshlanmaydi. Ortga qaytishda kuzatuvni o‘chirib oldingi versiyaga qaytish mumkin. SQLite sxemasi saqlandi.
- Ko‘rikda nusxa o‘chirilganda navbatda eskirgan yo‘l qolishi aniqlandi. Kuzatuv tasdiqlangan SHA-256 orqali mavjud nusxani topib, faqat kutayotgan vazifa yo‘lini tiklaydi.
- macOS ARM64 Rust debug, 8 × 4 MiB sintetik fayl. Har ikki usul avval 8 faylni topdi. 3 × 20 takrorning har birida navbatda 8 ta, yangi 0 ta. Uch seriya medianasi bo‘yicha qo‘lda to‘liq skan va kuzatuv solishtirildi. Har tekshiruvda CPU 191,604 → 0,732 ms, p95 215,256 → 1,031 ms, maksimal RSS 8,172 → 8,250 MiB. Uzluksiz o‘lchovda 5,130 → 1 344,481 skan/s. Ilova keyingi tekshiruv oldidan 10 soniya kutadi. Windows fayl tizimida bu raqamlarni qayta o‘lchash kerak.
- Tuzatishdan keyingi mustaqil ko‘rik o‘tdi. macOS’da Rust 93, Tauri 5, Node 24 test, fmt, Clippy, TypeScript, Vite va Tauri build o‘tdi. Nusxani o‘chirish, band faylni qayta nomlash, xeshlash vaqtida to‘xtatish, eski seans va ruxsat almashtirish tekshirildi.
- PR va main CI natijalari alohida kuzatiladi. Windows, jonli FACEIT, staging va §13.2 ochiq. §14 bo‘yicha 38/56, tashqi qabul bandlarisiz 38/48. Keyingi ishlar SQLite navbatini yangilashda saqlash, mobil import tarixi va match sahifasida tayyor kliplar sonini SQL orqali olish.

## 2026-12-18 · Desktop navbati, mobil importlar va match tafsiloti

- [#73 main CI](https://github.com/ikromovvv/demo/actions/runs/50288685959) yakuni 10/11. macOS uchun 15 daqiqada ijrochi ajratilmadi. Sinov boshlanmadi. [#74](https://github.com/ikromovvv/demo/pull/74) c8255f7 uchun [PR CI](https://github.com/ikromovvv/demo/actions/runs/50290579291) 11/11 o‘tdi. Main 57bd028.
- #11 · SQLite navbati uchun ikkala eski sxema joyida yangilanadi. Bir tranzaksiyada obyektlar yaratiladi va user_version 1 belgilanadi. Yangi versiyali baza yozuvsiz rad etiladi. Versiya 1 bilan jadval tuzilishi avvalgi ilovaga mos. Ortga qaytishda ilovani yoping, mahalliy navbatni saqlang va 57bd028 versiyasini oching. Kelajakdagi sxema raqamini qo‘lda pasaytirmang.
- #19 · Match tafsilotida faqat so‘rov egasining tayyor kliplari SQL orqali sanaladi. Ro‘yxat avvalgi hisobni ishlatadi. 0 va 207 klipda beshtadan so‘rov, begona match uchun 404. Serializer o‘zgarishini alohida qaytarish mumkin. Server migratsiyasi yo‘q.
- PostgreSQL 18, bitta sintetik match, ikki egaga tegishli 400 klip, har birida 8 KiB JSON va 30 segment. 100 ta tayyor klip so‘rovchiga tegishli. 57bd028 va yangi kod alohida Python jarayonlarida navbatma-navbat 3 × 30 DRF so‘rovida tekshirildi. Qizdirish chiqarildi, tartiblangan JSON xeshlari har safar teng. Uch seriya medianasi bo‘yicha bir so‘rovga Python CPU 14,81 → 2,67 ms, maksimal RSS 100,20 → 89,72 MiB, p95 29,68 → 4,28 ms, 58,26 → 299,32 so‘rov/s. Yangi kodning eng sekin seriyasida p95 5,45 ms. Sintetik fayl nomi demo-1.dem qilib tanlandi, shunda maxfiylik o‘zgarishi o‘lchov javobini o‘zgartirmaydi. Baza CPU, haqiqiy tarmoq va kichik serverdagi yuklama bu o‘lchovga kirmaydi.
- #13 · Mobil ilovada oxirgi 20 import ixtiyoriy panelda ko‘rinadi. Faqat faol demolar holati bir so‘rovda tekshiriladi. Fon rejimi, panelni yopish va akkauntni almashtirish eski javoblarni bekor qiladi. Xatoli demoni foydalanuvchi qayta tahlilga yuboradi. So‘rov 15 soniyada javobsiz qolsa boshqaruv qaytadi. POST avtomatik takrorlanmaydi. Panelni olib tashlash serverdagi navbatni o‘zgartirmaydi.
- Ko‘rikda umumiy SHA-256 uchun birinchi foydalanuvchi bergan fayl nomi boshqa akkauntga chiqishi mumkinligi topildi. Qaysi akkaunt tarixiy nomni bergani saqlanmagan. Mobil panel faqat demo raqamini ko‘rsatadi.
- Lokal macOS’da Rust 97, Node desktop 24 va Tauri 5 test, fmt, Clippy, webview va Tauri build o‘tdi. Sun’iy DDL xatosida jadval va versiya o‘zgarishlari bekor bo‘ldi. 8 ta parallel ochish, pauza, ruxsat, navbat holatlari, natija va yangiroq bazaning baytma-bayt saqlanishi tekshirildi.
- API javoblarida `original_name` maydoni va shaxsiy eksportdagi `name` endi barcha foydalanuvchilarga `demo-{id}.dem` shaklida qaytadi. Haqiqiy nom serverda saqlanadi. Admin va ichki FACEIT moslashtirish o‘zgarmadi. Import tartibi va eksportdagi yuklash vaqti akkauntga bog‘langan yozuvdan olinadi. Demo yaratilgan vaqt o‘zgarmaydi. Tartibni qaytarish mumkin, nomni yashirish saqlansin.
- Qayta ko‘rikdan o‘tdi. Mobil 293 test, TypeScript, sakkiz til, Android, iOS va web Expo eksportlari o‘tdi. PostgreSQL 789 test o‘tdi, 2 ta o‘tkazib yuborildi. SQLite maxfiylik to‘plamida 60 ta o‘tdi, 1 ta o‘tkazib yuborildi. Django va migratsiya, HTTP 2 va 40 raund, Redis tiklanishi, 25 yordamchi test, PostgreSQL va media tiklash, Go test, vet va build o‘tdi. Mahalliy vaqtinchalik xizmatlar to‘xtatildi.
- [#74 main CI](https://github.com/ikromovvv/demo/actions/runs/50291475549) da 10/11 ish o‘tdi, macOS navbatda. Yangi PR va main natijalari alohida kuzatiladi. Windows, telefon, staging va §13.2 ochiq. §14 hisobida 38/56, tashqi qabul bandlarisiz 38/48. Keyingi ishlar API kalitlari va webhook limitlaridagi parallel so‘rovlar, 3D kamera holati, cheklangan Linux HTTP sinovi.

## 2026-12-18 · 3D kamera, tarif limitlari va Linux yuklama sinovi

- [#74 main CI](https://github.com/ikromovvv/demo/actions/runs/50291475549) yakunida macOS navbatdaligida yangi merge sabab bekor qilindi. Qolgan 10 ish o‘tdi. [#75](https://github.com/ikromovvv/demo/pull/75) 52f52a3 [PR CI](https://github.com/ikromovvv/demo/actions/runs/50292805068) va 9eda1cc [main CI](https://github.com/ikromovvv/demo/actions/runs/50293726682) 11/11 o‘tdi.
- #17 · API kaliti va webhook uchun yangi yozuv yaratishdan oldin server faol akkauntni qayta o‘qib PostgreSQL tranzaksiyasi ichida qatorni bloklaydi. DNS tekshiruvi tranzaksiyadan oldin. Bekor qilingan kalit hisoblanmaydi, vaqtincha o‘chirilgan webhook hisoblanadi. Mavjud yozuvlar va narxlar saqlandi. Boshqa navbatlar huquqi ochiq.
- Lokal PostgreSQL 18 da oxirgi bitta joy uchun 8 ta bir vaqtdagi so‘rovdan 1 tasi 201 va 7 tasi 400 oldi. Kalit va webhook uchun alohida 10 martadan tekshirildi. Haqiqiy tarmoq chaqiruvi va webhook yetkazish bajarilmadi. SQLite qator bloklanishini tasdiqlamaydi. Migratsiya yo‘q. Oldingi kodga qaytishda parallel yaratish xavfi tiklanadi.
- #12 · 3D ko‘rinishda o‘yinchini kuzatish tugaganda, o‘yinchi halok bo‘lganda yoki namuna yo‘qolganda qo‘lda tanlangan kamera va mo‘ljal tiklanadi. Ekranga sig‘dirish tugmasi kuzatuvdan chiqadi. Yangi raund o‘z chegarasiga moslanadi. Kamera o‘zgarishini web ichida alohida qaytarish mumkin. Haqiqiy POV uchun kerakli vertikal qarash burchagi va litsenziyali xarita ochiq.
- #19 · Linux sinovi vaqtinchalik PostgreSQL bazasida 40 raundni oddiy va cheklangan rejimda solishtiradi. Har birida bitta va to‘rtta mijoz uchun 640 tadan so‘rov, yo‘nalishga 160 tadan. Cheklangan jarayon bitta ruxsatli CPU va 2 GiB virtual manzil maydonini ishlatadi. Bu RSS chegarasi emas. Django va mijozlar bir jarayonda. Redis cheklovlarni meros oladi. PostgreSQL tashqarida. Sinov server sozlamalarini o‘zgartirmaydi. Ortga qaytishda CI da oldingi `matches.test_mixed_http` chaqiruvini tiklang.
- macOS’da cheklovsiz 40 raundda 4 mijoz uchun 735,75 so‘rov/s, Python CPU 1,53 ms/so‘rov, maksimal RSS 121,34 MiB. p95 demo holati 5,76 ms, tarif 6,02 ms, issiqlik xaritasi 8,27 ms, replay 7,84 ms. Xesh va transport xatolari yo‘q. Linux natijasi alohida. Haqiqiy kichik serverda yuklama va staging ochiq.
- Ko‘rikda yordamchi skriptni bevosita ichki rejimda chaqirish tashqi PostgreSQL sozlamalarini olib qolishi mumkinligi aniqlandi. Bu parametr olib tashlandi. Alohida jarayonga faqat sinov uchun ajratilgan oltita muhit qiymati beriladi. To‘liq o‘lchovsiz yoki har xil xeshlar bilan sinov o‘tmaydi. Mustaqil qayta ko‘rik o‘tdi.
- Lokal PostgreSQL 794 test o‘tdi, 2 ta o‘tkazib yuborildi. SQLite 45 o‘tdi, 2 ta parallel test o‘tkazib yuborildi. HTTP 2 va 40 raund, Redis tiklanishi, 34 yordamchi test, Go test, vet va build, PostgreSQL va media tiklash, Django va migratsiya tekshiruvlari o‘tdi. Vaqtinchalik xizmatlar to‘xtatildi. Webda 186 test, sakkiz til, 6 tarjima tekshiruvi, TypeScript va Next build o‘tdi.
- PR va main CI alohida kuzatiladi. Haqiqiy WebGL, Windows GPU, staging va §13.2 ochiq. §14 hisobida 38/56, tashqi qabul bandlarisiz 38/48. Keyingi qadam Linux o‘lchovlarini qayd etish va qurilma sinovlarini davom ettirish.


## 2026-12-18 · UI

[Ichki menyular, qabul mezonlari va lokal sinov](UI_AUDIT_UZ.md). Avval UI tekshiriladi. C03 asosiy turnirlar sahifasi API orqali professional natijalarni ko‘rsatadi. C04 yaratish interfeysi bu sahifadan chiqariladi.
