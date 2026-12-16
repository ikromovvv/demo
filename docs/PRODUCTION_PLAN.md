# DemoLens — prodgacha ish rejasi

2026-12-16 · Asos `c14b021` · [TZ](PROJECT_REQUIREMENTS.md) §§12–16 · [Funksiyalar ro‘yxati](STATUS_AND_NEXT.md)

**Qaror — ishlab chiqishni davom ettirish, ommaviy relizni kutish.** Upload → parser → statistika → replay zanjiri bor. [ROADMAP](ROADMAP.md) tarixiy qaydlarida ayrim tayyor funksiyalar ham navbatda turibdi. Foizlar reliz mezoni sifatida ishlatilmaydi. Quyidagi jadval ustuvor ishlarni ko‘rsatadi. Har bir relizda TZ va funksiyalar ro‘yxati bo‘yicha qamrovni qayta tekshiramiz.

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
| 0–2 | Auth, manual import, agent, integrity, bildirishnomalar | Steam/Premier va FACEIT Downloads ruxsatlari, avtomatik aniqlash, OS mosligi, imzolangan installer va update. Real import, email, Telegram va Push sinovlari. |
| 3–4 | Dashboard, jamoa, 2D replay, 3D prototip | Jamoa taqqoslash, feed va bloklash, §6.6 bo‘yicha 8 til (hozir uz va en), ingliz tilini standart qilish, real vaqt yangilanishlari, radar huquqlari, 3D geometriya, GPU navbati, eksport formatlari va shablonlar. Haqiqiy MP4 sifati va narxi o‘lchanadi. |
| 5 | Qoidalar va Anthropic gateway | Real API, provayder tanlash, streaming, raund tahlili va mashq progressi. Dalilga moslik, maxfiylik va budjet regressiyalari o‘tadi. |
| 6 | Expo, turnir, OAuth, SDK va webhooklar | Mobil push, social login, heatmap, qolgan sozlamalar, jamoaviy turnirlar, OAuth boshqaruvi va support fayllari. Store buildlari va SDK paketlari toza muhitda sinaladi. |
| 7 | Free/Pro kvotalar, promo, eksport | Provayder, narx, Team, trial, kreditlar, reklama va mintaqalar. Sandboxda checkout, qayta kelgan webhook, refund, bekor qilish va hisob-faktura tekshiriladi. |

## 4. Reliz qarori

- Egasi bilan §16 dagi hosting va GPU budjeti, saqlash muddati, provayderlar, tariflar, litsenziya va tashqi akkauntlarni kelishish. Ruxsati olinmagan integratsiyalar yopiq qoladi.
- Har PR uchun [agent tartibi](../AGENTS.md), test loglari, mustaqil review, monitoring, staging dalili va qaytarish rejasi. Ma’lumot o‘zgargan bo‘lsa forward-fix yoki tekshirilgan restore.
- §13.2 bo‘yicha kritik testlar, xavfsizlik auditi va pentest, yuklama, restore, alert, incident rejasi va rollback tasdiqlanadi. Blocker/critical nuqsonlar nol bo‘lishi kerak.
- Versiya va release notes bilan canary. KPI buzilsa tarqatishni to‘xtatish va tekshirilgan versiyaga qaytish. To‘liq qamrov bo‘yicha ochiq ishlar yopilgach full platform relizini alohida tasdiqlash.
