"""Клиент стенда: отправляет один пакет и ждёт ответа.

  client.py АДРЕС ВИД            напечатает passed или blocked
  client.py АДРЕС torrent        ищет участников через DHT, пока не остановят
"""
import os
import socket
import sys
import time

INTERNET = "203.0.113.40"
NODE_ID = b"-qB4650-abcdefghijkl"
INFO_HASH = b"0123456789abcdefghij"
DHT_SEARCH = b"d1:ad2:id20:" + NODE_ID + b"9:info_hash20:" + INFO_HASH + b"e1:q9:get_peers1:t2:aa1:y1:qe"

# вид: (протокол, порт назначения, порт отправителя или 0, содержимое)
PACKETS = {
    "site": ("tcp", 80, 0, b"GET / HTTP/1.1\r\nHost: site.example\r\n\r\n"),
    "site_from_6881": ("tcp", 443, 6881, b"\x16\x03\x01" + os.urandom(200)),
    "dns": ("udp", 53, 0, b"\xaa\xaa\x01\x00\x00\x01" + bytes(6) + b"\x04site\x07example\x00\x00\x01\x00\x01"),
    "game": ("udp", 27015, 0, b"game" + os.urandom(60)),
    "camera_6881": ("udp", 6881, 0, b"video" + os.urandom(100)),
    "http_tracker": ("tcp", 80, 0, b"GET /announce?info_hash=%9A%1C&peer_id=-qB4650-&port=6881 HTTP/1.1\r\n"
                                   b"Host: tracker.example\r\n\r\n"),
    "udp_tracker": ("udp", 1337, 0, bytes.fromhex("0000041727101980" "00000000") + os.urandom(4)),
    "dht": ("udp", 51820, 0, DHT_SEARCH),
    "handshake": ("tcp", 51820, 0, b"\x13BitTorrent protocol" + bytes(8) + INFO_HASH + NODE_ID),
    "encrypted": ("tcp", 51820, 0, os.urandom(200)),
}


def open_socket(ip, proto, source_port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM if proto == "tcp" else socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((ip, source_port))
    sock.settimeout(1)
    return sock


def passes(ip, kind):
    proto, port, source_port, payload = PACKETS[kind]
    with open_socket(ip, proto, source_port) as sock:
        try:
            sock.connect((INTERNET, port))
            sock.sendall(payload)
            return sock.recv(16) == b"ok"
        except socket.timeout:
            return False


if __name__ == "__main__":
    address, what = sys.argv[1:]
    if what == "torrent":
        dht = open_socket(address, "udp", 6881)
        while True:
            dht.sendto(DHT_SEARCH, (INTERNET, 51820))
            time.sleep(0.2)
    print("passed" if passes(address, what) else "blocked")
