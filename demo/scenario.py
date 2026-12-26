"""Сценарий: собирает сеть, отправляет пакеты и сверяет результат с ожидаемым."""
import re
import subprocess
import sys
import time

IVAN, MARIA = "10.8.0.25", "10.8.0.26"
TESTER = "10.8.0.10"  # с него проверяем отдельные пакеты
JOURNAL = "/tmp/torrent.log"
ULOGD = """[global]
logfile="/dev/null"
stack=log1:NFLOG,base1:BASE,ifi1:IFINDEX,ip2str1:IP2STR,print1:PRINTPKT,emu1:LOGEMU
[log1]
group=1
[emu1]
file="/tmp/torrent.log"
sync=1
"""
# Контейнер играет роль VPN-сервера. client и internet — отдельные сети по бокам.
NETWORK = """
ip netns add client
ip netns add internet
ip link add vpn0 type veth peer name eth0 netns client
ip link add wan0 type veth peer name eth0 netns internet
ip addr add 10.8.0.1/24 dev vpn0
ip addr add 203.0.113.1/24 dev wan0
ip link set vpn0 up
ip link set wan0 up
ip -n client addr add 10.8.0.10/24 dev eth0
ip -n client addr add 10.8.0.25/24 dev eth0
ip -n client addr add 10.8.0.26/24 dev eth0
ip -n client link set eth0 up
ip -n client route add default via 10.8.0.1
ip -n internet addr add 203.0.113.40/24 dev eth0
ip -n internet link set eth0 up
ip -n internet route add default via 203.0.113.1
"""
CLIENT = ["ip", "netns", "exec", "client", "python3", "/demo/client.py"]
failures = 0


def check(title, ip, kind, expected):
    global failures
    result = subprocess.run(CLIENT + [ip, kind], capture_output=True, text=True, check=True).stdout.strip()
    ok = result == expected
    failures += not ok
    label = "прошёл" if result == "passed" else "заблокирован"
    print(f"  {title:<48} {label}{'' if ok else '   ← ОЖИДАЛОСЬ ДРУГОЕ'}")


def frozen():
    return subprocess.run(["ipset", "test", "torrent_freeze", IVAN], capture_output=True).returncode == 0


def wait(condition, what, limit=30):
    deadline = time.time() + limit
    while not condition():
        if time.time() > deadline:
            sys.exit(f"Не дождались: {what}")
        time.sleep(0.05)


def main():
    for command in NETWORK.strip().splitlines():
        subprocess.run(command.split(), check=True)
    subprocess.run(["sh", "/demo/firewall.sh"], check=True)
    open("/tmp/ulogd.conf", "w").write(ULOGD)
    open(JOURNAL, "w").close()
    subprocess.Popen(["ulogd", "-c", "/tmp/ulogd.conf"], stderr=subprocess.DEVNULL)
    subprocess.Popen(["ip", "netns", "exec", "internet", "python3", "/demo/internet.py"])
    time.sleep(1.5)

    print("1. ОБЫЧНЫЕ ПАКЕТЫ")
    check("Сайт", TESTER, "site", "passed")
    check("DNS", TESTER, "dns", "passed")
    check("Игра", TESTER, "game", "passed")
    check("Сайт, порт отправителя случайно 6881", TESTER, "site_from_6881", "passed")
    check("Камера, которая работает на порту 6881", TESTER, "camera_6881", "passed")

    print("\n2. ТОРРЕНТ-ПАКЕТЫ")
    check("Запрос к трекеру по HTTP", TESTER, "http_tracker", "blocked")
    check("Запрос к трекеру по UDP", TESTER, "udp_tracker", "blocked")
    check("Поиск участников через DHT", TESTER, "dht", "blocked")
    check("Приветствие BitTorrent", TESTER, "handshake", "blocked")
    check("Полностью зашифрованный обмен", TESTER, "encrypted", "passed")

    print("\n   Что осталось в журнале:")
    shown = set()
    for line in open(JOURNAL, encoding="utf-8", errors="replace"):
        fields = dict(re.findall(r"([A-Z]+)=(\S+)", line))
        if (fields["PROTO"], fields["DPT"]) not in shown:
            shown.add((fields["PROTO"], fields["DPT"]))
            print("   BT_PROTO " + " ".join(f"{k}={fields[k]}" for k in ("SRC", "DST", "PROTO", "SPT", "DPT")))

    print("\n3. ВЕЧЕР С ТОРРЕНТОМ (минута идёт за секунду)")
    started = time.time()

    def moment(text):
        minutes = int(time.time() - started)
        print(f"\n[20:{minutes:02d}] {text}")

    moment("Иван включил торрент-клиент")
    detector = subprocess.Popen(["python3", "-u", "/demo/detector.py"])
    time.sleep(0.5)
    torrent = subprocess.Popen(CLIENT + [IVAN, "torrent"])
    time.sleep(2.5)

    moment("После предупреждения")
    check("Иван: сайт", IVAN, "site", "passed")
    check("Иван: игра", IVAN, "game", "blocked")
    check("Иван: порт 6881", IVAN, "camera_6881", "blocked")
    check("Мария: игра", MARIA, "game", "passed")
    check("Мария: порт 6881", MARIA, "camera_6881", "passed")

    wait(frozen, "первое отключение")
    moment("Конфигурация отключена")
    check("Иван: сайт", IVAN, "site", "blocked")
    check("Мария: сайт", MARIA, "site", "passed")

    wait(lambda: not frozen(), "возврат доступа")
    moment("Пять минут прошли, ядро само вернуло доступ")
    check("Иван: сайт", IVAN, "site", "passed")

    wait(frozen, "второе отключение")
    moment("Торрент всё ещё включён, конфигурация снова отключена")
    check("Иван: сайт", IVAN, "site", "blocked")
    torrent.terminate()
    moment("Иван закрыл торрент-клиент")

    wait(lambda: not frozen(), "возврат доступа")
    moment("Доступ вернулся")
    check("Иван: сайт", IVAN, "site", "passed")

    time.sleep(17)
    moment("Прошло 15 минут тишины")
    check("Иван: сайт", IVAN, "site", "passed")
    check("Иван: игра", IVAN, "game", "passed")
    check("Иван: порт 6881, закрыт на сутки", IVAN, "camera_6881", "blocked")

    print("\n4. ДЕТЕКТОР УПАЛ, ПОКА КЛИЕНТ ОТКЛЮЧЁН")
    detector.kill()
    subprocess.run(["ipset", "add", "torrent_freeze", IVAN, "timeout", "3"], check=True)
    check("Иван: сайт", IVAN, "site", "blocked")
    wait(lambda: not frozen(), "возврат доступа без детектора")
    check("Иван: сайт после окончания таймера", IVAN, "site", "passed")

    print("\nВсё сработало как ожидалось." if not failures else f"\nНе совпало с ожидаемым: {failures}")
    sys.exit(bool(failures))


main()
