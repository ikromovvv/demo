# DemoLens: nima qilingan, nima qilinmagan

**2026-12-18** · [Windows agenti uchun joriy hisobot](WINDOWS_HANDOFF.md) va [TZ §14 bo‘yicha ochiq ishlar](OPEN_REQUIREMENTS.md) bilan boshlang. 56 banddan 38 tasida asosiy yechim bor.

## 2026-12-16 dagi tarixiy hisob

Talablar: [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md). Har bir funksiya bo'yicha batafsil (inglizcha) yozuv: [ROADMAP.md](ROADMAP.md).

**Hisoblash usuli** — 46 ta belgilangan bandning 25 tasi yopiq, 21 tasi ochiq. Barcha bandlarning qiymati teng deb sanalganda 54% yopilgan. Bu ishlab chiqish vaqti yoki relizga tayyorlik foizi emas. Sinovlar va cheklovlar [ish rejasida](PRODUCTION_PLAN.md) alohida qayd etilgan.

## 1. Qilingan ishlar

### Asos (0–1-bosqich)
- [x] Django REST API, Celery, PostgreSQL, Redis, MinIO, CI
- [x] Demo yuklash (fayl tekshiruvi, takrorlarni aniqlash), parser (demoparser2), 14 ta haqiqiy FACEIT matchida o'lchangan
- [x] Request ID, JSON loglar, health/readiness, Prometheus metrikalari
- [x] Ro'yxatdan o'tish va kirish: parol, Steam, FACEIT, Google va Discord (kod tayyor)
- [x] Parolni tiklash, ikki bosqichli kirish (2FA), faol seanslar, yangi qurilma haqida ogohlantirish, email tasdiqlash

### Sinxronlash va yaxlitlik (2-bosqich)
- [x] Desktop agent: akkauntga ulash, FACEIT demolarini import qilish, CS2 + HLAE bilan klip yozish, o'rnatish paketi. Web va mobil ilovada 4:3, 16:9 va 9:16 formatlari, HUD va [bir nechta matchdan Super montaj](HOME_PC.md).
- [x] Lavhalarni aniqlash, tasdiqlash darajalari, FACEIT bilan solishtirish
- [x] Xavf bahosi, belgilar, tekshiruv paneli va apellyatsiya, audit log
- [x] Bildirishnomalar: saytda, email, Web Push, Telegram, haftalik xulosa

### Veb-sayt (3–4-bosqich)
- [x] Bosh panel, matchlar, match sahifasi, tahlil, reyting, lavhalar kutubxonasi, ochiq profil
- [x] Jamoalar va murabbiy paneli, do'stlar
- [x] 2D replay, radar xaritalar, utility, bomba, issiqlik xaritasi, iqtisod tahlili
- [x] 3D replay (sinov versiyasi: xarita devorlarisiz)
- [x] O'zbek va ingliz tillari, telefonga o'rnatiladigan veb-ilova (PWA)

### AI murabbiy (5-bosqich, qisman)
- [x] 12 ta dalilga asoslangan qoida va mashq rejasi
- [x] AI shlyuzi (Anthropic): oylik byudjet, sarf jurnali, javoblarni tekshirish

### Mobil, jamiyat, dasturchilar (6-bosqich)
- [x] Mobil ilova (Expo, `apps/mobile`): sayt dizaynida, Panel, Matchlar, Lavhalar, Tahlil, Reyting, xabarlar, 2FA bilan kirish
- [x] Mobil ilova, ikkinchi qism: radar va xulosalar, demo yuklash, video ko'rish, 2D replay, AI murabbiy, iqtisod, granatalar, do'stlar, jamoalar, turnirlar, sozlamalar, yordam tiketlari, Pro
- [x] Turnirlar: bir va ikki marta yutqazguncha, guruh + pley-off, noto'g'ri natijani qaytarish
- [x] API kalitlari va sarf statistikasi, webhooklar, Python va JavaScript SDK, OpenAPI, dasturchilar portali (`/developers`)
- [x] OAuth 2.0: uchinchi tomon ilovalari, rozilik sahifasi, ulangan ilovalarni uzish

### Boshqaruv va biznes (7-bosqich, qisman)
- [x] Admin paneli, qo'llab-quvvatlash tiketlari
- [x] Free/Pro cheklovlari, promo kodlar, saqlash kvotasi, demolarni muddatdan keyin o'chirish
- [x] Ma'lumotni yuklab olish va akkauntni o'chirish, maxfiylik va shartlar sahifalari (qoralama)

## 2. Qilinmagan ishlar

### To'lov (keyinga qoldirilgan)
- [ ] Payme, Click yoki Stripe ulash, checkout, hisob-fakturalar, sinov muddati

### Mobil ilova
- [ ] Replay'da xarita rasmi va issiqlik xaritasi
- [ ] Push bildirishnomalar, Steam/FACEIT/Google/Discord orqali kirish
- [ ] Saytda qolgan sozlamalar: 2FA yoqish, API kalitlari, webhooklar, ma'lumotni yuklab olish, akkauntni o'chirish, FACEIT import, Telegram
- [ ] App Store va Google Play'ga chiqarish (dasturchi akkauntlari kerak)

### Sayt va platforma
- [ ] Saytning o'zi klip yozib beradigan bulutdagi GPU server (kod va qo'llanma tayyor, mashina yo'q)
- [ ] 3D replay'da xarita geometriyasi
- [ ] Premier/Steam matchlarini import qilish, serverdan FACEIT demo yuklash (Downloads API ruxsati kerak)
- [ ] AI: boshqa provayderlar, oqimli chat, raund tahlili, sifat benchmarki
- [ ] Tiketlarga fayl biriktirish, activity feed, bloklash ro'yxati
- [ ] Jamoaviy turnirlar, match hisobi, o'yinchi o'zi natija kiritishi
- [ ] OAuth ilovasini tahrirlash, secretni yangilash, ilovalarni moderatsiya qilish
- [ ] SDK'larni PyPI va npm'ga chiqarish
- [ ] Boshqa o'yinlar (PUBG, Mobile Legends: [MLBB_PLAN.md](MLBB_PLAN.md))

### Ishga tushirishdan oldin
- [ ] Production server, HTTPS, `DJANGO_DEBUG=0`, kuchli `DJANGO_SECRET_KEY`
- [ ] Zaxira nusxa va tiklash sinovi, monitoring va ogohlantirishlar
- [ ] Fayl ombori (R2 yoki B2)
- [x] Lokal Compose konfiguratsiyasida Postgres, Redis va MinIO portlari faqat 127.0.0.1 ga bog‘landi.
- [ ] Production serverda faqat kerakli portlar ochiqligini tekshirish.
- [ ] Huquqiy matnlarni yurist tekshiruvi, Valve/FACEIT shartlari
- [ ] O'rnatgich uchun kod imzosi va yangilanish kanali
- [ ] Yopiq beta (20–50 o'yinchi)

## 3. Qilingan, lekin haqiqiy sharoitda tekshirilmagan

- AI hech qachon haqiqiy Anthropic API'ni chaqirmagan (kalit yo'q, pullik)
- Google va Discord kirishi (OAuth ilovalari ochilmagan)
- Telegram bot, Web Push va haqiqiy email serveri
- Mobil ilovaning yangi dizayni va yangi bo'limlari telefonda tasdiqlanmagan (faqat brauzerda sinov ma'lumoti bilan), Android'da sinalmagan
- Telefonda video ko'rish va .dem yuklash haqiqiy qurilmada sinalmagan (brauzerda bu ikkisi ishlamaydi)
- Haqiqiy Windows GPU’da 4:3, turli matchlardan bitta MP4, audio va HUD sinxronligi. Lokal brauzerda sun’iy video bilan tekshirildi.
- Agentning Windows'ga kirishda avtomatik ishga tushishi, klip yozish paytida `Ctrl+C`
- Parserdagi "sheriklarni ko'r qilish" soni yuqori ko'rinadi, etalon bilan solishtirilmagan

## 4. Egasi hal qiladigan masalalar

1. GitHub repozitoriyasi ochiq: LICENSE qo'shish yoki yopiq qilish.
2. Anthropic kaliti (pullik).
3. To'lov provayderi, narxlar va cheklovlar (hozirgi raqamlar vaqtinchalik).
4. Demolarni saqlash muddati.
5. Bulutdagi klip serveri: byudjet, alohida Steam akkaunt, Valve shartlari.

## Keyingi qadamlar (tavsiya)

1. Mobil ilovani telefonda sinab, xatolarini tuzatish.
2. Production serverga joylash va xavfsizlik sozlamalari.
3. To'lov provayderi.
4. Yopiq beta.
