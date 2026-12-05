# Telegram Video Yuklovchi Bot

Python 3.11+ · aiogram 3 · yt-dlp · ffmpeg

## Ishga tushirish (Mac)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# ffmpeg (brew'siz); bot uni node_modules ichidan o'zi topadi
npm install

cp .env.example .env     # BOT_TOKEN ni yozing
python bot.py
```

Testlar: `python -m unittest -v`

## Tuzilishi

| Fayl | Vazifasi |
|---|---|
| `bot.py` | ishga tushirish |
| `videobot/handlers.py` | buyruqlar, tugmalar, yuklash jarayoni |
| `videobot/downloader.py` | yt-dlp |
| `videobot/security.py` | havolani tekshirish (SSRF himoyasi) |
| `videobot/media.py` | ffmpeg: muqova va o'lchamlar |
| `videobot/storage.py` | SQLite: file_id keshi, statistika |
| `videobot/config.py`, `texts.py` | sozlamalar va matnlar |

## Imkoniyatlar

- Muqova, nom, platforma, davomiylik va hajm bilan kartochka
- 1080p / 720p / 480p / 360p / MP3
- Progress bar, navbat, yuklashni to'xtatish
- Fayl katta bo'lsa sifat avtomatik pasayadi
- Bir marta yuklangan video qayta so'ralsa darhol yuboriladi
- Xatodan keyin tugmalar qaytadi
- `/stats` (faqat `ADMIN_ID`)

## Eslatmalar

- yt-dlp ni yangilab turing: `pip install -U "yt-dlp[default]"`
- Login talab qilinsa: cookies.txt eksport qilib, `COOKIES_FILE` ga yozing.
- Serverga qo'yilganda ichki tarmoqqa chiqishni firewall bilan ham yoping:
  havola tekshiruvi redirect va DNS rebinding holatlarini to'liq qoplamaydi.
- Bot profil rasmi: @BotFather → `/setuserpic` → `assets/avatar.png`
