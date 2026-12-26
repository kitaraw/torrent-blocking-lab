"""«Интернет» стенда: отвечает ok на всё, что до него дошло."""
import selectors
import socket

TCP_PORTS = 80, 443, 6881, 51820
UDP_PORTS = 53, 1337, 6881, 27015, 51820

selector = selectors.DefaultSelector()
for port in TCP_PORTS:
    server = socket.create_server(("203.0.113.40", port))
    selector.register(server, selectors.EVENT_READ, "accept")
for port in UDP_PORTS:
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("203.0.113.40", port))
    selector.register(server, selectors.EVENT_READ, "udp")

while True:
    for key, _ in selector.select():
        sock = key.fileobj
        if key.data == "accept":
            selector.register(sock.accept()[0], selectors.EVENT_READ, "tcp")
        elif key.data == "udp":
            sock.sendto(b"ok", sock.recvfrom(2048)[1])
        else:
            try:
                if sock.recv(2048):
                    sock.sendall(b"ok")
            except OSError:
                pass
            selector.unregister(sock)
            sock.close()
