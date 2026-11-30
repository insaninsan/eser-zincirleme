"""3 düğümü ayrı süreçlerde (5001-5003) başlatıp ağ senaryosunu gösterir:
kayıtlar düğümler arasında yayılıyor, geride kalan düğüm en uzun zinciri yakalıyor.
Çalıştır: python demo.py   (düğümler bellekte çalışır, diske ve dış servise bir şey yazmaz)"""
import subprocess
import sys
import time

import requests

from proof import Seal, Step, sha256_hex
from wallet import Wallet

DIFFICULTY = 4
PORTS = [5001, 5002, 5003]
URL = {p: f"http://127.0.0.1:{p}" for p in PORTS}
procs = {}


def start(port):
    procs[port] = subprocess.Popen(
        [sys.executable, "node.py", "--port", str(port), "--difficulty", str(DIFFICULTY),
         "--memory", "--no-timestamp"],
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


def summary(title, work_id):
    print(f"\n--- {title}")
    for p in PORTS:
        if p not in procs:
            print(f"  düğüm {p}: kapalı")
            continue
        chain = requests.get(URL[p] + "/chain").json()["chain"]
        w = requests.get(f"{URL[p]}/work/{work_id}")
        work = f"{len(w.json()['steps'])} adım, {'mühürlü' if w.json()['seal'] else 'mühürsüz'}" \
            if w.status_code == 200 else "yok"
        print(f"  düğüm {p}: uzunluk={len(chain)}  son hash={chain[-1]['hash'][:16]}…  eser: {work}")


def main():
    alice = Wallet()
    work_id = "ag-demo"
    print(f"üretici alice={alice.address[:12]}…  zorluk={DIFFICULTY}")

    start(5001)
    start(5002)
    post(5001, "/peers", {"peers": [URL[5002]]})
    post(5002, "/peers", {"peers": [URL[5001]]})
    summary("Başlangıç: 5001 ve 5002 açık ve bağlı, 5003 kapalı", work_id)

    # İki adım: imza istemcide; özel anahtar düğüme gitmez
    t0 = time.time()
    s1 = Step(work_id=work_id, step_no=1, prev_step_hash="", snapshot_hash=sha256_hex(b"taslak"),
              tool="demo", timestamp=t0).sign(alice)
    s2 = Step(work_id=work_id, step_no=2, prev_step_hash=s1.tx_id, snapshot_hash=sha256_hex(b"bitmis"),
              tool="demo", timestamp=t0 + 30).sign(alice)
    for s in (s1, s2):
        r = post(5001, "/transactions", s.to_dict())
        print(f"\nadım {s.step_no} 5001'e gönderildi: HTTP {r.status_code}")
    pending = requests.get(URL[5002] + "/transactions/pending").json()
    print(f"5002'nin bekleyen kayıtları (yayılma ile geldi): {len(pending)} adet")

    post(5002, "/mine")
    summary("5002 iki adımı içeren bloğu kazdı -> 5001'e yayıldı", work_id)

    seal = Seal(work_id=work_id, final_hash=s2.snapshot_hash, perceptual_hash="", step_count=2,
                first_step_at=s1.timestamp, last_step_hash=s2.tx_id, timestamp=t0 + 35).sign(alice)
    post(5001, "/transactions", seal.to_dict())
    post(5001, "/mine")
    summary("Alice eseri mühürledi, 5001 kazdı", work_id)

    late = Step(work_id=work_id, step_no=3, prev_step_hash=s2.tx_id, snapshot_hash=sha256_hex(b"sonradan"),
                tool="demo", timestamp=t0 + 40).sign(alice)
    r = post(5002, "/transactions", late.to_dict())
    print(f"\nMühürden sonra adım (5002'ye): HTTP {r.status_code} {r.json()}")

    start(5003)
    summary("5003 açıldı ama kimseyle bağlantısı yok", work_id)
    post(5003, "/peers", {"peers": [URL[5001], URL[5002]]})
    r = post(5003, "/resolve").json()
    print(f"\n5003 /resolve: {r}")
    summary("5003 geride kalmıştı, zinciri yakaladı", work_id)


if __name__ == "__main__":
    try:
        main()
    finally:
        for p in procs.values():
            p.terminate()
