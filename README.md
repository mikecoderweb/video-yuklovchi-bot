# Telegram Video Yuklovchi Bot

Python 3.11+ · aiogram 3 · yt-dlp · gallery-dl · ffmpeg

## Mac da ishga tushirish

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm install              # ffmpeg (brew'siz)
cp .env.example .env     # BOT_TOKEN va ADMIN_ID ni yozing
python bot.py
```

Testlar: `python -m unittest -v`

## Render'ga joylash (bepul)

1. Loyihani GitHub'ga yuklang (`.env` yuklanmaydi).
2. render.com → **New → Blueprint** → repo'ni tanlang (`render.yaml` o'qiladi).
3. `BOT_TOKEN` va `ADMIN_ID` ni kiriting → **Apply**.

Render manzilni o'zi beradi va bot webhookni o'zi ulaydi. Bepul rejada 15 daqiqa
jimlikdan keyin servis uxlaydi: birinchi javob 1 daqiqagacha kechikadi.

## Vercel'ga joylash

```bash
npx vercel login
npx vercel link
npx vercel env add BOT_TOKEN production
npx vercel env add ADMIN_ID production
npx vercel deploy --prod
python scripts/webhook.py https://LOYIHA.vercel.app   # bir marta
```

Vercel cheklovlari:
- bitta so'rov 5 daqiqadan oshmaydi, uzun videolar uzilib qoladi;
- yuklash paytidagi "To'xtatish" tugmasi ishlamasligi mumkin;
- statistika, til, bloklash va kunlik limit saqlanmaydi.

Bot uchun Render yaxshiroq mos keladi.

## Webhook haqida

Bitta token bir vaqtda faqat bitta joyda ishlaydi: Render **yoki** Vercel **yoki**
Mac. Mac'da qayta ishlatish uchun avval: `python scripts/webhook.py off`.
Render va Vercel bepul rejalarida `bot.db` qayta joylashda o'chadi. YouTube
server IP manzillarini ko'pincha bloklaydi.

## Serverga joylash (Linux VPS, Docker)

```bash
git clone <repo> bot && cd bot
cp .env.example .env && nano .env
docker compose up -d --build
docker compose logs -f bot
```

Bot yiqilsa yoki server qayta yonsa o'zi ko'tariladi. Bitta token bilan faqat
**bitta** nusxa ishlasin (Mac'dagisini to'xtating).

Haftalik yangilash (`crontab -e`):

```
0 4 * * 1 /path/to/bot/scripts/update.sh >> /var/log/bot-update.log 2>&1
```

## 50 MB dan katta fayllar (Local Bot API)

1. https://my.telegram.org dan `api_id` va `api_hash` oling.
2. Botni bulutli API dan bir marta chiqaring:
   `https://api.telegram.org/bot<TOKEN>/logOut`
3. `.env`:
   ```
   TELEGRAM_API_ID=...
   TELEGRAM_API_HASH=...
   BOT_API_URL=http://telegram-bot-api:8081
   MAX_FILE_MB=2000
   ```
4. `docker compose --profile localapi up -d --build`

`TELEGRAM_LOCAL` rejimida server yuklab olingan faylni diskdagi yo'l sifatida
beradi. "Qo'shiqni topish" ishlashi uchun `botapi` volume'ini bot konteyneriga
ham `/var/lib/telegram-bot-api` ga ulang, fayllarni o'qish ruxsatini bering va
`BOT_API_LOCAL_FILES=1` qiling.

Katta fayllar uchun diskda joy va `MAX_CONCURRENT` ni hisobga oling.

## Admin

`/admin`, `/stats`, `/users`, `/block ID`, `/unblock ID`.

Reklama: `/reklama`, keyin xabarni yuboring.

Majburiy obuna: `/addchannel @kanal`, `/delchannel @kanal`, `/channels`
(bot kanalda admin bo'lishi kerak).

`ADMIN_ID` — superadmin. Faqat u `/addadmin`, `/deladmin` (ID yoki @username),
`/admins` va `/feed` ni ishlata oladi.

Yuklashda xato bo'lsa adminga xabar keladi (bir xil xato 10 daqiqada bir marta).
Bot sizga yozishi uchun avval o'zingiz `/start` bosing.

## Tuzilishi

| Fayl | Vazifasi |
|---|---|
| `bot.py` | ishga tushirish |
| `videobot/handlers.py` | buyruqlar, tugmalar, yuklash jarayoni |
| `videobot/downloader.py` | video va MP3 (yt-dlp) |
| `videobot/gallery.py` | rasm postlari va karusel (gallery-dl) |
| `videobot/music.py` | qo'shiqni aniqlash (Shazam) |
| `videobot/access.py` | bloklash, til, majburiy obuna |
| `videobot/admin.py`, `notify.py` | admin panel, xato xabarlari |
| `videobot/security.py` | havolani tekshirish (SSRF himoyasi) |
| `videobot/storage.py` | SQLite |
| `videobot/media.py`, `config.py`, `texts.py` | ffmpeg, sozlamalar, matnlar (uz/ru/en) |

## Eslatmalar

- Instagram ko'pincha `cookies.txt` talab qiladi. Asosiy akkauntingiz cookie'sini
  ishlatmang: akkaunt bloklanishi mumkin.
- Serverda ichki tarmoqqa chiqishni firewall bilan ham yoping: havola tekshiruvi
  redirect va DNS rebinding holatlarini to'liq qoplamaydi.
- Bot profil rasmi: @BotFather → `/setuserpic` → `assets/avatar.png`
