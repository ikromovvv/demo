# DemoLens — uy kompyuterida sinash

Windows uchun Docker Desktop (Linux containers), Git va Python 3.12 kerak. Buyruqlar PowerShell uchun. Birinchi build internet talab qiladi. Repo boshqa papkada bo‘lsa o‘sha papkadan boshlang.

```powershell
git clone -b chore/production-baseline https://github.com/ikromovvv/demo.git
cd demo
py -3.12 scripts/home.py up
```

Avval klonlangan bo‘lsa, o‘zgarishlarni saqlab, `git fetch origin`, `git switch chore/production-baseline`, `git pull --ff-only` va `py -3.12 scripts/home.py up` bajaring.

- [Bosh sahifa](http://127.0.0.1:18080/) va [Super montaj namunasi](http://127.0.0.1:18080/matches/sample#studio). Namunada sozlamalarni bepul sinash mumkin. Undan video buyurtma qilinmaydi.
- `py -3.12 scripts/home.py check` web, API, baza, Redis va Celery javobini tekshiradi. `logs` oxirgi loglarni chiqaradi. `down` servislarni to‘xtatadi va saqlangan ma’lumotlar qoladi.
- Dastur birinchi ishga tushganda `infra/home/.env` yaratadi. Uni va Docker volume’larini saqlang. Postgres va Redis portlari tashqariga chiqarilmaydi. HTTP faqat shu PC uchun. Bu profilni internetga ochmang. Mobil release uchun alohida HTTPS domen kerak.
- Baza, demo va video Docker volume’larda. Demo uchun ishlatiladigan akkauntni alohida oching. Haqiqiy email, OAuth, AI va to‘lov sozlanmagan. Steam profilini ulash uchun ishlaydigan Steam OpenID integratsiyasi zarur. Parolni faqat Steam’ning o‘z sahifasida kiriting.

## Video yaratish

Qo‘shimcha ravishda Windows, Steam, CS2, HLAE, FFmpeg/FFprobe va NVENC bilan ishlaydigan NVIDIA GPU kerak. [Render agent qo‘llanmasi](../services/render-agent/README.md) bo‘yicha HLAE va yozish papkasini sozlang. CS2’ni oldindan yoping.

```powershell
cd services/render-agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:API_URL = "http://127.0.0.1:18080/api/v1"
.\.venv\Scripts\python.exe agent.py
```

1. Saytdagi sozlamalardan agent kodini tasdiqlang. O‘z Steam hisobingizga tegishli ruxsatli .dem faylni yuklang. Tahlil tugashini kuting.
2. Matchda **Super montaj** bo‘limini oching. Avtomatik tanlov shu matchning eng yaxshi 6 raundigacha oladi. Qo‘lda 12 tagacha tanlang. Mobil ilovada bu funksiya Video bo‘limida.
3. **Klassik** tabiiy ko‘rinishni, **Puls** tez kesish va yorug‘lik urg‘usini, **Kino** rang va yumshoq o‘tishlarni, **Hype** esa TikTok/Reels uchun markazdan kesilgan 9:16 kadr va yaqinlashtirishni beradi. Vertikal crop chetdagi tafsilotlarni yo‘qotishi mumkin.
4. Turnir HUD’i hisobni boshlang‘ich jamoalar bo‘yicha, vaqtni raund boshlanganidan beri va K/D/A’ni joriy voqeagacha ko‘rsatadi. Hype’da original ritmni o‘chirish mumkin. Kamera silkinishi va stop-kadr ixtiyoriy.
5. Avval qisqa testni eksport qiling. Ovoz, hisob, kadr va ijroni tekshiring. Avvalgi versiyalar eksport tarixida saqlanadi. Buyurtma 24 soat davomida olinmasa, Beat va worker ishlaganda kredit avtomatik qaytariladi.

## Serverga o‘tishda

API, worker va Beat bir xil sozlamalar bilan ishlashi kerak. Web build faqat shu domendagi `/api/v1` ni qabul qiladi. HTTPS proxy `/api/v1/` va `/media/` so‘rovlarini API’ga yuboradi. Xom fayl papkasini hech qachon ochiq ulashmang.

S3 uchun private bucket, `S3_BUCKET`, `S3_ENDPOINT_URL`, `AWS_DEFAULT_REGION` va xizmat credential’lari kerak. Endpoint video ko‘radigan qurilmada ham ochilishi zarur. Standart havola muddati 900 soniya. Boshqa omborga o‘tishdan oldin fayllarni ayni kalitlar bilan ko‘chirib, hash va ruxsatlarni tekshiring. O‘chirish navbatini avval tugating. Rollback uchun eski ombor nusxasini saqlang. Testlar faqat alohida `demolens-test-` prefiksli bucket bilan `RUN_STORAGE_TESTS=1 python manage.py test matches.test_storage` orqali bajariladi.
