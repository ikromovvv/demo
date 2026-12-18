# DemoLens 1.1 · Foydalanuvchi tajribasi va qabul mezonlari

2026-12-18 · [Asosiy TZ](PROJECT_REQUIREMENTS.md) §20. Bu ilova 1.0 dagi xavfsizlik, maxfiylik, monetizatsiya va reliz talablarini saqlaydi. 1.0 nusxasi Git tarixida a761b42 da. Quyidagi talablar bajarilgan ishlar ro‘yxati emas. [Eski hisob](TZ_AUDIT.md) faqat 1.0 doirasiga tegishli.

[Settings S01–S10 va 9 bosqichli ish tartibi](SETTINGS_AUDIT_UZ.md) ushbu talablarning bir qismi.

## Dalillar va chegaralar

Chrome’da tizimga kirilgan web versiyaning 14 asosiy yo‘nalishi, hisob va balans menyusi, 26 FAQ javobi, tahlil qilingan Dust2 o‘yini, xarid qilingan 3D oynasi, do‘st bilan solishtirish va tugagan Major tekshirildi. Kuzatuvlar shu sessiyaga tegishli. Narx, kvota, saqlash muddati va mukofotlar raqibdagi misollar. DemoLens’da serverdagi versiyalangan siyosat va foydalanuvchi roziligi amal qiladi.

- **UI** — sahifa yoki boshqaruv ko‘rildi. **Sinov** — oqimning ko‘rsatilgan qismi ishlatildi. **FAQ** — xizmat bayonoti. **Maqsad** — DemoLens uchun qo‘shimcha talab.
- **P0** — birinchi ishlaydigan to‘liq oqim. **P1** — funksional qamrov. **P2** — kengaytirish. Barchasi backlogda qoladi. Har bir ID uchun dalil, qurilma, build, kutilgan va haqiqiy natija qayd etiladi.
- Xarid, tangani ishlatish, obuna, nashr, taklif yuborish, akkauntni o‘zgartirish, o‘chirish va qaytarish bajarilmadi. Mobil ilovalar, moderator, to‘lovchi, tashkilotchi, anonim va bloklangan hisob ichki holatlari alohida test talab qiladi. Yopiq server algoritmlari haqida xulosa chiqarilmaydi.

## Asosiy yo‘l · §4, §5.1–5.5

| ID | Manba va kuzatuv | DemoLens talabi va qabul sinovi |
|---|---|---|
| A01 P0 | [Sozlamalar](https://csdemo.uz/settings) · UI, FAQ 1–3. Steam va FACEIT | Bitta egaga alohida provayderlar bog‘lanadi. Steam OpenID’dan keyin zarur tarix kodi va oxirgi share-code bir marta so‘raladi. FACEIT identifikatori va demo olish vakolati alohida tekshiriladi. Hisob almashganda eski ma’lumot qolmaydi. |
| A02 P0 | [O‘yinlar](https://csdemo.uz/matches) · UI. Tarix, tayyor va olinmagan o‘yinlar | Yangi o‘yin fon sinxronlashida brauzer yopiq paytda ham topiladi. Ruxsatli bepul demo avtomatik olinadi, ochiladi, egasi tekshiriladi, tahlil qilinadi, lahzalar va shaxsiy preview tayyorlanadi. Sahifa ochish, tashqi oyna, fayl tanlash yoki takroriy bosish talab qilinmaydi. Bitta uchrashuvni ikki hodisa yuborsa bitta import. |
| A03 P0 | FAQ 4–6. DEM, GZ, ZST, BZ2, RAR. 4 GiB kirish va chiqish, 30 kunlik yozish oynasi kuzatildi | Qo‘lda import ixtiyoriy. Har format uchun hajm, vaqt va siqish chegarasini oldindan ko‘rsatish. Bitta DEM, xavfsiz yo‘l, shifrlangan va buzilgan arxiv rad etiladi. Eskirgan havola yangilanadi. 403 vakolat muammosi admin paneliga, 429 kutish va qayta urinishga, mos kelmagan versiya aniq holatga o‘tadi. Soxta tayyorlik yo‘q. |
| A04 P0 | UI. FACEIT, Premier, reytingli, community, xarita, sana, reyting | Holat va manba sanog‘i butun tarixdan. Sana bo‘yicha ochiladigan guruh, xarita rasmi, hisob, vaqt, K/D/A, reyting versiyasi, rank, klip soni. Filtr va scroll qaytishda saqlansin. O‘zbek sanasi “17 dekabr”, xom M12 chiqmasin. |
| A05 P0 | [Statistika](https://csdemo.uz/stats) · UI. 8 bo‘lim | Manba, oxirgi o‘yin, davr, o‘yin soni, g‘alaba, ELO va keyingi darajagacha farq. Umumiy reyting, K/D, K/R, ADR, HS%, KAST. Duellarda opening, clutch, trade. Har metrikaga formula, namuna, birlik va izoh. Boshqa formula HLTV 2.1 deb nomlanmaydi. |
| A06 P1 | UI. Nishon, multi, maxsus, bomba, clutch, trend | Umumiy, birinchi o‘q, ko‘ringan raqib va spray aniqligi, TTK. 2K–5K, noscope, wallbang, smoke, blind, MVP, plant va defuse. 1v1–1v5 urinish va g‘alaba. Rating, K/D, ADR, TTK va ko‘rinish aniqligi grafigidan o‘yinga o‘tish. Yetishmagan kuzatuv nolga tenglashtirilmaydi. |
| A07 P1 | [Rekordlar](https://csdemo.uz/records) · UI. 12 karta | Kill, HS soni va ulushi, K/D, ADR, reyting, assist, opening, clutch, MVP, HE va utility zarari. Sanasi, xarita, hisob va manbadan asl o‘yinga o‘tish. Tenglik, nol o‘lim va o‘chirilgan demo testlari. |
| A08 P0 | [Solishtirish](https://csdemo.uz/friends) · Sinov. Do‘st qidirildi va ikki profil ochildi | Do‘stni qidirish, almashtirish, yangilash. Har tomonda alohida Steam/FACEIT filtri, oxirgi 15 tagacha va haqiqiy namuna soni. A05 dagi 6 asosiy + g‘alaba + 3 duel + 5 aim metrikasi. Kam TTK yaxshiroq. Teng, yopiq va mavjud bo‘lmagan statistika g‘olibga ochko bermaydi. Match ichidagi o‘yinchi va jamoa rejimlari saqlanadi. |

## Match va replay · §5.4–5.6

[O‘yin tafsilotlari](https://csdemo.uz/matches) ichida ko‘rilgan 9 varaq. Etalon real Dust2, 22 raund, egasi tomondan 13–9, 10/19/7, R8 uch frag, R12 ikki frag. Shaxsiy demo, akkauntlar va rasm fayllari Git’ga qo‘shilmaydi.

| ID | Kuzatuv | DemoLens talabi va qabul sinovi |
|---|---|---|
| M01 P0 | UI. Match sarlavhasi | Manba, xonaga havola, sana, tomon, hisob, g‘olib, davomiylik, ulashish. To‘liq POV, spawn–o‘lim raundi, kill to‘plami, tanlangan montaj va eng yaxshi lahzadan replay. Mavjud bo‘lmagan rejim sababini ko‘rsatish. |
| M02 P0 | Sinov. Hisob, murabbiy, raundlar | Ikki jamoa, tartiblash, rol, daraja, asosiy, aniqlik, clutch/kirish va taktika varaqlari. Murabbiy o‘rin, o‘lchov va vaqtga bog‘langan tavsiya beradi. Raund jadvali tomon almashganda hisobni buzmaydi. |
| M03 P0 | Sinov. Kill, klatch, duel, birinchi kill, issiqlik xaritasi | Raund va o‘yinchi filtri, kill vaqti va mavjud TTK. Yutilgan/yutqazilgan, 1v2+, 1v3+. 5×5 duel matritsasi, jamoa va o‘yinchi ochuvchi duellari. Kill/o‘lim qatlamlarini mustaqil almashtirish. Nuqta tegishli tickni ochadi. |
| R01 P0 | Sinov. 2D R8, 4×. Radar foni, rangli zonalar, qurol, avatar va ism | Kalibrlangan o‘zimiz yaratgan yoki ruxsatli xarita. A/B, spawn, yo‘llar, to‘siqlar va qavatlar. 3 nazorat nuqtasi 1024 px da ≤5 px xato. Fon yo‘q bo‘lsa haqiqiy kuzatilgan yo‘llarni sxema deb belgilash. Taxminiy yo‘l devor hisoblanmaydi. |
| R02 P0 | Sinov. Ko‘k CT, sariq T, 10 o‘yinchi | Aniq yo‘nalish, o‘z o‘yinchisi halqasi, ismlar to‘qnashganda ustuvorlik, o‘lganlar belgisi. Har ikki jamoa kartasida jon, pul, qurol, utility, zirh, hisob va holat mavjud tickdan. Avatar yo‘q bo‘lsa bosh harf. Bir joyda 5 kishi turganda tanlangan ism to‘liq ko‘rinadi. |
| R03 P0 | Sinov. Harakat, punktir granata va tutun | Bir xil vaqt bazasida traektoriya, portlash, smoke, flash, HE, olov, C4, defuse, kill chizig‘i va feed. Haqiqiy uchish nuqtalari bo‘lmasa to‘qilmaydi. Orqaga qaytishda eski effekt qolmaydi. Teleport, o‘lim va raund orasida interpolatsiya yo‘q. |
| R04 P0 | Sinov. Raqamli raundlar, tanaffus, soat, slider va zoom | G‘olib rangi, 12-raunddan keyin 5–7 va tomon almashuvi, OT, freeze va bomba soati. Pauza, 0.5/1/2/4×, sudrash, zoom, reset, to‘liq ekran, klaviatura, sensor. Killga sakrash xatosi ≤1 namuna. Zoom event va xaritani birga suradi. |
| R05 P0 | Maqsad. Ravonlik | 60 Hz desktopda 60 s R8 uchun p95 kadr vaqti ≤20 ms, o‘rta telefonda ≤34 ms. Yuklangan raund ichida seek p95 ≤100 ms. 20 raund almashinuvida eski so‘rov, audio va animatsiya to‘xtaydi. 390/768/1366/2560 px hamda DPR 1/2 da skrinshot va profil saqlansin. |
| R06 P1 | [3D](https://csdemo.uz/replay3d) · Sinov va FAQ 17. Avval ochilgan Dust II boshqaruvi | Mos xaritalar, tayyorlanish, bir martalik kirish, qayta ochishda takror to‘lovsiz. POV, kuzatish, erkin kamera, o‘yinchi, 0.25–4×, HUD, ovoz darajasi, hodisalar, sozlamalar, fullscreen. Ovoz yo‘q bo‘lsa boshqaruv o‘chiq. 2D bilan bitta tick. Rekonstruksiya va native yozuv farqi ko‘rinadi. |

## Video va shaxsiy sozlash · §5.5, §5.7, §7

| ID | Kuzatuv | DemoLens talabi va qabul sinovi |
|---|---|---|
| V01 P0 | [Kliplar](https://csdemo.uz/clips) · UI, FAQ 7 | Sevimli, ace, 4K, 3K, clutch, ninja defuse, pichoq, Zeus va to‘plam. Holat, ommaviylik va xarita filtri. Karta orqali raund, 2D, hisob, davomiylik, ijro, yuklash va ruxsatli nashr. Tayyor video o‘chsa asl lahza qoladi. |
| V02 P0 | [Super montaj](https://csdemo.uz/templates) · UI. Preview, narx, 9 ta Deagle yoki turli slotlar, yetishmagan balans | Har shablon uchun preview, uzunlik, qurol va sahna qoidalari, kerakli/mavjud frag soni, narx. Barcha kill, avtomatik eng yaxshi raundlar va bir nechta match. Yetishmagan slotda aniq sabab va mos shablon taklifi. Bitta frag takrorlanmasin. Qo‘lda tanlash ixtiyoriy. |
| V03 P0 | FAQ 8–9. Eksport | 16:9, 9:16, 1:1, 4:3, stretched, sifat va FPS, X-ray, HUD demo/player/off, logo va kartani boshqarish. Raqib POV har killdan so‘ng yoki yakunda. To‘liq raund uchun mos kelmagan parametr o‘chadi. Narx va GPU imkoniyati tasdiqdan oldin tekshiriladi. |
| V04 P0 | Maqsad. Avtomatik montaj | Tempo, urg‘u, slow motion, freeze, shake, intro/outro, rang, ism va logotip profili. Buyurtma → navbat → yozuv → tekshiruv → shaxsiy pleyer. Agent uzilsa takroriy to‘lovsiz tiklash. Event oynasi qisqarsa qayta yozish yoki xato. 10 kill uchun 10 isbot kadri, audio, FPS va sinxronlik tekshiriladi. |
| V05 P1 | FAQ 10–12. Ovoz, Fun va shaxsiy trek | Ovozli chat standartda o‘chiq. Rozilik va mavjudlikda Follow POV, hamma, jamoa, raqib. Kamera almashsa jamoa manbai saqlanadi. Huquqi bor musiqa uchun AAC/M4A/MP3/OGG/WAV, benchmark 10 × 30 MiB. Ishlatilayotgan trek o‘chmaydi. Original kulgili modellar faqat offline eksportga va mos ishchida qo‘llanadi. |
| V06 P1 | [Jihozlar](https://csdemo.uz/loadouts) · UI | Nomlangan to‘plamlar, CT/T agenti, qo‘lqop, pichoq va qurol slotlari. Asl holat, qidirish, preview, saqlash va montajda tanlash. Faqat huquqi bor materiallar. Real o‘yin inventari o‘zgarmaydi. |
| V07 P1 | [Nishon](https://csdemo.uz/crosshair) · UI | Import, validatsiya, kod va buyruq nusxasi, reset, tasodifiy, saqlangan variantlar. 1/2/4/8×, fonsiz va xarita foni. Statik/dinamik, doira, kvadrat, burchak, nuqta, rang, kontur, oraliq, uzunlik, qalinlik, alpha, T va recoil. Kodni qayta import qilishda parametrlar teng. |
| V08 P0 | FAQ 13–14. 14 kun, kamida 24 soat oldin eslatma | Haqiqiy saqlash muddati har klipda ko‘rinadi. Navbatni bekor qilish va yakuniy nosozlik uchun dastlabki to‘lovchiga bir marta qaytarish. Tayyor klipni o‘chirishda qaytarilmaydi. Faol va moderatsiyadagi holatda server ruxsatni tekshiradi. Muddati o‘tgach havola ishlamaydi. |

## Jamiyat, turnir va xizmat · §5.8–5.12, §6–11

| ID | Kuzatuv | DemoLens talabi va qabul sinovi |
|---|---|---|
| C01 P1 | [Reels](https://csdemo.uz/feed) va profil · UI, FAQ 15 | Obunalar, tavsiyalar, hafta. Profil rasmi, nick, ELO, K/D, postlar, obunalar, obunachilar, statistika va shaxsiy varaqlar. Video dastlab yopiq. Nashr va qaytarib olish alohida. Like, izoh, kuzatish, blok va shikoyat. Yopiq klip ikkinchi hisobga feed yoki URL orqali chiqmaydi. |
| C02 P2 | FAQ 16. Haftalik tanlov | Asia/Tashkent dushanba 00:00 dan yangi haftagacha match sanasi bo‘yicha saralash. Qoidalar, vaqt chegarasi, like, tenglik, suiiste’mol auditi va yagona mukofot. Eski matchni qayta joylash hisobni yangilamaydi. |
| C03 P0 | [Turnirlar](https://csdemo.uz/tournaments) va [Major](https://csdemo.uz/tournaments/1679310) · Sinov | Ruxsatli professional manba va mahalliy turnirlar alohida. Jonli, kelasi, tugagan, sana, liga, 32 jamoa, rank, tarkib, bosqichlar, jadval, pley-off, BO3/5, uchinchi o‘rin va final. Natija tuzatilsa bog‘liq setka yangilanadi. Manba uzilsa oxirgi yangilanish ko‘rinadi. |
| C04 P0 | Maqsad. Mahalliy musobaqa | Tashkilotchi, yakka va jamoaviy kirish, joy limiti, tasdiq, qur’a, natija, nizo, bekor qilish, match va highlight havolasi. Oxirgi bitta joyga ikki arizadan bittasi o‘tadi. Havola ochilishi tarkibni o‘zgartirmaydi. |
| C05 P1 | Balans oynasi · UI, FAQ 18–21 | To‘ldirish, balans va tranzaksiyalar, bonus, taklif, promokod. Narx serverdan. Misol sifatida UTC+5 bo‘yicha kunlik 4+1 va 18 limit, taklifdagi uch hodisa 10/5/20. Muallif kodi birinchi 24 soat va xaridgacha, taklif ustun. Sovg‘a kodi muddatli, bir ID uchun bir marta. Callback qaytarilsa ikki marta yozilmaydi. |
| C06 P0 | FAQ 22–23. Telegram va avtomatik tahlil | Telegram ulash/uzish, Mini App, ichki va push xabarlar, klip muddati va tayyorlik, faylni alohida yetkazish. Yetkazish uzilsa faqat shu qo‘shimcha qaytariladi. Pullik avtomatlashtirish rozilik, per-match va oylik limit bilan. Egasi tarkibda bo‘lishi kerak. Balans yetmasa o‘tkazib yuborish va sabab. Bepul statistika davom etadi. |
| C07 P0 | Profil menyusi va Sozlamalar · UI, FAQ 24 | Hisob qo‘shish, almashtirish, identifikator nusxasi, yopiq hisob, email tasdiq, parol, faol sessiyani uzish va chiqish. Ulanishni bekor qilish fon ishlarini to‘xtatadi. AI uchun minimal taxallusli dalil, rozilik va o‘chirish. Kirish kodi, token va imzolangan URL logga tushmaydi. |
| C08 P1 | UI, FAQ 25. Tillar va ko‘rinish | UZ/RU/EN/UK/KK va mavjud qo‘shimcha tillar. Avtomatik, yorug‘, qorong‘i, okean, binafsha, qum va zumrad mavzulari. Mavsumiy effektni o‘chirish, reduced motion, kontrast, klaviatura fokuslari. Sana va birliklar til bilan almashadi. |
| C09 P1 | [Qo‘llanmalar](https://csdemo.uz/guides), [FAQ](https://csdemo.uz/faq) · UI, FAQ 26 | Video, subtitr va matn, qidiriladigan yordam, 26 mavzuning har biri uchun mahalliy javob. Kontekstli yordamga match/klip/to‘lov ID va tahrirlanadigan xato matni. Maxfiy maydonlarni olib tashlash. Telegram, App Store va Google Play havolalari faqat haqiqiy manzil bilan. |
| C10 P0 | Barcha ekranlar · Maqsad | Desktopda guruhlangan menyu va yuqori panel, mobil pastki navigatsiya, bitta asosiy amal. Bildirishnomalar soni, til, profil, izlash, balans doim topiladi. Yuklanmoqda, bo‘sh, rad etilgan, offline, muddati tugagan va qayta tiklanish holatlari. 390 px da gorizontal sahifa scrolli yo‘q. |

## Reliz dalili · §12–17

1. A02 → M01 → R01–05 → V02–04 zanjiri yangi FACEIT va Steam matchida qo‘lda fayl ko‘chirmasdan, xizmat qayta ishga tushirilgandan keyin ham bajarilsin. 403 holatini testdan o‘tgan avtomatik import deb sanamang. §5.12 API va mavjud mobil, admin, xavfsizlik talablarini alohida tekshiring.
2. Bir xil qurilma, tarmoq, kesh va o‘yin bilan har ikki tizimda kamida 30 o‘lchov. Sovuq va iliq p50/p95, LCP, INP, CLS, birinchi replay kadri, seek, GPU va xotira, import, navbat va MP4 vaqti alohida. Maqsad LCP ≤2.5 s, INP ≤200 ms, CLS ≤0.1. Tezroq degan xulosa faqat taqqoslanadigan dalil bo‘lsa. Og‘ir parser va hisoblashlarda Go/Rust variantini bir xil kirish va teng natija bilan profillash.
3. Qabul qaydi har ID uchun ochiq, qisman, bloklangan yoki tasdiqlangan holatda yuritiladi. Mahalliy, CI, staging va provayder sinovi alohida. Maxfiy ma’lumotli screenshotlar repoga kirmaydi. Nosoz release’da yangi fon ishlarini o‘chirib, avvalgi o‘qish rejimi va tarixni saqlash kerak.


## 2026-12-18 · UI

[Ichki menyular, qabul mezonlari va lokal sinov](UI_AUDIT_UZ.md). Avval UI tekshiriladi. C03 asosiy turnirlar sahifasi API orqali professional natijalarni ko‘rsatadi. C04 yaratish interfeysi bu sahifadan chiqariladi.
