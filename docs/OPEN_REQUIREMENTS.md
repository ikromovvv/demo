# TZ bo‘yicha 19 ta ishning holati

[§14](PROJECT_REQUIREMENTS.md) vazifalari 09117db holatida teng vazn bilan hisoblangan. 37 ta bandda asosiy yechim mavjud. Qolgan 19 bandning ayrimlarida kod bor, ayrimlari uchun mustaqil sinov yoki tashqi qaror kerak. [Ish rejasi](PRODUCTION_PLAN.md) sinovlar va reliz dalillarini alohida yuritadi.

Yangilanish · 15-band uchun Free tarifidagi homiy xabari amalga oshirildi. Shu bilan 38/56 bandda asosiy yechim bor, 18/56 band qisman yoki ochiq. Jonli reklamaga ruxsat va §13.2 reliz tekshiruvlari alohida. Dastlabki raqamlar saqlandi.

## A guruhi · Manbalar va haqiqiy sinovlar

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 1 | Steam kirishi va match tarixi | Ruxsatli kirish va takrorlanadigan match aniqlash sinovi. Parol yoki sessiya cookie fayli olinmaydi. |
| 2 | GC orqali demo olish | Ruxsatli usul, protokol chegaralari va takroriy sinov. |
| 3 | FACEIT | Metadata va demo olish huquqlarini alohida tasdiqlash. Foydalanuvchi boshlagan parallel importlar PostgreSQL va Redis bilan lokal tekshirildi. |
| 4 | Demo mavjudligi muddati | [Manba bo‘yicha vaqt tamg‘ali kuzatuvlar](../scripts/DEMO_AVAILABILITY.md), oxirgi muvaffaqiyat va birinchi rad javobi. |
| 5 | Parser aniqligi | [Anonim hisobot](../services/parser-worker/BENCHMARK.md), [oldingi 14 ta FACEIT matchi](PHASE0_REPORT.md), wallbang va no-scope uchun alohida hodisalar hisobi lokal sinaldi. Yangi mustaqil highlight yorliqlari, boshqa manbalar va xato sabablari. |
| 6 | Desktop OS mosligi | Almashgan papkaga eski oynadan buyruq berish lokal sinovda rad etildi. Xato bilan tugagan vazifani SHA-256 orqali qayta navbatga olish lokal sinaldi. Ruxsatli papkani sessiya davomida kuzatish qo‘shildi. Har bir OS’da papka tanlash, ruxsatni bekor qilish va navbatni tiklashni tekshirish ochiq. |
| 7 | Replay va video | RTX 5080 da besh formatda sintetik MP4 va audio hamda real Mirage demosi pozitsiyalaridan 2D video sinaldi. 0.8.12 preflight o‘tdi. CS2 1.41.3.5 va HLAE 2.193.2 da AfxHookSource2 xatolari kuzatildi. POV yozish va ovoz sinxronligi ochiq. |
| 8 | Mos matchni aniqlash | Brauzer orqali olingan FACEIT demosi uchun match UUID, akkaunt, xesh va qayta urinish lokal tekshirildi. Yangi tugagan mos matchni ruxsatli manbada aniqlash ochiq. |
| 9 | Avtomatik olish | Faol renderdagi ruxsatli faylni uzilishdan so‘ng davom ettirish va xesh tekshiruvi lokal sinaldi. Foydalanuvchi boshlagan FACEIT importida CDN manzili va qayta yo‘naltirishlar sun’iy javoblarda sinaldi. Yangi manbadan avtomatik olish ochiq. |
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
