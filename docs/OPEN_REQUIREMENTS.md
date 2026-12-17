# TZ bo‘yicha qolgan 19 ta ish

[§14](PROJECT_REQUIREMENTS.md) vazifalari 09117db holatida teng vazn bilan hisoblangan. 37 ta bandda asosiy yechim mavjud. Qolgan 19 bandning ayrimlarida kod bor, ayrimlari uchun mustaqil sinov yoki tashqi qaror kerak. [Ish rejasi](PRODUCTION_PLAN.md) sinovlar va reliz dalillarini alohida yuritadi.

## A guruhi · Manbalar va haqiqiy sinovlar

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 1 | Steam kirishi va match tarixi | Ruxsatli kirish va takrorlanadigan match aniqlash sinovi. Parol yoki sessiya cookie fayli olinmaydi. |
| 2 | GC orqali demo olish | Ruxsatli usul, protokol chegaralari va takroriy sinov. |
| 3 | FACEIT | Metadata va demo olish huquqlarini alohida tasdiqlash. Foydalanuvchi boshlagan import ishlaydi. |
| 4 | Demo mavjudligi muddati | [Manba bo‘yicha vaqt tamg‘ali kuzatuvlar](../scripts/DEMO_AVAILABILITY.md), oxirgi muvaffaqiyat va birinchi rad javobi. |
| 5 | Parser aniqligi | [Anonim hisobot](../services/parser-worker/BENCHMARK.md), [oldingi 14 ta FACEIT matchi](PHASE0_REPORT.md), yangi mustaqil highlight yorliqlari, boshqa manbalar va xato sabablari. |
| 6 | Desktop OS mosligi | Har qo‘llanadigan OS’da papkaga ruxsat, navbatni tiklash va bekor qilish. |
| 7 | Replay va video | Windows CS2, HLAE va GPU’da haqiqiy demo, sinxron ovoz va FFprobe natijasi. |
| 8 | Mos matchni aniqlash | Barqaror manba ID, takroriy yuklash va qayta urinish sinovlari. |
| 9 | Avtomatik olish | Ruxsatli manbadan faylni olish, uzilishni tiklash va xesh tekshiruvi. |
| 10 | Qo‘shimcha CS2 manbasi | Ruxsatli adapter, manba qoidalari va real javob bilan moslik testi. |

## B guruhi · Desktop, replay va mobil

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 11 | Birinchi desktop OS | [Imzo tekshiruvi](../agent/rust-core/README.md), ishonchli tarqatish, Windows o‘rnatish va yangilashda lokal navbat saqlanishi. |
| 12 | 3D replay | Qayd etilgan balandliklar bor. Ruxsatli xarita, kamera ma’lumoti va real demo bilan aniqlik ochiq. |
| 13 | iOS va Android | Web bilan imkoniyatlarni solishtirish, SecureStore, login, bildirishnomalar va do‘kon buildlarini haqiqiy qurilmada tekshirish. |

## C guruhi · AI, xizmatlar va server

| № | Band | Yakunlash uchun dalil |
|---|---|---|
| 14 | AI bahosi | [Model nomi yashirilgan baholash](../services/core-api/aigw/README.md), sakkiz tilda mustaqil baholar va kelishmovchilik hisoboti. |
| 15 | Reklama | Provayder va maxfiylik talablari tasdiqlangach Free rejimida ishlash, Pro uchun yashirish, asosiy ish uzilmasligi. |
| 16 | Obuna va to‘lov | Takroriy hodisa, muddat uzayishi, bekor qilish va qaytarish sinovlari. Jonli to‘lov operatori tasdiqlanmagan. |
| 17 | Pro va Team huquqlari | Operator navbati huquqi mavjud. Boshqa jamoa funksiyalari, tarif o‘zgarishi va maxfiylikni tekshirish. |
| 18 | Mintaqalar | Til va vaqt mintaqasi bor. Tanlangan bozorlar uchun mavjudlik, kechikish va huquqiy talablar. |
| 19 | Masshtablash | Kichik serverda aralash yuklama, CPU, RAM, p95, o‘tkazuvchanlik va tiklash sinovlari. |

Raqamlar shu ro‘yxatga tegishli. Avvalgi [25 band](SELECTED_WORK.md) o‘z raqamlarini saqlaydi. Yakuniy chiqarish uchun §13.2 dalillari ham talab qilinadi.
