FROM python:3.13-slim

# ffmpeg: birlashtirish va MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# deno: YouTube uchun (Debian'dagi nodejs 20 eskirgan, yt-dlp 22+ talab qiladi)
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py ./
COPY videobot ./videobot
COPY assets ./assets

RUN useradd --create-home --uid 10001 bot && mkdir /data && chown bot /data
USER bot
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
CMD ["python", "bot.py"]
