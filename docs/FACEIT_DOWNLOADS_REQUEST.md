# FACEIT tarixini ko‘rish va demo olish

**2026-12-18.** [FACEIT’ning rasmiy Downloads qo‘llanmasi](https://docs.faceit.com/getting-started/Guides/download-api/) bo‘yicha yangi arizalar vaqtincha qabul qilinmaydi. Oldin yuborilgan arizalar ko‘rib chiqilishi ham to‘xtatilgan. Takroriy ariza yubormang. Elektron pochta yoki boshqa kanal orqali so‘rov qabul qilinmaydi. Holatni rasmiy sahifadan tekshiring.

## Hozir nima ishlaydi

Data API orqali 71 ta match olindi. Tanlangan o‘yin tarkibi va demo manzili tasdiqlandi. Shu Data kaliti bilan `POST /download/v2/demos/download` so‘roviga HTTP 403 qaytdi. Demo manzilini qisqa muddatli yuklash havolasiga almashtirish uchun serverda Downloads huquqiga ega alohida token kerak.

Hozir FACEIT’da o‘zingiz o‘ynagan matchni oching va **Watch Demo** tugmasini bosing. Siqilgan faylni o‘z kompyuteringizda `.dem` formatiga ochib, DemoLens orqali yuborishingiz mumkin. [Haqiqiy sinovda](WINDOWS_HANDOFF.md) Chrome orqali olingan fayl mahalliy `_ingest` yordamida tahlil qilindi. Server orqali avtomatik yuklash hali tasdiqlanmagan.

## Windows profilini sozlash

[Mahalliy muhit va HTTPS qaytish manzilini](WINDOWS_HANDOFF.md) tayyorlang. Loyiha ildizidan PowerShell’da [sozlash oynasini](../scripts/configure-faceit.ps1) oching. Data API va OAuth ma’lumotlari allaqachon saqlangan bo‘lsa, birinchi buyruqni takrorlash shart emas.

```powershell
.\scripts\configure-faceit.ps1
py -3.12 scripts/native.py up-faceit
```

**Faqat tasdiqlangan alohida Downloads tokeni bo‘lsa**, ishlayotgan profilni to‘xtating va quyidagi buyruqlarni bajaring.

```powershell
.\scripts\configure-faceit.ps1 -EnableAutomaticDownloads
$env:FACEIT_BACKGROUND_USER_IDS='<rozilik bergan DemoLens account ID>'
py -3.12 scripts/native.py up-faceit
```

Tokenni faqat himoyalangan oynaga kiriting. Windows DPAPI uni joriy foydalanuvchi uchun `out/native/downloads.dpapi` faylida alohida saqlaydi. Kalitlarni buyruq satri yoki jurnalga yozmang. Parol va sessiya cookie fayli kerak emas. Token, imzolangan havola, demo va mahalliy sozlamalarni Gitga qo‘shmang.

## Tekshirish va o‘chirish

1. Mahalliy API ishga tushganda va keyin har 5 daqiqada rozilik bergan hisoblarning eng yangi matchi tekshiriladi. Brauzer yopiq bo‘lsa ham navbat ishlaydi. Eski o‘yinlar ketma-ket yuklanmaydi. Sinovdan so‘ng **Matchlar** sahifasida yangi tahlilni oching.
2. [Server](../services/core-api/matches/faceit_history.py) qayta tekshiradigan shartlar orasida eng so‘nggi match, `FINISHED` holati, tarkibdagi o‘yinchi, ruxsatli demo manzili va avvalgi import bor. Alohida token bilan HTTP 401 yoki 403 qaytsa, avtomatik import keshda bir soatga to‘xtatiladi.
3. Ruxsat olingach yangi matchning tahlili tayyor bo‘lishini va sahifani qayta ochganda ikkinchi nusxa chiqmasligini tekshiring. [Web testlari](../apps/web/scripts/faceit-auto.test.cjs), [API testlari](../services/core-api/matches/test_faceit_import.py) va [profil testlari](../scripts/test_native_faceit.py) jonli tekshiruvdan alohida yuritiladi.
4. Mahalliy fon importini o‘chirish uchun profilni to‘xtating, FACEIT_BACKGROUND_USER_IDS qiymatini olib tashlang va qayta ishga tushiring. Downloads vakolatini ham ajratish uchun profilni to‘xtating. `downloads.dpapi` faylini faol papkadan shaxsiy himoyalangan zaxiraga ko‘chiring. `faceit.dpapi` faylini saqlang. `py -3.12 scripts/native.py up-faceit` bilan tarixni qayta yoqing. Barcha tashqi provayderlarni o‘chirib ishga tushirish uchun `py -3.12 scripts/native.py up` dan foydalaning.
