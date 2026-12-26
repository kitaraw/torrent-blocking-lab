FROM debian:bookworm-slim
# Если пакеты качаются медленно: MIRROR=mirror.yandex.ru ./run.sh
ARG MIRROR=deb.debian.org
RUN sed -i "s/deb.debian.org/$MIRROR/" /etc/apt/sources.list.d/debian.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends python3 iptables ipset iproute2 ulogd2 \
 && rm -rf /var/lib/apt/lists/*
COPY demo /demo
CMD ["python3", "-u", "/demo/scenario.py"]
