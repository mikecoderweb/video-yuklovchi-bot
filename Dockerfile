FROM python:3.13-slim

# nodejs: YouTube uchun, ffmpeg: birlashtirish va MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg nodejs \
    && rm -rf /var/lib/apt/lists/*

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
