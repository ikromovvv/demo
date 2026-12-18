# DemoLens — uy kompyuterida sinash

[Windows agenti uchun ish jurnali](WINDOWS_HANDOFF.md) · [Ochiq talablar](OPEN_REQUIREMENTS.md)

## Windows orqali Dockersiz

64-bit Python 3.12 va Node.js 22 (npm bilan) kerak. PowerShell’da loyiha papkasidan ishga tushiring. Birinchi ishga tushirish Python va npm paketlarini yuklaydi. Web shriftlarini yuklash uchun ham internet kerak bo‘lishi mumkin.

```powershell
py -3.12 scripts/native.py up
```

- [Bosh sahifa](http://127.0.0.1:13000/), [Super montaj namunasi](http://127.0.0.1:13000/matches/sample#studio) va [API holati](http://127.0.0.1:18000/api/v1/ready). Namunada montaj sozlamalarini video buyurtmasisiz ko‘rish mumkin.
- Loglar shu PowerShell oynasiga chiqadi. Ikkala servisni to‘xtatish uchun `Ctrl+C` bosing. Boshqa oynadan `py -3.12 scripts/native.py check` bilan web va API holatini tekshiring.
- Bog‘liqliklar yangilanganda `py -3.12 scripts/native.py setup` bajaring. SQLite bazasi, media, virtual muhit va Django kaliti `out/native/` papkasida saqlanadi. Bu papka Git’ga kirmaydi. Django kalitini baza bilan birga saqlang.
- Veb sahifa va API faqat shu PC’da ochiladi. Mahalliy sinov akkauntini email va parol bilan oching. Sinov email xabarlari konsolga chiqadi. Steam/FACEIT orqali kirish yoki import, pullik AI va tashqi bildirishnomalarni bu profilda sinamang.
- Tahlil yuklash so‘rovi ichida bajariladi, shu sababli katta demo uzoq javob berishi mumkin. Navbatni qayta tiklash va kreditni muddat tugaganda avtomatik qaytarish uchun worker va Beat ishlaydigan profil kerak.

Ikkala lokal servisni to‘xtatgach, qisqa tekshiruvni bajaring.

```powershell
py -3.12 scripts/native.py smoke
```

Buyruq SQLite migratsiyalarini bajaradi, lokal parserni tekshiradi va web bilan API’ni qisqa vaqtga ishga tushiradi. Bosh sahifa, montaj namunasi hamda API’ning bevosita va web orqali javobi tekshiriladi. Tekshiruv tugaganda buyruq o‘zi ochgan servislarni yopadi. Windows CI bu buyruqni ikki marta ishga tushirib, portlar bo‘shashi, SQLite ma’lumoti va Django kaliti saqlanishini ham tekshiradi. Haqiqiy render uchun quyidagi video sinovidan foydalaning.

## Docker Desktop orqali to‘liq lokal profil

Windows uchun Docker Desktop (Linux containers), Git va Python 3.12 kerak. Buyruqlar PowerShell uchun. Birinchi build internet talab qiladi. Repo boshqa papkada bo‘lsa o‘sha papkadan boshlang.

```powershell
git clone -b main https://github.com/ikromovvv/demo.git
cd demo
py -3.12 scripts/home.py up
```

Avval klonlangan bo‘lsa, o‘zgarishlarni saqlab, `git fetch origin`, `git switch main`, `git pull --ff-only` va `py -3.12 scripts/home.py up` bajaring.

- [Bosh sahifa](http://127.0.0.1:18080/) va [Super montaj namunasi](http://127.0.0.1:18080/matches/sample#studio). Namunada sozlamalarni bepul sinash mumkin. Undan video buyurtma qilinmaydi.
- `py -3.12 scripts/home.py check` web, API, baza, Redis va Celery javobini tekshiradi. `logs` oxirgi loglarni chiqaradi. `down` servislarni to‘xtatadi va saqlangan ma’lumotlar qoladi.
- Dastur birinchi ishga tushganda `infra/home/.env` yaratadi. Uni va Docker volume’larini saqlang. Postgres va Redis portlari tashqariga chiqarilmaydi. HTTP faqat shu PC uchun. Bu profilni internetga ochmang. Mobil release uchun alohida HTTPS domen kerak.
- Baza, demo va video Docker volume’larda. Demo uchun ishlatiladigan akkauntni alohida oching. Haqiqiy email, OAuth, AI va to‘lov sozlanmagan. Steam profilini ulash uchun ishlaydigan Steam OpenID integratsiyasi zarur. Parolni faqat Steam’ning o‘z sahifasida kiriting.

## Video yaratish

0.8.11 versiyasida Downloads avtomatik kuzatilmaydi. Oddiy sinovda demoni saytga qo‘lda yuklang. Arxivni avval oching. FACEIT uchun [ixtiyoriy papka importi](../services/render-agent/README.md) alohida sozlanadi. Eski agentni bir vaqtda ishga tushirmang.

Qo‘shimcha ravishda Windows, Steam, CS2, HLAE, FFmpeg/FFprobe va NVENC bilan ishlaydigan NVIDIA GPU kerak. [Render agent qo‘llanmasi](../services/render-agent/README.md) bo‘yicha HLAE va yozish papkasini sozlang. CS2’ni oldindan yoping.

Dockersiz profil uchun agentni boshqa PowerShell oynasida ishga tushiring. `RENDER_WORK_DIR` uchun yozish huquqingiz bor, nomida bo‘sh joy bo‘lmagan alohida yo‘lni tanlang. Akkaunt orqali ulanish uchun muhit va agentning `.env` faylida `RENDER_AGENT_TOKEN` bo‘sh bo‘lsin.

```powershell
cd services/render-agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:API_URL = "http://127.0.0.1:18000/api/v1"
$env:RENDER_WORK_DIR = "C:\DemoLens\NativeRender"
New-Item -ItemType Directory -Force -Path $env:RENDER_WORK_DIR | Out-Null
.\.venv\Scripts\python.exe agent.py --preflight
if ($LASTEXITCODE -ne 0) { throw "Render tekshiruvidagi FAIL sababini tuzating." }
.\.venv\Scripts\python.exe agent.py --worker
```

Avval agent FFprobe, NVIDIA drayveri, NVENC orqali bir kadrni kodlash, CS2, HLAE, disk va API ulanishini tekshiradi. Kamida 20 GiB bo‘sh joy kerak. Bu sinov o‘yinni ishga tushirmaydi. Yakuniy tekshiruvda bitta qisqa videodan boshlang, so‘ng 90 soniyadan uzun render davomida sozlamalardagi agent holatini kuzating.

Docker Desktop profili uchun `API_URL` portini `18080` ga o‘zgartiring va agent uchun alohida yozish papkasini tanlang. `--worker` rejimida agent Downloads papkasini tekshirmaydi.

1. Saytdagi sozlamalardan agent kodini tasdiqlang. O‘z Steam hisobingizga tegishli ruxsatli .dem faylni yuklang. Tahlil tugashini kuting.
2. Haqiqiy **Super montaj** uchun match demo ichida akkauntga bog‘langan o‘yinchi va shu o‘yinchining highlight’lari bo‘lishi kerak. Faqat email bilan ochilgan akkauntda namunani ko‘ring yoki yuklangan matchdan bitta momentni sinang. Super montaj avtomatik tanlovda shu matchning eng yaxshi 6 raundigacha oladi. Qo‘lda 12 tagacha tanlang. Mobil ilovada bu funksiya Video bo‘limida.
3. **Klassik** tabiiy ko‘rinishni, **Puls** tez kesish va yorug‘lik urg‘usini, **Kino** rang va yumshoq o‘tishlarni, **Hype** esa TikTok/Reels uchun markazdan kesilgan 9:16 kadr va yaqinlashtirishni beradi. Vertikal crop chetdagi tafsilotlarni yo‘qotishi mumkin. **Kvadrat** 1:1 formatda butun 16:9 kadrni ramka ichida saqlaydi.
4. Turnir HUD’i hisobni boshlang‘ich jamoalar bo‘yicha, vaqtni raund boshlanganidan beri va K/D/A’ni joriy voqeagacha ko‘rsatadi. Hype’da original ritmni o‘chirish mumkin. Kamera silkinishi va stop-kadr ixtiyoriy.
5. Avval qisqa testni eksport qiling. Ovoz, hisob, kadr va ijroni tekshiring. Avvalgi versiyalar eksport tarixida saqlanadi. Buyurtma 24 soat davomida olinmasa, Beat va worker ishlaganda kredit avtomatik qaytariladi.

## Bir nechta matchdan Super montaj

1. Bir akkauntga bog‘langan o‘yinchi qatnashgan kamida ikkita tahlil qilingan demo kerak. Har birida shu o‘yinchi uchun highlight bo‘lsin. Saqlash muddati tugagan asl faylni qayta yuklang.
2. Web’da **Super montaj → Bir nechta matchdan montaj** tugmasini bosing. Telefonda matchning Video bo‘limidan boshlang. 2–12 ta matchdan jami 12 tagacha raund tanlang. Matchlar tanlangan tartibda, har bir matchning raundlari o‘yin tartibida chiqadi. Mobil ilovada ochilgan match birinchi bo‘ladi.
3. Klassik, Puls yoki Kino uchun 16:9, asl 4:3, cho‘zilgan 4:3, 9:16 yoki 1:1 tanlang. Cho‘zilgan variantda 4:3 tasvir 16:9 faylga aylanadi. Hype doim 9:16. 4:3 formatda 720p uchun 960×720, 1080p uchun 1440×1080, 1440p uchun 1920×1440 kadr kutiladi.
   “Raqib nigohidan” bilan har bir matchdan 10 tagacha mos takrorni tekshiring. Narx butun video uchun 2 kreditga oshadi. Birorta ham mos takror bo‘lmasa, so‘rov rad etiladi va balans o‘zgarmaydi.
4. Narxni tekshiring. Vaqt effektlardan oldingi lavhalar uchun hisoblanadi. Tasdiq 15 daqiqa amal qiladi. Tanlov yoki sozlama o‘zgarsa, narxni qayta tekshiring. Bitta montaj tarifi qo‘llanadi. Tayyor yoki navbatdagi aynan bir xil montaj qayta buyurtma qilinsa, kredit yana yechilmaydi.
5. Yangilangan agent ishlayotganini tekshiring. Video birinchi matchning eksport tarixiga tushadi. Match almashganda ovoz, HUD, o‘yinchi ismi va hisobni tekshiring. Bir raundni turli formatlarda yozib, ikkala nusxani ham ochib ko‘ring.

### Kvadrat video sinovi

1. 0.4.0 yoki mosroq yangi agent va yangilangan API ishlayotganini tekshiring. **Kvadrat** shabloni uchun Pillow ham o‘rnatilgan bo‘lishi kerak. Eski agent kvadrat ishni olmaydi.
2. Bitta lavhani **Kvadrat** bilan eksport qiling. 720p, 1080p va 1440p tanlovlariga mos ravishda 720×720, 1080×1080 va 1440×1440 MP4 kutiladi. O‘yin tasvirining ikkala cheti ko‘rinishi va shakllar cho‘zilmasligi kerak. Kadrni tekshirishda avval kamera silkinishini o‘chiring.
3. Ikki matchni birlashtirib, HUD va ritmni yoqing. Ism, vaqt va hisob yangi matchga o‘tganda almashishini, ovoz siljimasligini tekshiring. Klassik 1:1 bilan ham solishtiring. Hype tanlansa format 9:16 ga qaytishi kerak.
4. Eksport tarixidan kvadrat videoni qayta oching. Xuddi shu sozlamalar bilan qayta buyurtma qo‘shimcha kredit yechmasligi, boshqa format esa alohida variant bo‘lib saqlanishi kerak.

## Agent va video tilini tekshirish

1. Windows paketida `.\DemoLensAgent.exe --version` orqali 0.5.0 yoki yangiroq agentni tekshiring. `.\DemoLensAgent.exe --lang uz --status` o‘zbekcha, `.\DemoLensAgent.exe --lang ru --help` kirill yozuvida chiqishi kerak. Ulanish kodini log yoki skrinshotda ulashmang.
2. Haqiqiy matchda translyatsiya panelini yoqing. Agent ulangach oynani qayta ochib, HUD tilini tanlang. Tanlov shu eksportga tegishli. Uslubni almashtirganda til o‘zgarmasligi kerak. Eski agent yoki mos shrift yo‘qligida faqat inglizcha eksport ochiq qoladi.
3. Sinov akkauntida 4:3 va vertikal Hype yozuvlarida jamoa, raund, hisob, vaqt va K/D/A ni demo bilan solishtiring. Bir nechta matchda til barcha qismlarda bir xil qolishini tekshiring. Bir xil buyurtma takrorlanganda yana kredit yechilmasligi kerak.
4. Ranglar uchun 0.6.0 yoki yangiroq agentni ulang. Yalpiz rangini shablonga saqlang va qayta oching. 4:3 va 9:16 videoda jamoa ranglarini tanlangan namuna bilan solishtiring. Rangni almashtirganda eksport narxi bir xil qolishi, tayyor klipda yangi rang nomi ko‘rinishi kerak.

### Kirish va yakun yozuvlari

0.7.0 yoki yangi agentni ulang. Ikki matchli montajda kirish uchun “Birinchi raund”, yakun uchun “GG”, logo uchun “UZ7” yozing. Shablonni saqlang va qayta oching. 4:3 va 9:16 videoda kirish faqat boshida, yakun faqat oxirida, UZ7 esa ikkala matchda ham ko‘rinsin. Nishon markazi, hisob va vaqt ochiq qolishini hamda audio siljimasligini tekshiring.

Har bir yozuv 32 belgigacha bo‘lishi mumkin. Agentda mos shrift bo‘lmasa ish yozuv boshlanishidan oldin to‘xtaydi. Sinov akkauntida kredit qaytishini tekshiring. Logoda A–Z va 0–9 ishlaydi. Shaxsiy sirlarni yozmang, matn eksport qilingan videoga tushadi.

## Lokal demolar uchun Rust navbati

[Windows buyruqlari](../agent/rust-core/README.md) alohida sinov uchun. Avval eski Downloads kuzatuvchisini to‘xtating. `allow` bilan faqat o‘zingiz tanlagan papkaga ruxsat bering. `scan` bir marta tekshiradi. Bir xil fayllarni qayta tekshirganda yangi vazifa qo‘shilmasligi kerak. `pause` navbatni saqlaydi, `resume` ruxsatni faollashtiradi. `revoke` papka ruxsati va navbat yozuvlarini o‘chiradi. Demo fayllari saqlanadi. Ushbu buyruqlar serverga ma’lumot yubormaydi. [Lokal parserni o‘rnating](../agent/rust-core/README.md#parse-one-file-offline). `parse-one` uchun faqat ishonchli Python muhitining to‘liq yo‘lini ko‘rsating. Buyruq navbatdagi bitta demoni tekshiradi va xususiy nusxani Python’ga uzatadi. `status` oxirgi tahlildagi raund va muhim lavhalar sonini ko‘rsatadi. Keskin uzilishdan keyin vaqtinchalik nusxani tozalash uchun agent to‘xtagach `status` buyrug‘ini bajaring. Avtomatik sinxronlash hali ochiq.

## Serverga o‘tishda

API, worker va Beat bir xil sozlamalar bilan ishlashi kerak. Web build faqat shu domendagi `/api/v1` ni qabul qiladi. HTTPS proxy `/api/v1/` va `/media/` so‘rovlarini API’ga yuboradi. Xom fayl papkasini hech qachon ochiq ulashmang.

S3 uchun private bucket, `S3_BUCKET`, `S3_ENDPOINT_URL`, `AWS_DEFAULT_REGION` va xizmat credential’lari kerak. Endpoint video ko‘radigan qurilmada ham ochilishi zarur. Standart havola muddati 900 soniya. Boshqa omborga o‘tishdan oldin fayllarni ayni kalitlar bilan ko‘chirib, hash va ruxsatlarni tekshiring. O‘chirish navbatini avval tugating. Rollback uchun eski ombor nusxasini saqlang. Testlar faqat alohida `demolens-test-` prefiksli bucket bilan `RUN_STORAGE_TESTS=1 python manage.py test matches.test_storage` orqali bajariladi.

## Desktop oynasini tekshirish

[Windows uchun build va ishga tushirish](../apps/desktop/README.md#run-locally). Eski Downloads kuzatuvchisini o‘chiring. Sinov uchun alohida papka tanlang. Avval tanlovni bekor qilib ruxsat berilmaganini tekshiring. So‘ng papkani tanlab ikki marta skan qiling. Takroriy demolar sonni oshirmasligi kerak. Katta faylda pauza qiling, davom ettiring, oynani qayta oching. CLI orqali parse-one ishlagach Yangilash tugmasini bosing. Raund va lavhalar sonini solishtiring.

Ruxsatni bekor qilish oynasida Escape bilan qayting. Navbat saqlanishi kerak. Faqat sinov navbatida tasdiqlang. Lokal navbat va xulosalar o‘chadi, asl demolar va oldin serverga yuborilgan xulosalar qoladi.

## Rasmli logoni tekshirish

0.8.0 agent bilan web’da o‘zingizga tegishli, foni shaffof PNG tanlang. Chegara 2 MiB va har tomoni 2048 piksel. Rangni belgilang, bir rangli natijani tasdiqlang va shablonni saqlang. Telefonda kataklarga logo chizib ko‘ring. Matnli logo va rasm bir vaqtda ishlatilmaydi.

Ikki matchli videoda logoning ikkala qismda ham ko‘rinishini, HUD va nishonni to‘smasligini tekshiring. Shablonni qayta ochib, logoni almashtiring. Narx qayta tasdiqlansin. Eski agent logoli ishni olmasligi kerak.

## 3D replay

Haqiqiy demoda 2D va 3D replayda bir xil raundni oching. Kill, granata va bomba belgilaridan vaqtga o‘ting. Ikki qavatli joylarda balandliklarni yoqib va o‘chirib solishtiring. Kataklar o‘yinchi kuzatilgan maydonni bildiradi. Devorlar va asl o‘yin kamerasi qayta yaratilmaydi. Erkin kamera va o‘yinchini kuzatishda pauza, zoom va oynani toraytirishni sinang. WebGL mavjud bo‘lmasa, 2D replaydan foydalanish mumkin.
