#!/bin/sh
# Собирает стенд и запускает его. Сети у контейнера нет: все пакеты остаются внутри.
set -e
cd "$(dirname "$0")"
echo "Собираем образ, в первый раз это может занять несколько минут..."
docker build -q --build-arg "MIRROR=${MIRROR:-deb.debian.org}" -t torrent-demo . >/dev/null
docker run --rm --privileged --network none --sysctl net.ipv4.ip_forward=1 torrent-demo
