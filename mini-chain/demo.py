"""3 düğümü ayrı süreçlerde (5001-5003) başlatıp ağ senaryosunu gösterir.
Çalıştır: python demo.py"""
import subprocess
import sys
import time

import requests

from transaction import Transaction
from wallet import Wallet

DIFFICULTY = 4
PORTS = [5001, 5002, 5003]
URL = {p: f"http://127.0.0.1:{p}" for p in PORTS}
procs = {}


def start(port):
    procs[port] = subprocess.Popen(
        [sys.executable, "node.py", "--port", str(port), "--difficulty", str(DIFFICULTY)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(50):  # sunucu ayağa kalkana kadar bekle
        try:
            requests.get(URL[port] + "/chain", timeout=1)
            return
        except requests.ConnectionError:
            time.sleep(0.1)
    raise RuntimeError(f"{port} başlamadı")


def post(port, path, json=None):
    return requests.post(URL[port] + path, json=json, timeout=30)


def summary(title, addresses):
    print(f"\n--- {title}")
    for p in PORTS:
        if p not in procs:
            print(f"  düğüm {p}: kapalı")
            continue
        chain = requests.get(URL[p] + "/chain").json()["chain"]
        bal = {name: requests.get(f"{URL[p]}/balance/{a}").json()["balance"] for name, a in addresses.items()}
        print(f"  düğüm {p}: uzunluk={len(chain)}  son hash={chain[-1]['hash'][:16]}…  bakiyeler={bal}")


def main():
    alice, bob = Wallet(), Wallet()
    who = {"alice": alice.address, "bob": bob.address}
    print(f"alice={alice.address[:12]}…  bob={bob.address[:12]}…  zorluk={DIFFICULTY}")

    start(5001)
    start(5002)
    post(5001, "/peers", {"peers": [URL[5002]]})
    post(5002, "/peers", {"peers": [URL[5001]]})
    summary("Başlangıç: 5001 ve 5002 açık ve bağlı, 5003 kapalı", who)

    post(5001, "/mine", {"miner_address": alice.address})
    post(5001, "/mine", {"miner_address": alice.address})
    summary("5001 iki blok kazdı (alice ödül aldı) -> 5002'ye yayıldı", who)

    tx = Transaction(alice.address, bob.address, 30)
    tx.sign(alice)  # imza istemcide; özel anahtar düğüme gitmez
    r = post(5001, "/transactions", tx.to_dict())
    print(f"\nalice -> bob 30 coin, 5001'e gönderildi: HTTP {r.status_code}")
    pending = requests.get(URL[5002] + "/transactions/pending").json()
    print(f"5002'nin bekleyen işlemleri (yayılma ile geldi): {len(pending)} adet")

    post(5002, "/mine", {"miner_address": bob.address})
    summary("5002 işlemi içeren bloğu kazdı (bob da ödül aldı) -> 5001'e yayıldı", who)

    r = post(5001, "/transactions", tx.to_dict())
    print(f"\nAynı işlem tekrar gönderildi (replay): HTTP {r.status_code} {r.json()}")

    start(5003)
    summary("5003 açıldı ama kimseyle bağlantısı yok", who)
    post(5003, "/peers", {"peers": [URL[5001], URL[5002]]})
    r = post(5003, "/resolve").json()
    print(f"\n5003 /resolve: {r}")
    summary("5003 geride kalmıştı, zinciri yakaladı", who)


if __name__ == "__main__":
    try:
        main()
    finally:
        for p in procs.values():
            p.terminate()
