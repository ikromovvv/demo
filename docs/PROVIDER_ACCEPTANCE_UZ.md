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
