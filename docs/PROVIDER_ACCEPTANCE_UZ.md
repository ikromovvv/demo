# Jonli integratsiyalar sinovi

Qarorlar va hisob [yetkazish jurnalida](DELIVERY_UZ.md). Kalitlar server muhitida saqlanadi. Git, chat, brauzer konsoli va logga kiritilmaydi.

| Tizim | Konfiguratsiya | Qabul dalili |
|---|---|---|
| Email | SMTP serveri, kerakli foydalanuvchi va maxfiy qiymat, tasdiqlangan jo‘natuvchi va egasining test manzili | Sozlamalardan kod so‘rash, xat pochta qutisida kelishini ko‘rish, kodni egasi kiritgach email tasdiqlanishi. Konsol yoki locmem jonli yetkazish dalili hisoblanmaydi. |
| Telegram | Bot tokeni, mahalliy polling yoki production webhook. Webhook uchun HTTPS va maxfiy qiymat. Botsiz holatda ulash ishlamaydi | Egasi botni bog‘laydi, bildirishnomaga rozilik beradi, tayyor klip xabarini Telegram’da ko‘radi. |
| Steam | Serverda Steam Web API kaliti. Sozlamalarda egasining o‘yin tarixi ruxsat kodi va oxirgi share-code. | Ruxsat berilgandan keyin o‘ynalgan yangi Premier yoki Competitive match Valve tarixida topiladi, cursor saqlanadi, qayta so‘rov dublikat yaratmaydi. |
| FACEIT | Data API va alohida Downloads scope tokeni. `FACEIT_AUTO_IMPORT_ENABLED=1`. Fon importi uchun rozilik bergan account ID `FACEIT_BACKGROUND_USER_IDS`ga yoziladi. Worker va Beat ishlaydi. | Brauzer yopiq paytda eng yangi match demo fayli avtomatik olinadi, hajm va CS2 imzosi tekshiriladi, parser natijasi matchlar ro‘yxatiga tushadi. |

Steam tarixi endpointi match share-code qaytaradi. DemoLens uni shifrlangan cursor bilan yuritadi. Steam demo faylini olish uchun ruxsatli va ishlaydigan alohida resolver kerak. Fon qidiruvi serverda `STEAM_HISTORY_AUTO_DISCOVERY_ENABLED=1` bilan yoqiladi. Buyurtmalar va tarix uchun Redis bilan Celery worker hamda Beat kerak.

Mahalliy FACEIT bog‘lanishidan real 71 ta yozuv olindi. Dockerdagi yoki production serverdagi sozlama alohida tekshiriladi. [FACEIT Downloads API](https://docs.faceit.com/getting-started/Guides/download-api/)

Mahalliy profilda tegishli guruh alohida yoqiladi. Email uchun `DEMOLENS_NATIVE_EMAIL=1`, Telegram uchun `DEMOLENS_NATIVE_TELEGRAM=1`, Steam uchun `DEMOLENS_NATIVE_STEAM=1`. Provider qiymatlarini API jarayoni ota muhiti orqali oladi. Web jarayoniga uzatilmaydi. Telegram polling mahalliy sinov uchun `python scripts/native.py telegram-poll` orqali alohida ishlaydi. Mavjud webhook bo‘lsa buyruq holatni o‘zgartirmasdan to‘xtaydi.

2026-12-18. PostgreSQL’dagi 83 test, Web TypeScript va 247 test, 18 native launcher testi o‘tdi. Real foydalanuvchi bilan Chrome’da Taqqoslash → Do‘stlaringiz bo‘limi ochildi. Akkauntda tasdiqlangan do‘st hozir yo‘q. Haqiqiy xat, Telegram xabari va Steam demo fayli bo‘yicha qabul ochiq.

## Windows’da credentiallarni xavfsiz kiritish

Buyruqlar D:/demo ichidan bajariladi. Kalit terminal promptida yashirin kiritiladi. DPAPI fayllari out/native ichida saqlanadi.

- Steam Web API kalitini [Steam Community](https://steamcommunity.com/dev/apikey) sahifasida hisob egasi ro‘yxatdan o‘tkazadi. Keyin `out/native/.venv/Scripts/python.exe scripts/native_credentials.py steam` buyrug‘i orqali kiritadi. API qayta ishga tushgach DemoLens sozlamalaridagi Steam bo‘limiga o‘yin autentifikatsiya kodi va so‘nggi matchning share-code’i kiritiladi. [Valve match history](https://developer.valvesoftware.com/wiki/Counter-Strike:_Global_Offensive_Access_Match_History)
- FACEIT Downloads uchun [rasmiy ariza](https://fce.gg/downloads-api-application) topshiriladi. Tasdiqlangan token `powershell.exe -NoProfile -File scripts/configure-faceit.ps1 -EnableAutomaticDownloads` dialogiga kiritiladi. [Downloads API hujjati](https://docs.faceit.com/getting-started/Guides/download-api/)
- Email uchun SMTP host, port, jo‘natuvchi manzili, username va SMTP paroli kerak. `out/native/.venv/Scripts/python.exe scripts/native_credentials.py smtp` saqlaydi. Jo‘natuvchi SMTP xizmatida ruxsatli bo‘lishi kerak.
- Telegram konfiguratsiyasini saqlashdan oldin Bot API getMe aynan kutilgan bot nomini tekshiradi. Token DPAPI’da. Polling webhook mavjud bo‘lsa ishga tushmaydi. DemoLens sozlamalarida Bildirishnomalar → Telegramni ulash → Telegramda ochish va Start bosish. Sinov tugmasi faqat shu akkaunt bog‘lagan chatga oddiy xabar yuboradi.

Steam Web API tarix va ruxsatli do‘stlar ro‘yxatini beradi. Valve’ning ochiq Web API hujjatlarida match share-code’ni demo fayli URL’iga aylantirish yo‘li tasdiqlanmadi. Steam demo fayli uchun ruxsatli manba yoki o‘yindan rasmiy yuklangan fayl kerak. FACEIT fon importida terminal holatdagi ayni match qayta-qayta yuklab olinmaydi.

Telegram qabulining keyingi tekshiruvi. Egasi bot orqali akkauntni bog‘ladi. Test endpointi faqat shu chatga yubordi va real Telegram API xabarni muvaffaqiyatli qabul qildi. U20 SMTP va Steam qismlari uchun ochiq. FACEIT do‘stlari jonli API birinchi sahifasida 8 ta qaytdi.

Steam jonli sinovi. Saqlangan server kaliti ishladi. Steam do‘stlari API HTTP 200 va 29 ta yozuv qaytardi, Chrome’da 29 ta karta ko‘rindi. Dastlab match tarixi holati `configured=true, verified=false` edi. Game Authentication Code va oxirgi match sharing kodi faqat DemoLens sozlamasidagi maxfiy maydonlarga kiritiladi.

Keyingi jonli tekshiruvda Valve ruxsatni qabul qildi. Holat `configured=true, verified=true`, sinxronlash natijasi `up_to_date` va yangi matchlar soni 0. Desktop profili API ishga tushganda Steam tarixini fon siklida tekshiradi va mavjud qidiruv oralig‘iga amal qiladi. Yangi match topilishi va real demo fayli importi ochiq.

Steam do‘sti orqali FACEIT taqqoslash jonli Chrome’da o‘tdi. Aniq SteamID mosligida jadvalda 71 va 51 match ko‘rsatildi. Mos CS2 profili topilmaganda ikkinchi o‘yinchi to‘ldirilmadi va sahifa sababni ko‘rsatdi. API yo‘li doimiy va tanlangan SteamID POST tanasida qoladi.

Mahalliy fon sikli 23:01 da Valve tarixini qayta tekshirdi. Yangi matchlar soni 0 va holat `up_to_date`.
