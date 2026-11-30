"""Aşama 5: dört demo senaryosu, beklenen sonuçlarıyla.

  python demo_scenarios.py                                  # kendi düğümünü başlatır (zorluk 4)
  python demo_scenarios.py --node http://127.0.0.1:5001     # çalışan düğümünü kullanır

Üretilen dosyalar samples/senaryolar/ altında kalır (web doğrulama sayfasına da yüklenebilir).
"""
import argparse
import logging
import shutil
import sys
import threading
import time
from pathlib import Path

import requests
from werkzeug.serving import make_server

from cli import format_report, record_folder, verify_file, write_package
from make_sample import compressed_copy, make_drawing_steps
from miner import mine_block, proof_of_work
from node import create_app
from proof import Step
from wallet import Wallet

OUT = Path(__file__).parent / "samples" / "senaryolar"
ROOT = Path(__file__).parent


def start_node(difficulty):
    """Bu süreç içinde rastgele boş portta bir düğüm başlatır. (url, app, server) döner."""
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # istek log'ları çıktıyı boğmasın
    app = create_app(difficulty)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}", app, server


def header(n, title, expected):
    print("\n" + "=" * 78)
    print(f"SENARYO {n}: {title}")
    print(f"Beklenen: {expected}")
    print("=" * 78)


def verdict(ok):
    print(f"\nSONUÇ: {'✓ beklendiği gibi' if ok else '✗ BEKLENMEYEN SONUÇ'}")
    return ok


def rel(path):
    return Path(path).relative_to(ROOT)


# ---------- Senaryo 1 ----------

def scenario_1_hand_drawn(node_url, alice):
    header(1, "Elle çizilen eser (çok adım)",
           "dosya tam eşleşmeyle bulunur; 6 adım, birkaç dakikalık zaman çizelgesi")
    files = make_drawing_steps(OUT / "1_elle_cizim", steps=6, start_ts=time.time() - 6 * 40 - 60)
    rec = record_folder(files[0].parent, node_url, alice, tool="fırça")
    print(f"$ record {rel(files[0].parent)}  -> eser {rec['work_id']}, "
          f"{len(rec['steps'])} adım, blok #{rec['block_index']}")
    pkg = write_package(rec, OUT / "1_surec.zip")  # doğrulama sayfasında oynatmak için
    print(f"Süreç paketi: {rel(pkg)} (üreticide kalır; doğrulama sayfasına yüklenince oluşum oynatılır)\n")
    report = verify_file(files[-1], node_url)
    print(format_report(report))
    res = report["results"]
    ok = (len(res) == 1 and res[0]["role"] == "final" and len(res[0]["work"]["steps"]) == 6
          and res[0]["work"]["creator_pubkey"] == alice.public_key_hex)
    original = {"files": files, "work_id": rec["work_id"], "steps": rec["steps"], "seal": rec["seal"]}
    return verdict(ok), original


# ---------- Senaryo 2 ----------

def scenario_2_single_upload(node_url, original, mallory):
    header(2, "Aynı görsel, başka biri tarafından tek adımda yüklendi",
           "iki eser listelenir; üstte zincire önce giren 6 adımlı özgün, altta 1 adımlı kopya (süre 0)")
    folder = OUT / "2_tek_adim"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "yuklenen.png"
    shutil.copy(original["files"][-1], target)  # bayt bayt aynı dosya; zamanı = kopyalama anı
    rec = record_folder(folder, node_url, mallory, tool="yükleme")
    print(f"$ record {rel(folder)}  (başka anahtar) -> eser {rec['work_id']}, "
          f"1 adım, blok #{rec['block_index']}\n")
    report = verify_file(target, node_url)
    print(format_report(report))
    res = report["results"]
    ok = ([len(r["work"]["steps"]) for r in res] == [6, 1]
          and res[0]["work_id"] == original["work_id"]
          and res[1]["work"]["creator_pubkey"] == mallory.public_key_hex)
    return verdict(ok)


# ---------- Senaryo 3 ----------

def scenario_3_compressed(node_url, original):
    header(3, "JPEG'e dönüştürülüp küçültülmüş kopya (%50 boyut, kalite 50)",
           "tam eşleşme YOK; algısal eşleşme özgün eseri bulur")
    copy = compressed_copy(original["files"][-1], OUT / "3_sikistirilmis.jpg", scale=0.5, quality=50)
    print(f"Kopya: {rel(copy)} ({copy.stat().st_size} bayt; özgün PNG "
          f"{original['files'][-1].stat().st_size} bayt)\n")
    report = verify_file(copy, node_url)
    print(format_report(report))
    res = report["results"]
    ok = (report["perceptual"] and bool(res) and res[0]["work_id"] == original["work_id"]
          and all(r["role"] == "perceptual" for r in res))
    return verdict(ok)


# ---------- Senaryo 4 ----------

def scenario_4_fake_history(node_url, original, alice, mallory):
    header(4, "Geçmişe sahte adım ekleme denemesi",
           "dört deneme de reddedilir; özgün eserin zaman çizelgesi değişmez")
    steps, seal, work_id = original["steps"], original["seal"], original["work_id"]
    fake = "f" * 64  # sahte bir ara görüntünün hash'i
    outcomes = []

    def attempt(label, step):
        r = requests.post(f"{node_url}/transactions", json=step.to_dict(), timeout=30)
        rejected = r.status_code == 400
        print(f"  {label}\n      -> HTTP {r.status_code}: {'REDDEDİLDİ' if rejected else 'KABUL EDİLDİ!'}")
        outcomes.append(rejected)

    print("API üzerinden:")
    attempt("a) Mallory, Alice'in eserine kendi anahtarıyla 7. adım ekliyor",
            Step(work_id=work_id, step_no=7, prev_step_hash=steps[-1].tx_id, snapshot_hash=fake,
                 tool="sahte", timestamp=steps[-1].timestamp + 1).sign(mallory))
    attempt("b) Alice, 2. ve 3. adımın ARASINA geriye tarihli bir adım sokmaya çalışıyor",
            Step(work_id=work_id, step_no=3, prev_step_hash=steps[1].tx_id, snapshot_hash=fake,
                 tool="sahte", timestamp=(steps[1].timestamp + steps[2].timestamp) / 2).sign(alice))
    attempt("c) Alice, mühürden SONRA 7. adım ekliyor",
            Step(work_id=work_id, step_no=7, prev_step_hash=steps[-1].tx_id, snapshot_hash=fake,
                 tool="sahte", timestamp=seal.timestamp + 1).sign(alice))

    print("\nAğ üzerinden:")
    honest_chain = requests.get(f"{node_url}/chain", timeout=30).json()
    rogue_url, rogue_app, rogue_server = start_node(honest_chain["difficulty"])
    try:
        rogue = rogue_app.blockchain
        assert rogue.replace_chain(honest_chain["chain"])  # zincirin birebir kopyası
        # 2. adımın zamanını 1 gün geriye çek ("aslında dün başlamıştım")
        target = next(i for i, b in enumerate(rogue.chain) for t in b.transactions
                      if t.get("work_id") == work_id and t.get("step_no") == 2)
        for t in rogue.chain[target].transactions:
            if t.get("work_id") == work_id and t.get("step_no") == 2:
                t["timestamp"] -= 24 * 3600
        # Değişen bloktan itibaren bağları düzelt ve PoW'u yeniden yap (blok düzeyinde kusursuz)
        for i in range(target, len(rogue.chain)):
            if i > target:
                rogue.chain[i].previous_hash = rogue.chain[i - 1].hash
            proof_of_work(rogue.chain[i], rogue.difficulty)
        # Daha UZUN görünsün: iki blok daha kaz
        mine_block(rogue, "mallory")
        mine_block(rogue, "mallory")
        print(f"  d) Sahte düğüm: 2. adımın zamanını 1 gün geri çekti, blokları yeniden kazdı,")
        print(f"     zinciri {len(honest_chain['chain'])} -> {len(rogue.chain)} bloğa uzattı. "
              f"Dürüst düğüm onunla senkronize oluyor…")
        requests.post(f"{node_url}/peers", json={"peers": [rogue_url]}, timeout=30)
        r = requests.post(f"{node_url}/resolve", timeout=60).json()
        rejected = r["replaced"] is False
        print(f"      -> replaced={r['replaced']}, dürüst zincir uzunluğu {r['length']}: "
              f"{'REDDEDİLDİ (imza tutmuyor)' if rejected else 'KABUL EDİLDİ!'}")
        outcomes.append(rejected)
    finally:
        rogue_server.shutdown()

    # Özgün eser hâlâ aynı mı?
    report = verify_file(original["files"][-1], node_url)
    work = report["results"][0]["work"]
    unchanged = ([s.tx_id for s in work["steps"]] == [s.tx_id for s in steps]
                 and work["steps"][1].timestamp == steps[1].timestamp)
    print(f"\nÖzgün eser hâlâ {len(work['steps'])} adım, 2. adımın zamanı değişmedi: "
          f"{'evet' if unchanged else 'HAYIR'}")
    return verdict(all(outcomes) and len(outcomes) == 4 and unchanged)


# ---------- Hepsi ----------

def run_all(node_url):
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    alice, mallory = Wallet(), Wallet()
    print(f"Düğüm: {node_url}")
    print(f"Alice (özgün üretici): {alice.address}")
    print(f"Mallory (kopyalayan) : {mallory.address}")
    ok1, original = scenario_1_hand_drawn(node_url, alice)
    ok2 = scenario_2_single_upload(node_url, original, mallory)
    ok3 = scenario_3_compressed(node_url, original)
    ok4 = scenario_4_fake_history(node_url, original, alice, mallory)
    results = [ok1, ok2, ok3, ok4]
    print("\n" + "=" * 78)
    print("ÖZET: " + "  ".join(f"S{i}={'✓' if ok else '✗'}" for i, ok in enumerate(results, 1)))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="Üretim ispatı demo senaryoları")
    parser.add_argument("--node", help="çalışan bir düğüm (verilmezse yenisi başlatılır)")
    parser.add_argument("--difficulty", type=int, default=4)
    args = parser.parse_args(argv)
    server = None
    node_url = args.node
    if not node_url:
        node_url, _, server = start_node(args.difficulty)
    try:
        return 0 if all(run_all(node_url)) else 1
    finally:
        if server:
            server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
