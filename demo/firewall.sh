#!/bin/sh
# Правила шлюза. Порядок важен: сначала признаки торрента, потом ограничения.
set -e

# Списки адресов с таймером. Просроченные адреса ядро убирает само.
ipset create torrent_confirmed hash:ip timeout 0   # торрент подтверждён, торрент-порты закрыты
ipset create torrent_limited   hash:ip timeout 0   # разрешены только сайты, DNS и время
ipset create torrent_freeze    hash:ip timeout 0   # отключён полностью

# Записать в журнал и отбросить. Лимит записей свой у каждого адреса.
# На сервере здесь действие LOG и журнал ядра. Из контейнера он недоступен,
# поэтому в стенде NFLOG: строки такие же, но их пишет программа ulogd.
iptables -N LOG_AND_DROP
iptables -A LOG_AND_DROP -m hashlimit --hashlimit-name torrent_log --hashlimit-mode srcip \
         --hashlimit-upto 10/sec --hashlimit-burst 20 -j NFLOG --nflog-group 1 --nflog-prefix "BT_PROTO "
iptables -A LOG_AND_DROP -j DROP

iptables -N TORRENT
# 1. Запросы к трекерам, до разрешения порта 80
iptables -A TORRENT -p tcp --dport 80 -m string --algo bm --string "info_hash=" -j LOG_AND_DROP
iptables -A TORRENT -p udp -m length --length 44 \
         -m string --algo bm --hex-string "|0000041727101980|" -j LOG_AND_DROP
# 2. Сайты, DNS и время
iptables -A TORRENT -p tcp -m multiport --dports 53,80,443,853 -j RETURN
iptables -A TORRENT -p udp -m multiport --dports 53,80,123,443 -j RETURN
# 3. DHT, трекеры на других портах и соединения между участниками
for text in get_peers announce_peer find_node d1:ad2:id20: d1:rd2:id20:; do
    iptables -A TORRENT -p udp -m string --algo bm --string "$text" -j LOG_AND_DROP
done
for text in "BitTorrent protocol" "info_hash="; do
    iptables -A TORRENT -p tcp -m string --algo bm --string "$text" -j LOG_AND_DROP
done
# 4. Торрент-порты закрыты только тем, у кого торрент подтверждён
for proto in tcp udp; do
    iptables -A TORRENT -m set --match-set torrent_confirmed src \
             -p $proto -m multiport --dports 6881:6999,51413 -j DROP
done

# Временное ограничение: новые соединения только к сайтам, DNS и времени
iptables -N LIMITED
iptables -A LIMITED -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
iptables -A LIMITED -p tcp -m multiport --dports 53,80,443 -j RETURN
iptables -A LIMITED -p udp -m multiport --dports 53,123 -j RETURN
iptables -A LIMITED -j DROP

iptables -A FORWARD -s 10.8.0.0/24 -j TORRENT
iptables -A FORWARD -m set --match-set torrent_freeze src -j DROP
iptables -A FORWARD -m set --match-set torrent_freeze dst -j DROP
iptables -A FORWARD -m set --match-set torrent_limited src -j LIMITED
