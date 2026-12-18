# DemoLens 1.1 · Sozlamalar auditi va ish tartibi

**2026-12-18 · Reja tasdiq kutmoqda.** [Asosiy TZ](PROJECT_REQUIREMENTS.md) §20 va [35 ta mahsulot talabi](PRODUCT_ACCEPTANCE_UZ.md) bilan birga o‘qiladi. Quyidagi 10 band A01, C05–C08 va C10 ni batafsil ochadi. Ular eski 56 bandga qo‘shib sanalmaydi.

## Tekshiruv xulosasi

[CSdemo Settings](https://csdemo.uz/settings) oynasida profil, integratsiyalar, maxfiylik, ko‘rinish, umumiy sozlamalar, email va seanslar tekshirildi. Steam qo‘llanmasi, FACEIT tafsiloti va til menyusi ochildi. Akkaunt sozlamasi o‘zgartirilmadi. Kod yuborish, haqiqiy ulash/uzish, bonus, parol, boshqa sessiyani yopish va yopiq profilning ikkinchi hisobdan ko‘rinishi sinovdan o‘tmadi.

[DemoLens Settings](../apps/web/app/(app)/settings/page.tsx) kodida profil, maxfiylik, limitlar, eksport, agent, API, webhook, bildirishnoma, xavfsizlik va hudud bo‘limlari bor. Mahalliy oynada akkaunt, Steam, desktop agent, telefon, til va FACEIT sarlavhalari ko‘rindi. Profil so‘rovi tugamaganda ham ulash tugmasi chiqishi mumkin. Avval shu holat tekshiriladi.

| ID | CSdemo’da kuzatilgan | DemoLens uchun qabul mezoni |
|---|---|---|
| S01 | Profil, avatar, nick, daraja, ELO va nusxa olish | Ochiq ID bir bosishda nusxalanadi. Holatlar yuklanmoqda, ulangan, ulanmagan, muddati tugagan va xato deb ajratiladi. Akkaunt almashganda avvalgi ma’lumot o‘chadi. |
| S02 | Steam, Premier va Competitive, ochib-yopiladigan ovozsiz video | Steam paroli olinmaydi. Namuna kodli yo‘riqnoma yopilsa ijro to‘xtaydi. Tarix ruxsati bir marta sozlanadi. Takror kirishda qayta so‘ralmaydi. |
| S03 | FACEIT kartasida nick, ELO, daraja va ulangan holati | Kirish, tarix va demo vakolati alohida. Oxirgi sinxronlash va keyingi urinish ko‘rinadi. 403 da foydalanuvchidan fayl so‘ralmaydi. Serverga vakolat qaytgach navbat tiklanadi. |
| S04 | Telegram, klip tayyorligi va o‘chirish eslatmasi | Ulanmagan holatda sabab ko‘rinadi. Ulangach xabar, fayl va muddat kanallari mustaqil. Uzilganda yuborish to‘xtaydi. Tayyor faylni yuborish alohida rozilik bilan. |
| S05 | Bot ulanganidan keyin kanal bonusi | Obuna serverda tekshiriladi. Takror so‘rov ikkinchi mukofot bermaydi. Shart, qolgan vaqt, limit va tarix ko‘rinadi. |
| S06 | Yopiq profil va tasdiqlangan obunachilar | Egasi, mehmon, so‘rov yuborgan, tasdiqlangan va bloklangan hisoblar bilan profil, statistika, feed, qidiruv va media havolasi tekshiriladi. Ochiq profil yopiq klipni avtomatik e’lon qilmaydi. |
| S07 | Avtomatik, Marvarid, qorong‘i, Okean, Binafsha, Qum va Zumrad | Qurilma tanlovini saqlash. Avtomatik rejim OS bilan almashadi. 7 rejimda grafik, jadval, radar va fokus o‘qiladi. |
| S08 | EN, RU, UZ, UK, KK va qishki effekt | Qo‘shimcha mavjud tillar saqlanadi. Sana, son, FAQ va xatolar tanlangan tilda. Effekt kamaytirilgan harakat rejimida hamda replay paytida o‘chadi. |
| S09 | Email maydoni, kod yuborish, parol o‘rnatish | Yaroqsiz emailda yuborish yopiq. Bir martalik kod muddati, qayta yuborish oralig‘i va urinish limiti tekshiriladi. Tasdiqlanmaguncha parol bilan kirish ochilmaydi. |
| S10 | Joriy qurilma, mamlakat, so‘nggi faollik, boshqa seanslar bo‘sh holati va chiqish | Joriy, tanlangan boshqa va barcha boshqa sessiyalarni boshqarish. Bekor qilingan sessiya keyingi so‘rovda rad etiladi. Oxirgi kirish usulini tasodifan uzish mumkin emas. |

## Tasdiqdan keyingi tartib

| № | Ish | Bosqich tugaganini ko‘rsatadigan dalil |
|---|---|---|
| 1 | Ishchi nusxani tekshirish, Settings va profil holati · S01–03, S06, S09–10 | TypeScript va regressiya sinovlari, ikki akkaunt, sessiya almashuvi va ulanish holatlari. |
| 2 | FACEIT va Steam avtomatik importi · A01–04 | Brauzer yopiq paytda yangi match → demo → tahlil. Ikkinchi sinxronlash dublikat yaratmaydi. FACEIT Downloads ruxsatisiz jonli qabul ochiq qoladi. |
| 3 | 2D replay va match tafsilotlari · M01–03, R01–05 | Dust2 R8 va R12, kalibrlangan xarita, HUD, taktika, zoom, seek va telefon/desktop kadr vaqti. |
| 4 | Super montaj va render navbati · V01–04, V08 | Haqiqiy navbatdan shaxsiy MP4, fraglar soni, audio va uzilishdan tiklanish. 1440p120 vertikal buyurtma alohida tekshiriladi. |
| 5 | Statistika, rekordlar, do‘st va jamoa taqqoslash · A05–08 | 8 bo‘lim, 12 rekord, 15 metrika, ikki hisob va yopiq profil testi. |
| 6 | Professional va mahalliy turnirlar · C03–04 | Manbasi tasdiqlangan jadval va setka, mahalliy ro‘yxatdan final va nizogacha sinov. |
| 7 | 3D replay, audio, jihoz, nishon · R06, V05–07 | Kamera va tick mosligi, mos kelmaydigan parametrlar, qayta ochish va eksport. |
| 8 | Reels, Telegram, bonus va AI · C01–02, C05–07, S04–05 | Yopiq nashr, haftalik tanlov, rozilik, limit va takroriy to‘lovdan himoya. |
| 9 | Mavzu, til, mobil, yordam va reliz · C08–10, S07–08, TZ §12–17 | Har bosqichdagi UI tekshiruvlarini takrorlash, 26 FAQ mavzusi, yuklama, xavfsizlik, tiklash va CI/staging hisoboti. |

**Hozirgi dalil.** 71 FACEIT yozuvi olindi. Bitta real Dust2 demo alohida olindi. 1080p60 montajda 10 frag tekshirildi. Bu avtomatik import yoki navbat sinovini yopmaydi. 2D o‘zgarishlari qoralama. 1.0 bazasidagi 41/56 yangi TZning bajarilish foizi emas. Yangi bosqichlar foydalanuvchi tasdig‘idan keyin tartib bilan boshlanadi.
