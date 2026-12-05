#!/bin/sh
# yt-dlp va gallery-dl ni yangilab, botni qayta ishga tushiradi.
set -eu
cd "$(dirname "$0")/.."
docker compose build --no-cache --pull bot
docker compose up -d
docker image prune -f
