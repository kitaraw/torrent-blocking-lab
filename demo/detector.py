"""Детектор: читает журнал, узнаёт клиента, предупреждает и отключает.

Упрощённая версия того, что работает на серверах. Сообщения печатаются на
экран, а не уходят в Telegram. Минута здесь длится одну секунду.
"""
import json
import re
import subprocess
import time

MINUTE = 1
GRACE = 15 * MINUTE       # от предупреждения до первого отключения
FREEZE = 5 * MINUTE       # на сколько отключаем
QUIET = 15 * MINUTE       # столько тишины значит «торрент выключен»
DAY = 24 * 60 * MINUTE    # через сутки без торрентов начинаем с предупреждения
HITS_TO_FREEZE = 3

JOURNAL = "/tmp/torrent.log"
PEERS = json.load(open("/demo/peers.json", encoding="utf-8"))


def restrict(name, ip, seconds):
    subprocess.run(["ipset", "add", name, ip, "timeout", str(seconds), "-exist"], check=True)


def signal_name(fields):
    if fields["PROTO"] == "UDP":
        # 16 байт запроса и 8 байт заголовка UDP
        return "запрос к UDP-трекеру" if fields["LEN"] == "24" else "DHT, поиск участников раздачи"
    return "запрос к HTTP-трекеру" if fields["DPT"] == "80" else "соединение BitTorrent"


def step(case, hits, now, previous_run):
    """Один шаг по одному клиенту. Возвращает (дело, действие)."""
    if case and now - case["last_hit"] > DAY:
        case = None
    if not case:
        if not hits:
            return None, None
        return {"last_hit": now, "armed_at": now + GRACE, "hits": 0,
                "freezes": 0, "frozen_until": 0, "stopped": False}, "warn"

    if hits:
        case["last_hit"] = now
        # Считаем только то, что записано после ожидания или прошлого отключения.
        if previous_run >= case["armed_at"]:
            case["hits"] += hits
            case["stopped"] = False
        if case["hits"] >= HITS_TO_FREEZE:
            case.update(hits=0, freezes=case["freezes"] + 1,
                        frozen_until=now + FREEZE, armed_at=now + FREEZE)
            return case, "freeze"

    if not case["stopped"] and now - max(case["last_hit"], case["frozen_until"]) >= QUIET:
        case.update(stopped=True, hits=0)
        return case, "stopped"
    return case, None


def main():
    say = lambda text: print("\n" + text, flush=True)
    cases, previous_run = {}, 0
    journal = open(JOURNAL, encoding="utf-8", errors="replace")
    journal.seek(0, 2)
    while True:
        now = time.time()
        seen = {}
        for line in journal:
            fields = dict(re.findall(r"([A-Z]+)=(\S+)", line))
            if "BT_PROTO" in line and fields.get("SRC") in PEERS:
                seen.setdefault(fields["SRC"], []).append(fields)

        for ip in set(cases) | set(seen):
            hits = seen.get(ip, [])
            if hits:
                restrict("torrent_confirmed", ip, DAY)
                restrict("torrent_limited", ip, GRACE)
            cases[ip], action = step(cases.get(ip), len(hits), now, previous_run)
            if action == "warn":
                hit = hits[-1]
                say(f"  ⚠️  {PEERS[ip]}: через ваш VPN идёт торрент-трафик\n"
                    f"      Признак: {signal_name(hit)}\n"
                    f"      {hit['PROTO']}, с порта {hit['SPT']} на {hit['DST']}, порт {hit['DPT']}\n"
                    f"      Закройте торрент-клиент. Через 15 минут проверим снова.")
            elif action == "freeze":
                say(f"  ⛔ {PEERS[ip]}: торрент всё ещё работает.\n"
                    f"      Конфигурация отключена на 5 минут, раз {cases[ip]['freezes']}.")
                restrict("torrent_freeze", ip, FREEZE)
            elif action == "stopped":
                say(f"  ✅ {PEERS[ip]}: торрент-трафика больше нет, ограничения сняты.")
            if cases[ip] is None:
                del cases[ip]
        previous_run = now
        time.sleep(max(0, now + MINUTE - time.time()))


if __name__ == "__main__":
    main()
