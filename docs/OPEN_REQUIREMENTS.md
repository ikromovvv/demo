# TZ bo‘yicha dastlabki 19 ta ishning holati

**2026-12-18 · [§14 dagi 56 banddan](TZ_AUDIT.md) 41 tasida asosiy yechim bor (73,2%).** Qolgan 15 bandning 12 tasi qisman bajarilgan, 3 tasi ochiq. [Ish rejasi](PRODUCTION_PLAN.md) sinovlar va reliz dalillarini alohida yuritadi.

Dastlabki `09117db` holatidagi 37 bandga quyidagi ro‘yxatdan 15, 7, 3 va 8-bandlar qo‘shildi. Solishtirish uchun dastlabki raqamlar saqlandi. Har bir band bir xil vaznga ega.

## A guruhi · Manbalar va haqiqiy sinovlar

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 1 | Steam kirishi va match tarixi | Foydalanuvchi [OpenID](../services/core-api/accounts/steam.py) orqali kirish paytida o‘z akkauntini ko‘rdi. Match tarixiga alohida ruxsat va yangi matchni takroran topish sinovi kerak. Steam paroli yoki sessiya cookie fayli olinmaydi. |
| 2 | GC orqali demo olish | Ruxsatli usul, protokol chegaralari va takroriy sinov. |
| 3 | FACEIT | Asosiy yechim bor. Data API orqali 71 ta match olindi va tanlangan tarkib tasdiqlandi. Data kaliti bilan demo havolasini imzolashga HTTP 403 qaytdi. [Huquqlar alohida tekshirildi](FACEIT_DOWNLOADS_REQUEST.md). |
| 4 | Demo mavjudligi muddati | [Manba bo‘yicha vaqt tamg‘ali kuzatuvlar](../scripts/DEMO_AVAILABILITY.md), oxirgi muvaffaqiyat va birinchi rad javobi. |
| 5 | Parser aniqligi | [Anonim hisobot](../services/parser-worker/BENCHMARK.md), [oldingi 14 ta FACEIT matchi](PHASE0_REPORT.md), wallbang va no-scope uchun alohida hodisalar hisobi lokal sinaldi. Yangi mustaqil highlight yorliqlari, boshqa manbalar va xato sabablari. |
| 6 | Desktop OS mosligi | Almashgan papkaga eski oynadan buyruq berish lokal sinovda rad etildi. Xato bilan tugagan vazifani SHA-256 orqali qayta navbatga olish lokal sinaldi. Ruxsatli papkani sessiya davomida kuzatish qo‘shildi. Har bir OS’da papka tanlash, ruxsatni bekor qilish va navbatni tiklashni tekshirish ochiq. |
| 7 | Replay va video | Asosiy yechim bor. [Windows sinovida](WINDOWS_HANDOFF.md) oflayn Mirage va FACEIT de_dust2 demolaridan POV yozildi. Ikkinchi yozuvda 12-raundning ikki fragi 1080p60 formatida ko‘rib tekshirildi. Operator navbati ochiq. |
| 8 | Mos matchni aniqlash | Asosiy yechim bor. [FACEIT tarixidagi](../services/core-api/matches/faceit_history.py) eng so‘nggi o‘yin tarkibi, tugagan holati va demo havolasi tekshirildi. Avval import qilingan haqiqiy match takroran olinmadi. |
| 9 | Avtomatik olish | Qisman. [Windows profilida](FACEIT_DOWNLOADS_REQUEST.md) alohida Downloads tokeni bilan yoqiladi. Chrome’da **Watch Demo** orqali olingan fayl mahalliy tahlildan o‘tdi. Ruxsat berilgach, keyingi yangi demoni server avtomatik olishi va takroriy importdan saqlanishini tekshirish kerak. |
| 10 | Qo‘shimcha CS2 manbasi | Ruxsatli adapter, manba qoidalari va real javob bilan moslik testi. |

## B guruhi · Desktop, replay va mobil

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 11 | Birinchi desktop OS | [Imzo tekshiruvi va uzilgan paket nusxasini tozalash](../agent/rust-core/README.md) lokal sinaldi. SQLite eski sxemalari, uzilgan yangilanish va sakkizta parallel ochish macOS’da sinaldi. Ishonchli tarqatish, Windows o‘rnatish va yangilashda lokal navbat saqlanishi ochiq. |
| 12 | 3D replay | Qayd etilgan balandliklar bor. Kuzatuvdan chiqqanda erkin kamerani tiklash va tor ekranga moslash sintetik namunalarda sinaldi. Ruxsatli xarita, kamera ma’lumoti va real demo bilan aniqlik ochiq. |
| 13 | iOS va Android | JSON eksporti, akkaunt almashishi, match va highlight sahifalari, bildirishnomalar, tarif limitlari, obuna tarixi, FACEIT importi holatini yangilash, oxirgi importlar tarixi va qayta tahlil, demo yuborishni bekor qilish hamda kompyuter kodini tasdiqlash, OAuth huquqlarini ko‘rish va bekor qilish lokal tekshirildi. Web bilan qolgan farqlar, SecureStore, login, bildirishnomalar va do‘kon buildlarini haqiqiy qurilmada tekshirish. |

## C guruhi · AI, xizmatlar va server

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 14 | AI bahosi | [Model nomi yashirilgan baholash](../services/core-api/aigw/README.md), sakkiz tilda mustaqil baholar va kelishmovchilik hisoboti. |
| 15 | Reklama | Asosiy yechim bor. Free hisob uchun /pro sahifasining oxirida ixtiyoriy matn. Pro uchun yashirin. Standart holatda o‘chiq. Jonli reklama va bozor bo‘yicha tasdiq ochiq. |
| 16 | Obuna va to‘lov | Takroriy hodisa, muddat uzayishi va bekor qilish sinaldi. Tasdiqlangan qaytarimni ichki hisobga yozish, eksport va akkauntni o‘chirish lokal sinaldi. Jonli operator, qaytarimning obunaga ta’siri va o‘chirilgan akkaunt uchun saqlash siyosati ochiq. |
| 17 | Pro va Team huquqlari | Operator navbati huquqi, taklif beruvchi vakolati va parallel a’zolik chegarasi tekshirildi. Yangi a’zolikda statistikani ulash o‘chiq. Eski tanlovlar saqlandi. PostgreSQL bilan parallel yaratish, tarif pasayganda mavjud API kalitlari va webhooklarga cheklov qo‘yish hamda joy bo‘shaganda huquqni tiklash sinaldi. Boshqa navbatlar va resurslar ochiq. |
| 18 | Mintaqalar | Til va vaqt mintaqasi bor. Tanlangan bozorlar uchun mavjudlik, kechikish va huquqiy talablar. |
| 19 | Masshtablash | Lokal HTTP, PostgreSQL va Redis bilan aralash yuklama, sessiya va alohida Redis jarayonini uzish hamda tiklash sinaldi. Cheklangan serverda haqiqiy tarmoq, CPU, RAM, p95, o‘tkazuvchanlik va xizmat uzilishidan tiklanish ochiq. |

Raqamlar shu ro‘yxatga tegishli. Avvalgi [25 band](SELECTED_WORK.md) o‘z raqamlarini saqlaydi. Yakuniy chiqarish uchun §13.2 dalillari ham talab qilinadi.
