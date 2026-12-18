# Tanlangan 25 band

## 2026-12-18 · [TZ 1.1 va 35 ta qabul mezoni](PRODUCT_ACCEPTANCE_UZ.md)

Mahalliy /montage sahifasi 5 uslubni taklif qiladi. Avtomatik tanlov R8 va R12 ni ajratdi. /compare bitta o‘yin ichida ishlaydi. /tournaments mahalliy ro‘yxatni filtrlaydi. Yangi talablar eski 56 ishga qo‘shib sanalmaydi.

## 2026-12-18 · FACEIT va haqiqiy POV

[Dastlabki 19 ish](OPEN_REQUIREMENTS.md) ichida FACEIT huquqlari (3) va mos matchni aniqlash (8) tasdiqlandi. Data API 71 ta match qaytardi. Tarixdagi eng so‘nggi o‘yin tarkibi, holati, demo havolasi va takroriy import tekshirildi. Imzolash so‘roviga HTTP 403 qaytgani sababli [avtomatik yuklash](FACEIT_DOWNLOADS_REQUEST.md) (9) qisman bajarilgan.

Chrome’dagi **Watch Demo** orqali olingan de_dust2 demosida 22 raund va K/D/A 10/19/7 tasdiqlandi. [Windows’da yozilgan](WINDOWS_HANDOFF.md) 12-raund lavhasi yopiq saqlandi. Operator navbati ochiq. [§14 hisobi va CSdemo bilan solishtirish](TZ_AUDIT.md) alohida yuritiladi. 56 banddan 41 tasida asosiy yechim bor (73,2%).

## 2026-12-18 · FACEIT tarixini tekshirishdan oldingi takroriy POV sinovi

0.8.13 bilan oflayn CS2 POV va ovoz tasdiqlandi. [Windows jurnali](WINDOWS_HANDOFF.md) va [56 band bo‘yicha hisob](TZ_AUDIT.md) yangilandi. Steam va FACEIT tarixidan haqiqiy matchni avtomatik topish hamda yuklash alohida tekshiruv talab qiladi.

## 2026-12-18 · Replay sinovi

Ochiq Mirage demosi bilan 9 raund pozitsiyalari, heatmap, takroriy import va kirish huquqi SQLite va PostgreSQL bazalarida tekshirildi. [0.8.12 sinovlari](PRODUCTION_PLAN.md) va [HLAE muammosi](WINDOWS_HANDOFF.md) qayd etildi. CS2 ichida POV yozuvi ochiq.

## 2026-12-18 · 4, 5, 15 va 32–34-bandlar

Web va mobil mijozlarda tarif limitidan tashqaridagi API kalitlari va webhooklar sakkiz tilda belgilandi. FACEIT tarixi noma’lum qiymatlarni saqlaydi. To‘liq bo‘lmagan yozuvlar yangi mijozga alohida parametr bilan beriladi. Windows agenti 0.8.11 da apparat tekshiruvi va HUD fayl manzillari tuzatildi. [Windows dalillari](WINDOWS_HANDOFF.md) va [sinov cheklovlari](PRODUCTION_PLAN.md) qayd etildi. Jonli provayder, telefon va CS2 qabul sinovlari ochiq.

2026-12-17 · [TZ](PROJECT_REQUIREMENTS.md) · [Sinov va reliz dalillari](PRODUCTION_PLAN.md)

Raqamlar foydalanuvchi tanlagan ro‘yxatga mos. Lokal tekshiruv, CI va jonli qabul natijalari alohida qayd etiladi. Windows va GPU sinovi yakunda foydalanuvchi bilan bajariladi.

| № | Ish | Hozirgi holat va keyingi tekshiruv |
|---|---|---|
| 1 | Mobil radar va heatmap | Lokal Expo eksporti o‘tdi. Litsenziyali radar va haqiqiy qurilma kerak. |
| 2 | Mobil push | Android va iOS uchun ixtiyoriy push, sessiyaga bog‘lash va bekor qilish qo‘shildi. EAS, FCM va APNs bilan qurilmada tekshirish ochiq. |
| 3 | Mobil ijtimoiy kirish | Steam, FACEIT, Google va Discord uchun tizim brauzeri, bir martalik kod va 2FA qo‘shildi. Haqiqiy qurilma va provayderlarda tekshirish ochiq. |
| 4 | Mobil akkaunt | Mobil 2FA, API kalitlari, webhooklar va akkauntni o‘chirish qo‘shildi. Sozlamalardan desktop agentni tasdiqlab uzish mumkin. Telefonda sinash kerak. |
| 5 | Mobil integratsiyalar | FACEIT import va Telegram ulanishi qo‘shildi. Import vaqtida akkaunt va saqlash limiti qayta tekshiriladi. Jonli xizmat va qurilma tekshiruvi ochiq. |
| 10 | Taqqoslash | Web va mobilda ikki o‘yinchi yoki ikki jamoa uchun 7, 30 yoki 90 kunlik taqqoslash. Haqiqiy qurilma va staging tekshiruvi ochiq. |
| 11 | Faollik va bloklash | Web va mobil bloklash hamda o‘yinlar lentasi qo‘shildi. Haqiqiy qurilma va staging tekshiruvlari ochiq. |
| 12 | Yordam | Web, admin va mobil tiketlar uchun yopiq fayllar qo‘shildi. Staging va telefon sinovi ochiq. |
| 13 | Turnirlar | Jamoa egasi ro‘yxatdan o‘tadi. Hisobni raqib tasdiqlaydi yoki tashkilotchi hal qiladi. Staging va mobil qurilma sinovi ochiq. |
| 14 | Jonli yangilanish | Webda demo tahlili, bildirishnomalar, render navbati va agent holati uchun WebSocket, qayta ulanish va REST orqali davriy tekshirish qo‘shildi. Mobil ilovada bosh sahifa, matchlar, highlight, video va bildirishnomalar yangilanadi. Faol demo yuklash REST orqali tekshiriladi. Agentlar ro‘yxati web va mobil ilovada yangilanadi. Haqiqiy telefon va staging tekshiruvi ochiq. |
| 15 | Lokalizatsiya | EN, UZ, RU, TR, ES, PT, DE va FR web va mobil ilovaga qo‘shildi. Saqlangan tanlov tizim tilidan ustun. Standart til inglizcha. Hudud, vaqt mintaqasi va 12 yoki 24 soatlik format tanlanadi. CI kataloglar va o‘rinbosarlarni tekshiradi. Coach sakkiz tildan birini tanlaydi. Render agentining yordam va holat oynalari hamda video HUD sakkiz tilda. Jonli AI javoblari, huquqiy tarjimalar, desktop ilovasi va qurilma sinovlari ochiq. |
| 16 | AI provayderlari | Anthropic va ixtiyoriy OpenAI-compatible adapter. Provayder, model va tarifni operator belgilaydi. Jonli tekshiruv ochiq. |
| 17 | Oqimli AI chat | Web va mobil chatda Anthropic va OpenAI-mos oqimdan javob uzunligi ko‘rsatiladi. To‘liq matn tekshiruvdan keyin chiqadi. Uzilish va sarf hisobi lokal sinaldi. Oqim o‘chirilganda JSON javobi olinadi. Telefon, proksi va jonli provayderlar sinovi ochiq. |
| 18 | Raund tahlili | Web va mobil ilovada qayd etilgan voqealar, vaqt va tahlil savollari. Real demo va qurilma sinovi ochiq. |
| 19 | Mashq rejasi | Web va mobil ilovada shaxsiy mashqlarni belgilash va belgini olib tashlash mumkin. Holat serverda saqlanadi. Qurilmalararo staging sinovi ochiq. |
| 20 | AI baholash | Oflayn baholash va xarajat testlari qo‘shildi. Sakkiz tilda 32 sintetik misol, chat, oqimli javob, kesh, asossiz raqamlar va xarajat hisoblari lokal tekshirildi. Mustaqil etalon, jonli provayder va mutaxassis bahosi ochiq. |
| 21 | Montaj | 1:1 MP4, Kvadrat shabloni va agentning mosligini tekshirish qo‘shildi. Web va mobil ilovada 5 tagacha shaxsiy uslub qurilmada saqlanadi. Agent avval FFprobe va NVENC bilan bir kadrni tekshiradi. HUD tasdiqlanmagan kill va assist hisobini tire bilan ko‘rsatadi. 4K uchun operator narxi va mos agent talab qilinadi. Web va mobil eksportda HUD tili alohida tanlanadi. Server mos agentni kredit yechishdan oldin tekshiradi. Maxsus grafikalar, tarif tasdig‘i va Windows GPU sinovi ochiq. |
| 22 | Highlight | Lokal klassifikatsiya va baholash sinovlari o‘tdi. Real etalon bilan tekshirish kerak. |
| 23 | Parser statistikasi | Solishtirish vositasi tayyor. Ruxsatli demo va tekshirilgan natijalar yo‘q. |
| 24 | Team flash | O‘zini ko‘r qilish ajratildi, o‘lchov yo‘q bo‘lsa xulosa berilmaydi. Real etalon kerak. |
| 29 | OAuth boshqaruvi | Tahrir, sirni yangilash va moderatsiya lokal tekshirildi. Staging ochiq. |
| 31 | Mobil bog‘liqliklar | Toza npm ci, audit 0, Expo eksportlari o‘tdi. |
| 32 | Xavfsizlik | OAuth, import xatolari, bir martalik kod va 2FA tekshirildi. Mobil server manzili va token bir yozuvda saqlanadi. Eski sessiyadan kech kelgan javoblar tekshiriladi. Windowsda paket fayllari ro‘yxat va SHA-256 orqali tekshiriladi. Qurilmada sinov, to‘liq audit va reliz sinovi ochiq. |
| 33 | Yuklama | Reyting uchun SQL so‘rovlari 104 tadan 1 taga tushdi. Web va mobil ilova 25 tadan qator ko‘rsatadi. Lokal tayyorlik sinovi va do‘stlar lentasi uchun PostgreSQL o‘lchovi o‘tdi. 10 akkaunt bo‘yicha saqlash hajmi bitta SQL so‘rovida olinadi. MP4 agentdan 256 KiB bo‘laklarda uzatiladi. Kichik serverda CPU, RAM va latency o‘lchovlari kerak. |
| 34 | Monitoring va tiklash | Go tekshiruvi va lokal tiklash o‘tdi. Staging, navbatchi va off-site tiklash sinovlari ochiq. |

## 2026-12-18 · 5 va 32-bandlar

Render agenti 0.8.3 foydalanuvchi yuklab olgan FACEIT faylini birinchi yuborishdan oldin akkauntga bog‘laydi. Qayta ulanishda boshqa akkauntga yuborish, takroriy fayl va buzilgan tarix lokal tekshirildi. Ruxsatli avtomatik manba va jonli sinov ochiq.

## TZ §4.2 va §5.2 · Desktop

[Oflayn Rust navbati](../agent/rust-core/README.md) qo‘shildi. Bitta papkaga ruxsat, SHA-256 bilan takroriy fayllarni aniqlash, pauza, bekor qilish va uzilishdan keyingi qayta urinishlar lokal tekshirildi. Bu tanlangan 25 banddan tashqari ish. Rust CLI bitta tekshirilgan demo nusxasini lokal Python parserga uzatadi. Sun’iy javob va buzilgan fayl bilan tekshirildi. Haqiqiy demo aniqligi, akkauntga bog‘langan sinxronlash, Tauri interfeysi va real Windows tekshiruvi ochiq.

## Kichik serverlar

Hot path o‘zgarishlarida bir xil kirish va bir xil javob bilan vaqt va xotira sarfini solishtiring. Go yoki Rust yordamchisi faqat o‘lchangan foyda bo‘lsa qo‘llanadi. Doimiy qo‘shimcha jarayonlar va parallel ishlar sonini cheklang. TZ §4 dagi desktop Rust orkestratsiyasi va Python parser chegarasini saqlang.

2026-12-17 · 29 va 32 bilan bog‘liq [Rust qurilma boshqaruvi](../agent/rust-core/README.md#optional-device-pairing) uchun akkauntni tekshirish, uzish va kalitni bir marta yangilash lokal sinovlardan o‘tdi. Haqiqiy OS omborlari va staging tekshiruvi ochiq. Bu §14 dagi desktop vazifasining bir qismi.

2026-12-17 · 32 bo‘yicha [shaxsiy xulosani yuborish](../agent/rust-core/README.md#send-one-private-summary) alohida tasdiq talab qiladi. Yuborishni o‘chirganda ham egasi eksport va o‘chirishdan foydalana oladi. Haqiqiy HTTPS va qurilma sinovi ochiq.

2026-12-17 · 15 va 32 bilan bog‘liq [desktop navbati](../apps/desktop/README.md) sakkiz tilda ishlaydi. Lokal ruxsat va interfeys sinovlari ishlatildi. Windows oynasini haqiqiy fayllar bilan tekshirish kerak.

2026-12-17 · 21, 33 va 34 uchun [GPU navbati](GPU_WORKER_RUNBOOK.md#recovering-disconnected-workers) uchta uzilishdan so‘ng ishni yakunlaydi. Parallel qaytarish va xabarnoma, shuningdek bo‘sh navbat uchun bitta SQL so‘rovi PostgreSQL’da tekshirildi. Haqiqiy GPU va jonli xabarnoma alohida qoladi.

2026-12-17 · 21, 32, 33 va 34 uchun [operator GPU limitlari](GPU_WORKER_RUNBOOK.md#limit-concurrent-operator-work) qo‘shildi. Shaxsiy qurilma alohida ishlaydi. Haqiqiy GPU budjeti, narx va operator limitlari egasi tomonidan belgilanadi.

2026-12-17 · 15 va 21 uchun web va mobil shablonlar HUD ranglarini saqlaydi. Ko‘p matchli montajda rang o‘zgarsa narx qayta tasdiqlanadi. Eski agent mos kelmasa yangi rangli eksportga kredit yechilmaydi. Windows GPU sinovi alohida qoladi.

2026-12-17 · 15 va 21 uchun sakkiz tilda kirish va yakun yozuvi hamda matnli logo saqlanadi. Ko‘p matchli montajda yozuvlar faqat birinchi va oxirgi manbaga tushadi. Qisqa videoda nishon markazi va audio sintetik sinovlarda tekshirildi. Windows GPU va telefon sinovi ochiq.

2026-12-17 · 15 va 21 uchun bir rangli logo web va mobil shablonlarga qo‘shildi. 32 bo‘yicha ikkita akkaunt va mobil saqlashdagi uzilish tekshirildi. 33 bo‘yicha 300 ta logoli yozuvning JSON hajmi va vaqti o‘lchandi.

2026-12-17 · 32 va 33 uchun demo, replay va MP4 ko‘rsatkichlari ikki akkaunt va eski yozuvlar bilan sinaldi. Yangi limitlar faqat ogohlantiradi. Haqiqiy qurilma sinovi ochiq.

2026-12-17 · 1, 32 va 33 uchun replay so‘rovida akkauntga ruxsat, eski match va qayta tahlil tekshirildi. 30 raundli sintetik sinovda 20 ta javobning nazorat qiymati o‘zgarmadi. Natijalar [ish rejasida](PRODUCTION_PLAN.md).

2026-12-17 · 1, 15 va 33 bilan bog‘liq web 3D replay sakkiz tilda voqealarga o‘tadi va pauzada faqat sahna o‘zgarsa qayta chizadi. Chrome’da tor oyna va kechikkan raund javobi tekshirildi. Bu mobil ilovaning 3D qo‘llovini tasdiqlamaydi.

2026-12-17 · 15, 21, 32 va 33 uchun MP4 limiti va yetishmayotgan o‘lchov xabarlari sakkiz tilda ko‘rsatiladi. Eski videolar hajmi faylni yuklab olmasdan tekshiriladi. Parallel yuklashda kredit bir marta qaytdi. Cheklov ixtiyoriy, haqiqiy saqlash tizimida sinov ochiq.

2026-12-17 · 1, 15, 32 va 33 uchun ikkita akkauntning bir demoga ruxsati alohida tekshirildi. Keshdagi issiqlik xaritasi ruxsatsiz ochilmaydi. Yangi import va tahlil bir akkauntning oxirgi joyi uchun bir vaqtda keladigan holatlar alohida sinovlarda tekshiriladi. Haqiqiy qurilma sinovi ochiq.

2026-12-17 · 21, 32 va 33 uchun umumiy render navbatida uzoq kutgan mos ishlar kelish tartibida olinadi. Team imtiyozi alohida a’zoga muddat bilan beriladi. Oddiy shaxsiy agent navbati saqlanadi. Narx va GPU quvvati bo‘yicha jonli o‘lchov talab etiladi.

## 2026-12-17 · 20, 22 va 23-bandlar

Modeli yashirilgan AI baholashi va demo natijalarini manba bo‘yicha umumlashtirish lokal sinovdan o‘tdi. Haqiqiy natijalar uchun mustaqil baholar va foydalanishga ruxsat berilgan demolar kerak. [TZ bo‘yicha 19 ochiq band](OPEN_REQUIREMENTS.md) alohida raqamlangan.

## 2026-12-17 · 32-band · Obuna ruxsatlari

Bloklangan akkaunt va faqat ko‘rish huquqi bor admin orqali obunani o‘zgartirish rad etildi. Parallel uzaytirish va takroriy hodisalar PostgreSQL’da sinaldi. To‘lov provayderi o‘chiq.

## 2026-12-17 · 23 va 33-bandlar

Demo mavjudligini alohida qayd etish va PostgreSQL bilan aralash yuklama tekshiruvi qo‘shildi. 1 280 ta lokal so‘rovda xato aniqlanmadi. Haqiqiy demo oynalari va resurslari cheklangan serverdagi tarmoq sinovi ochiq.
Tarif API so‘rovlari 6 tadan 2 taga tushdi. [O‘lchovlar va qaytarish tartibi](PRODUCTION_PLAN.md) qayd etildi.

## 2026-12-17 · 4, 15 va 32-bandlar

Mobil akkaunt nusxasi sakkiz tilda tushuntirilgan. Sessiya almashsa eksport to‘xtaydi. Android va iOS paketlari lokal yig‘ildi. Webda Free uchun ixtiyoriy homiy xabari tekshirildi. Jonli reklama o‘chiq. Telefon va staging sinovlari ochiq.

## 2026-12-18 · 5, 23 va 32-bandlar

Render agenti 0.8.2 brauzer orqali olingan FACEIT demolarini yonidagi fayllarga tegmasdan yuboradi. Vaqtinchalik xatolardan keyin qayta urinish va buzilgan tarixni saqlash sinovdan o‘tdi. Windows va jonli manba tekshiruvlari ochiq.

## 2026-12-18 · 31 va 32-bandlar

Mobil reliz identifikatorlari hamda Rust yordamida imzolangan paketni alohida saqlash sinovdan o‘tdi. Windows huquqlari, yangilanishni o‘rnatish va haqiqiy qurilmalar tekshiruvi ochiq.

## 2026-12-18 · 31 va 32-bandlar

Mobilda highlight ro‘yxati har sahifada 12 ta karta ko‘rsatadi. API qaytargan 300 tagacha natija orasida sahifani almashtirish yangi so‘rov yubormaydi. Desktop oynasida eski papka ruxsati bilan skanerlash, to‘xtatish va davom ettirish rad etiladi. Telefon va Windows’da interfeysni sinash ochiq.

## 2026-12-18 · 10, 32 va 33-bandlar

Jamoa taklifini qabul qilishda taklif yuborgan odamning amaldagi vakolati qayta tekshiriladi. PostgreSQL’da ikkita parallel so‘rov oxirgi a’zolik o‘rnini bir vaqtda egallay olmadi. Besh jamoa ro‘yxati uchun SQL so‘rovlari 6 tadan 1 taga tushdi. 1 280 ta lokal HTTP so‘rovida javob xeshlari saqlandi. Sessiyadan chiqqanda eski token rad etildi. Kichik serverdagi yuklama va staging sinovi ochiq.

## 2026-12-18 · 2, 14, 31 va 32-bandlar

Mobil ilovada har bir bildirishnomani alohida o‘qilgan deb belgilash, hisoblagichni yangilash va xatodan so‘ng qayta urinish qo‘shildi. Oflayn paket tayyorlash uzilib qolsa, keyingi ishga tushirishda faqat egasi aniqlangan, faol bo‘lmagan vaqtinchalik nusxa tozalanadi. Push yetkazilishi, real telefon va Windows o‘rnatish sinovi ochiq.

## 2026-12-18 · 4, 15, 31 va 32-bandlar

Web va mobil obuna tarixida hodisa turi sakkiz tilda ko‘rsatiladi. Mobil ilova Free va Pro limitlarini mavjud API javobidan oladi. Akkaunt eksporti faqat egasining obunasi va to‘liq tarixini oladi. Promo-kod, administrator izohi va operator identifikatorlari eksportga kirmaydi. Jonli to‘lov operatori ulanmagan.

## 2026-12-18 · 5, 14, 22, 23 va 31-bandlar

Mobil ilova FACEIT importi davomida holatni har 10 soniyada tekshiradi. Faqat foydalanuvchi importni boshlaydi. Yuklash tugashi tahlil natijasi tayyorligini bildirmaydi. [Parser sinovi](../services/parser-worker/BENCHMARK.md) endi bir raunddagi bir o‘yinchining bir nechta wallbang yoki no-scope hodisasini aniq tick bo‘yicha alohida hisoblaydi. Haqiqiy demolar uchun mustaqil yorliqlar, jonli FACEIT va qurilma sinovi ochiq.

## 2026-12-18 · 10, 15, 31–34-bandlar

Jamoaga yangi qo‘shilganda statistikani ulash o‘chiq. Web va mobil ilova sakkiz tilda taklifni qabul qilishdan oldin bu tanlovni tushuntiradi. Eski a’zolarning qiymatlari saqlanadi. Lokal HTTP sinovida alohida Redis jarayonini uzib, bo‘sh kesh bilan tikladik. Eski token rad etildi, boshqa akkaunt ma’lumoti yopiq qoldi. Cheklangan server, haqiqiy telefon va staging tekshiruvlari ochiq.

## 2026-12-18 · 15, 21, 31 va 32-bandlar

Windows render agenti o‘yin jarayonlarini nomi bo‘yicha yopmaydi. Bir nechta matchdan montaj qilishda ham har demo hajmi oldindan tekshiriladi. Mobil ilova demo sarlavhasini tekshiradi, sakkiz tilda yuklash jarayonini ko‘rsatadi va bekor qilishga imkon beradi. Haqiqiy Windows yozuvi va telefon sinovi ochiq.

## 2026-12-18 · 4, 5, 15 va 32-bandlar

Render agenti parallel so‘rovlar uchun qurilma tokenini bir marta yangilaydi. Qayta ulash ko‘rsatmasi sakkiz tilda chiqadi. FACEIT uchun bitta akkaunt va bitta matchga bir vaqtda kelgan ikki so‘rov lokal sinovda bitta limit ulushi va bitta ishchi ishlatdi. Provayder sinov javoblari bilan almashtirildi. Jonli ruxsat va Windows PC sinovi ochiq.

## 2026-12-18 · 4, 14, 15, 31 va 32-bandlar

Telefonda foydalanuvchi faqat o‘z kompyuteridagi kodni kiritib, alohida tasdiqlaydi. Kod saqlanmaydi. Kutish to‘xtasa serverdagi natija noma’lum bo‘lishi mumkin. Qurilmalar ro‘yxati yangilanadi. Sakkiz til, akkauntni almashtirish va kechikkan javoblar lokal sinaldi. Desktopda xato bilan tugagan demolarni qayta navbatga olish qo‘shildi. Haqiqiy telefon va Windows sinovi ochiq.

## 2026-12-18 · 15, 21, 29, 31 va 32-bandlar

Mobil sozlamalarda OAuth ilovasining ishlab chiquvchisi, ruxsatlari, ulanish va oxirgi foydalanish sanalari ko‘rinadi. Ilovani uzishdan oldin nomi bilan tasdiq so‘raladi. Ro‘yxatni boshqa sozlamalardan alohida yangilash mumkin. Windows agenti CS2 ochiq yoki holati noma’lum bo‘lsa render ishini olmaydi. Ikkala o‘zgarish sakkiz tilda. Haqiqiy telefon, Windows fon rejimi va GPU sinovi ochiq.

Windows agenti uchun [sinov tartibi va ish jurnali](WINDOWS_HANDOFF.md) alohida yuritiladi. Undagi raqamlar to‘liq TZ bo‘yicha ochiq talablar ro‘yxatiga tegishli.

## 2026-12-18 · 15, 21, 31 va 32-bandlar

Windows uchun Dockersiz smoke rejimi parserni, SQLite API’ni, web proksini va montaj namunasini tekshiradi. Qayta ishga tushish lokal macOS’da sinaldi. Web va mobil ilova sakkiz tilda operator render navbati ustuvorligini server bergan qiymatdan ko‘rsatadi. Shaxsiy tarif va jamoa ruxsati alohida. Akkaunt almashishi va ruxsat bekor qilingach yangilash sinaldi. Windows CI va haqiqiy GPU natijalari alohida olinadi.

## 2026-12-18 · 33 va 34-bandlar

Parserning tiklanishga tayyor vazifalari, muddati tugagan bandliklari va qayta urinish vaqti kelgan ishlari himoyalangan metrikalarda ko‘rinadi. Go opscheck uchun parser chegarasi ixtiyoriy. Bir martalik navbat ko‘payishi tasdiqlangan kechikish sifatida yuborilmaydi. Tashqi xabar jo‘natish va cheklangan serverda haqiqiy yuklama sinovi ochiq.

## 2026-12-18 · 15, 21, 31, 32 va 33-bandlar

Mobil pleyer tayyor MP4’ni galereyaga saqlash yoki tizim orqali ulashish imkonini beradi. Yuklash jarayoni ko‘rinadi. Fayl tizimga topshirilguncha bekor qilish mumkin. Akkaunt almashganda kechikkan javoblar ishlatilmaydi. Matchlar tarixida katta JSON maydonlari yuklanmaydi. Agent o‘rnatilishi uzilganda zaxira va jurnal tekshiriladi. Haqiqiy telefon hamda Windows kompyuterida qabul sinovi ochiq.

## 2026-12-18 · 5, 15, 21, 31, 32 va 33-bandlar

Agent 0.8.8 bitta faol render ishida uzilgan demo yuklamasini ikki martagacha qayta urinadi. Server har so‘rovda ishga va tanlangan matchga kirishni tekshiradi. Mobil tarixda foydalanuvchi keyingi 20 ta matchni tugma bilan ochadi. Sakkiz tildagi filtr soni faqat yuklangan matchlarga tegishli. Yangi manbadan avtomatik yuklash, Windows CS2 va telefonda qabul sinovlari ochiq.

## 2026-12-18 · 15, 21, 31, 32, 33 va 34-bandlar

Desktop navbatida tayyor, qayta urinishni kutayotgan, band, tiklanishni kutayotgan, tugagan va xatoli ishlar ajratildi. Mobil ilovada o‘yinchi match bo‘yicha ariza yuborishi va javobni o‘qishi mumkin. Har ikkala interfeys sakkiz tilda. Statistikada keraksiz JSON maydonlari olib tashlandi. [Lokal o‘lchovlar](PRODUCTION_PLAN.md) va [qurilma tekshiruvlari](WINDOWS_HANDOFF.md) alohida qayd etildi.

## 2026-12-18 · 1, 15, 21, 24, 31, 32 va 33-bandlar

Mobil replayda kill tanlanganda uch soniya oldingi holat ochiladi. Raund boshidan oldinga o‘tilmaydi. Yuklash xatosida qayta urinish mumkin. Granata statistikasi uchun server barcha raundlarning koordinatalarini Python xotirasiga ko‘chirmaydi. Agent 0.8.9 har bir klip va yakuniy montajni yuborishdan oldin hajm, o‘lcham, davomiylik, tasvir va ovoz yo‘li bo‘yicha tekshiradi. Haqiqiy CS2/GPU va telefon sinovlari ochiq.

## 2026-12-18 · 15, 21, 31, 32, 33 va 34-bandlar

Windows agenti ish diskida 20 GiB bo‘sh joy bo‘lmasa yoki bo‘sh joyni aniqlay olmasa yangi render olmaydi. Mobil reytingda hisobga kirmagan matchlar sabablari va shaxsiy ko‘rinish sozlamasi sakkiz tilda ko‘rsatiladi. Reyting sahifasida so‘rovchining o‘rni va umumiy son saqlanadi. Server barcha ko‘rinadigan natijalarni sanaydi, xotirada esa so‘ralgan sahifa oxirigacha eng yaxshi natijalarni saqlaydi. [Sinov natijalari](PRODUCTION_PLAN.md) va [Windows sinovi](WINDOWS_HANDOFF.md) alohida.

## 2026-12-18 · 5, 15, 32 va 33-bandlar

Desktopda tanlangan papkani joriy sessiya uchun kuzatish mumkin. Pauza yoki ruxsatni bekor qilish kuzatuvni to‘xtatadi. FACEIT importida manba va imzolangan manzil tekshiriladi. Demo tarixida match ID olish uchun katta JSON maydonlari o‘qilmaydi. 20 ta demo uchun lokal sintetik p95 7,28 ms dan 1,75 ms gacha tushdi. [O‘lchov shartlari](PRODUCTION_PLAN.md) va [Windows tekshiruvlari](WINDOWS_HANDOFF.md) qayd etildi. Jonli FACEIT, Windows va kichik serverdagi qabul ochiq.

## 2026-12-18 · 15, 31, 32, 33 va 34-bandlar

Mobil ilovada sakkiz tilda so‘nggi importlar, faol demolar holati va qayta tahlil. Fayl nomi o‘rniga demo raqami ko‘rsatiladi. Desktopdagi SQLite navbati eski sxemadan tranzaksiya bilan o‘tadi. Match sahifasi faqat so‘rovchining tayyor kliplari sonini oladi. [Lokal o‘lchovlar](PRODUCTION_PLAN.md) va [Windows hamda telefon sinovlari](WINDOWS_HANDOFF.md) alohida. Haqiqiy qurilma va staging qabulini tekshirish kerak.

## 2026-12-18 · 4, 15, 32, 33 va 34-bandlar

Tarifdagi oxirgi bo‘sh joy uchun parallel API kaliti va webhook yaratish, 3D takror kamerasi va sakkiz tilda ekranga sig‘dirish tugmasi tekshirildi. Linux uchun oddiy va cheklangan HTTP yuklama sinovi tayyorlandi. [O‘lchov va cheklovlar](PRODUCTION_PLAN.md) hamda [Windows tekshiruvlari](WINDOWS_HANDOFF.md) alohida qayd etiladi.
