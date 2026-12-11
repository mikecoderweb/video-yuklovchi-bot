FROM python:3.13-slim

# ffmpeg: birlashtirish va MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# YouTube uchun tekin Cloudflare WARP proxy (videobot/warp.py). Fayllar tekshiriladi
RUN cd /tmp \
    && curl -fsSL -o wgcf https://github.com/ViRb3/wgcf/releases/download/v2.3.1/wgcf_2.3.1_linux_amd64 \
    && curl -fsSL -o wireproxy.tar.gz https://github.com/windtf/wireproxy/releases/download/v1.1.3/wireproxy_linux_amd64.tar.gz \
    && echo "4fb7a136aa470ece11d17949c7db07b040ec9c604742dc8680bcf1889f85d0c8  wgcf" | sha256sum -c \
    && echo "e88c1d090740373fc606c1bafd81d9a5eadc642cce5667616e20e9d7a444f51c  wireproxy.tar.gz" | sha256sum -c \
    && tar xzf wireproxy.tar.gz -C /usr/local/bin wireproxy \
    && install -m 755 wgcf /usr/local/bin/wgcf \
    && rm wgcf wireproxy.tar.gz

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
