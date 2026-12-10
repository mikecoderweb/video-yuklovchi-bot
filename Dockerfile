FROM python:3.13-slim

# ffmpeg: birlashtirish va MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# node 22: YouTube uchun (Debian'dagi nodejs 20 eskirgan). Xotira cheklangan:
# bepul serverda 512 MB, deno bunga sig'madi
COPY --from=node:22-trixie-slim /usr/local/bin/node /usr/local/bin/node
ENV NODE_OPTIONS="--max-old-space-size=160 --max-semi-space-size=1"

WORKDIR /app
# deps-version.txt haftada o'zgaradi: shunda pip eski qatlamni ishlatmay, yangisini o'rnatadi
COPY requirements.txt deps-version.txt ./
RUN pip install --no-cache-dir -U -r requirements.txt

COPY bot.py ./
COPY videobot ./videobot
COPY assets ./assets

RUN useradd --create-home --uid 10001 bot && mkdir /data && chown bot /data
USER bot
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
CMD ["python", "bot.py"]
