"""Bir blockchain düğümü (HTTP API). Çalıştır: python node.py --port 5001"""
import argparse
import base64
import sys
import threading
from functools import wraps
from pathlib import Path

import requests
from flask import Flask, jsonify, request, send_from_directory

import embedding
from blockchain import Blockchain
from kanit import build_proof
from miner import mine_block
from panel import JobRunner, install_krita_plugin, krita_status
from perceptual import MAX_DISTANCE, phash_hex, phash_variants, similarity
from proof import tx_from_dict  # step ya da seal
from recording import recording_for_work
from storage import ChainFileError, load_anchors, load_chain, save_chain
from timestamping import DIGICERT_TSA, TimestampError, anchor_bounds, timestamp_block, verify_token
from wallet import address_from_public_key

TIMEOUT = 5  # saniye; cevap vermeyen peer düğümü kilitlemesin
ANCHOR_RETRY = 30  # saniye; dış zaman damgası alınamazsa bu aralıkla yeniden dene


def local_only(view):
    """Betik çalıştıran / dosya yazan uç noktalar sadece bu bilgisayardan gelen isteklere açık."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return jsonify({"error": "bu işlem sadece düğümün çalıştığı bilgisayardan yapılabilir"}), 403
        return view(*args, **kwargs)
    return wrapper


def create_app(difficulty=4, data_file=None, tsa_url=None, tsa_cafile=None,
               anchor_retry=ANCHOR_RETRY, background_anchoring=True, jobs=None, krita_paths=None):
    """data_file verilirse zincir oradan yüklenir (baştan doğrulanarak) ve her değişiklikte
    oraya kaydedilir. Verilmezse zincir sadece bellekte tutulur (testler, demo betiği).
    tsa_url verilirse her yeni zincir ucu arka planda bir RFC 3161 zaman damgası
    otoritesine çapalanır (dışarı sadece blok hash'i gider). tsa_cafile: güvenilen kökler
    (varsayılan certifi; testlerde yerel sahte otoritenin kökü)."""
    app = Flask(__name__, static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # /phash için: 20 MB üstü görüntü kabul edilmez
    blockchain = load_chain(data_file, difficulty) if data_file else Blockchain(difficulty)
    peers = set()  # "http://127.0.0.1:5002" gibi
    lock = threading.Lock()  # zincir/peer durumunu değiştiren işlemler için

    # Dış zaman damgası makbuzları: {blok_hash: kayıt}. Diskten gelenler YENİDEN doğrulanır;
    # sadece doğrulananlar "verified"a girer ve gösterilir.
    anchors = load_anchors(data_file) if data_file else {}
    verified = {}
    chain_hashes = {b.hash for b in blockchain.chain}
    for block_hash, rec in list(anchors.items()):
        try:
            res = verify_token(base64.b64decode(rec["response"]), block_hash, tsa_cafile)
        except (KeyError, ValueError, TypeError, TimestampError):
            continue
        if res["ok"] and block_hash in chain_hashes:
            verified[block_hash] = {"time": res["time"], "tsa": res["tsa"]}

    # Testlerden erişebilmek için
    app.blockchain = blockchain
    app.peers = peers
    app.data_file = data_file
    app.anchors = anchors
    app.verified_anchors = verified

    def persist():
        """Zincir değişti: diske yaz (kilit içinde çağrılır). Yazılamazsa düğüm çalışmaya
        devam eder ama uyarı basar; kayıtlar bellekte durur."""
        if not data_file:
            return
        try:
            save_chain(data_file, blockchain, anchors)
        except OSError as e:
            print(f"UYARI: zincir {data_file} dosyasına yazılamadı: {e}", file=sys.stderr)

    def anchor_tip():
        """Zincirin ucunu dış zaman damgası otoritesine çapalar. Ağ çağrısı kilit DIŞINDA.
        Uç zaten çapalıysa bir şey yapmaz. Başarısızsa TimestampError."""
        if not tsa_url:
            return False
        with lock:
            tip = blockchain.last_block
            if tip.index == 0 or tip.hash in verified:
                return False
            tip_hash = tip.hash
        rec = timestamp_block(tip_hash, tsa_url, tsa_cafile)
        with lock:
            anchors[tip_hash] = rec
            verified[tip_hash] = {"time": rec["time"], "tsa": rec["tsa"]}
            persist()
        return True

    app.anchor_tip = anchor_tip
    wake = threading.Event()

    def anchor_worker():
        failing = False
        while True:
            wake.wait(timeout=anchor_retry)  # yeni blok gelince uyan; yoksa periyodik yeniden dene
            wake.clear()
            try:
                if anchor_tip() and failing:
                    print("Dış zaman damgası yeniden alınabiliyor.", file=sys.stderr)
                failing = False
            except TimestampError as e:
                if not failing:  # her denemede değil, kesinti başlarken bir kez yaz
                    print(f"UYARI: dış zaman damgası alınamadı ({e}); {anchor_retry} sn'de bir "
                          f"yeniden denenecek.", file=sys.stderr)
                failing = True

    if tsa_url and background_anchoring:
        threading.Thread(target=anchor_worker, daemon=True).start()
        wake.set()  # açılışta uç çapasızsa hemen dene

    def broadcast(path, payload=None):
        # Ağ çağrıları kilidin DIŞINDA yapılır (karşılıklı bekleme/kilitlenme olmasın).
        # Cevap vermeyen peer'ı yok say: dağıtık sistemde bir düğümün düşük olması normal.
        for peer in list(peers):
            try:
                requests.post(f"{peer}{path}", json=payload, timeout=TIMEOUT)
            except requests.RequestException:
                pass

    @app.get("/")
    def index():
        # Üretim İspatı giriş sayfası: tuval ve doğrulamaya yönlendirir
        return send_from_directory(app.static_folder, "home.html")

    @app.get("/dugum")
    def node_page():
        # Teknik düğüm ekranı: bekleyen kayıtlar, kazma, peer'lar, ham zincir
        return send_from_directory(app.static_folder, "dugum.html")

    @app.get("/kaydet")
    def record_page():
        # Dosyalardan kaydet: cli.py record'un web karşılığı (imza tarayıcıda)
        return send_from_directory(app.static_folder, "kaydet.html")

    @app.get("/deneyler")
    def experiments_page():
        # Demo senaryoları, ağ demosu, sahtecilik deneyi, algısal ölçüm: betikleri çalıştırır
        return send_from_directory(app.static_folder, "deneyler.html")

    # ---------- Kontrol merkezi (panel.py) ----------

    runner = jobs if jobs is not None else JobRunner()

    @app.get("/api/durum")
    def node_status():
        """Kontrol merkezinin özeti: zincir, eserler, bekleyenler, ağ, dış zaman damgası."""
        with lock:
            works, sealed, steps = set(), 0, 0
            for block in blockchain.chain[1:]:
                for t in block.transactions:
                    works.add(t.get("work_id"))
                    sealed += t.get("type") == "seal"
                    steps += t.get("type") == "step"
            tip = blockchain.last_block
            return jsonify({
                "blocks": len(blockchain.chain), "works": len(works), "sealed": sealed, "steps": steps,
                "pending": len(blockchain.pending_transactions), "peers": len(peers),
                "difficulty": blockchain.difficulty, "data_file": str(data_file) if data_file else None,
                "timestamping": {"enabled": bool(tsa_url), "tsa_url": tsa_url, "anchors": len(verified),
                                 "last": max((v["time"] for v in verified.values()), default=None),
                                 "tip_anchored": tip.index == 0 or tip.hash in verified},
            })

    @app.get("/api/krita")
    def krita_info():
        return jsonify(krita_status(krita_paths))

    @app.post("/api/krita/kur")
    @local_only
    def krita_install():
        ok, output = install_krita_plugin()
        return jsonify({"ok": ok, "output": output, "status": krita_status(krita_paths)}), (200 if ok else 500)

    @app.get("/api/is")
    def job_list():
        return jsonify([{"name": n, "title": j["title"], "about": j["about"], "state": runner.get(n)}
                        for n, j in runner.jobs.items()])

    @app.post("/api/is/<name>")
    @local_only
    def job_start(name):
        if name not in runner.jobs:
            return jsonify({"error": "bilinmeyen iş"}), 404
        return jsonify(runner.start(name)), 202

    @app.get("/api/is/<name>")
    def job_get(name):
        if name not in runner.jobs:
            return jsonify({"error": "bilinmeyen iş"}), 404
        return jsonify(runner.get(name) or {"name": name, "running": False, "output": "", "returncode": None})

    @app.get("/canvas")
    def canvas_page():
        # Çizim tuvali: adımları tarayıcıda imzalayıp bu düğüme gönderir
        return send_from_directory(app.static_folder, "canvas.html")

    @app.get("/verify")
    def verify_page():
        # Doğrulama: dosyanın hash'i tarayıcıda hesaplanır, buraya sadece hash sorulur
        return send_from_directory(app.static_folder, "verify.html")

    def work_json(match):
        """Bir eşleşmeyi eserin adımları, mührü ve blok bilgisiyle birlikte JSON'a çevirir."""
        work = blockchain.get_work(match["work_id"])
        bounds = anchor_bounds(blockchain.chain, verified)
        # Her kaydın bloğu için: onu kapsayan en erken bağımsız zaman (yoksa None)
        blocks = {tx: {**b, "anchor": bounds.get(b["index"])} for tx, b in work["blocks"].items()}
        seal = work["seal"]
        return {
            **match,
            "creator_pubkey": work["creator_pubkey"],
            "creator_address": address_from_public_key(work["creator_pubkey"]),
            "steps": [{**s.to_dict(), "block": blocks[s.tx_id]} for s in work["steps"]],
            "seal": {**seal.to_dict(), "block": blocks[seal.tx_id]} if seal else None,
            # Adımlar üretim sırasında mı zincire girdi, sonradan toplu mu? (hüküm değil, bilgi)
            "recording": recording_for_work(work["steps"], work["blocks"], bounds),
        }

    @app.get("/lookup/<file_hash>")
    def lookup(file_hash):
        """Bir dosya hash'inin geçtiği eserler ve zaman çizelgeleri (zincire giriş sırasıyla)."""
        file_hash = file_hash.lower()
        with lock:
            results = [work_json(m) for m in blockchain.find_by_hash(file_hash)]
        return jsonify({"hash": file_hash, "results": results})

    @app.get("/anchors")
    def get_anchors():
        """Zincirdeki blokların dış zaman damgası makbuzları (ham). Doğrulayan kendisi doğrulamalı."""
        with lock:
            in_chain = {b.hash for b in blockchain.chain}
            return jsonify({h: rec for h, rec in anchors.items() if h in in_chain})

    @app.get("/proof/<work_id>")
    def get_proof(work_id):
        """Taşınabilir kanıt: eserin bloklarının tam metni ve makbuzları (kanit.py).
        complete=False: bazı kayıtların bloğu henüz zaman damgası almadı (sonra yeniden istenebilir)."""
        with lock:
            built = build_proof(blockchain, work_id, {h: anchors[h] for h in verified})
        if built is None:
            return jsonify({"error": "eser zincirde yok"}), 404
        proof, complete = built
        return jsonify({"proof": proof, "complete": complete, "timestamping": bool(tsa_url)})

    @app.get("/work/<work_id>")
    def get_work(work_id):
        """Bir eserin zincirdeki adımları ve mührü (süreç paketini doğrulamak için)."""
        with lock:
            if blockchain.get_work(work_id) is None:
                return jsonify({"error": "eser zincirde yok"}), 404
            return jsonify(work_json({"work_id": work_id, "role": "work"}))

    @app.post("/phash")
    def compute_phash():
        """Gövdedeki görüntünün algısal hash'i. Görüntü saklanmaz, sadece hesaplanır."""
        try:
            return jsonify({"phash": phash_hex(request.get_data())})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    @app.get("/lookup_phash/<phash>")
    def lookup_phash(phash):
        """Algısal hash'e göre benzer (mühürlü) eserler, en yakından uzağa."""
        phash = phash.lower()
        try:
            int(phash, 16)
        except ValueError:
            return jsonify({"error": "geçersiz pHash"}), 400
        with lock:
            results = [{**work_json(m), "similarity": similarity(m["distance"])}
                       for m in blockchain.find_by_phash(phash)]
        return jsonify({"phash": phash, "max_distance": MAX_DISTANCE, "results": results})

    @app.post("/fingerprint")
    def fingerprint():
        """Mühür için görüntünün pHash'i ve (model varsa) SSCD gömmesi. Görüntü saklanmaz."""
        data = request.get_data()
        try:
            phash = phash_hex(data)
            vector = embedding.encode(embedding.embed(data)) if embedding.available() else ""
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        return jsonify({"phash": phash, "embedding": vector})

    @app.post("/lookup_similar")
    def lookup_similar():
        """Gövdedeki görüntüye görsel olarak benzeyen eserler: pHash ve (varsa) SSCD.
        Görüntünün 8 yönü (4 dönüş x ayna) denenir. Görüntü saklanmaz."""
        data = request.get_data()
        try:
            variants = phash_variants(data)
            # Model hesabı kilit DIŞINDA: diğer istekleri bekletmesin
            vectors = embedding.embed_variants(data) if embedding.available() else None
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        with lock:
            results = []
            for m in blockchain.find_similar(variants, vectors):
                if "distance" in m:
                    m = {**m, "similarity": similarity(m["distance"])}
                results.append(work_json(m))
        return jsonify({"phash": variants[0][1], "max_distance": MAX_DISTANCE,
                        "nn": vectors is not None, "min_nn_similarity": embedding.MIN_SIMILARITY,
                        "results": results})

    @app.get("/peers")
    def get_peers():
        return jsonify({"peers": sorted(peers)})

    @app.get("/chain")
    def get_chain():
        with lock:
            chain = blockchain.to_list()
        return jsonify({"length": len(chain), "difficulty": blockchain.difficulty, "chain": chain})

    @app.get("/transactions/pending")
    def get_pending():
        with lock:
            return jsonify([tx.to_dict() for tx in blockchain.pending_transactions])

    @app.post("/transactions")
    def new_transaction():
        # Üretici kaydı (step / seal) KENDİ imzalayıp gönderir; özel anahtar düğüme hiç gelmez.
        try:
            tx = tx_from_dict(request.get_json(force=True))
        except Exception:
            return jsonify({"error": "bozuk ya da tanınmayan kayıt"}), 400
        with lock:
            accepted = blockchain.add_transaction(tx)
        if not accepted:
            # Geçersiz ya da zaten bildiğimiz işlem. Tekrar yaymıyoruz: bu sayede
            # A->B->A->B... şeklinde sonsuz yayılma döngüsü olmuyor.
            return jsonify({"error": "kayıt reddedildi"}), 400
        broadcast("/transactions", tx.to_dict())
        return jsonify({"tx_id": tx.tx_id}), 201

    @app.post("/mine")
    def mine():
        # Bekleyen kayıtları bloğa koy ve kaz (madenci ödülü yok)
        with lock:
            block = mine_block(blockchain)
            persist()
        wake.set()  # yeni uç: arka planda dış zaman damgası al
        # Yeni bloğu duyur: peer'lar zincirimizi çekip en uzun zincir kuralını uygular
        broadcast("/resolve")
        return jsonify(block.to_dict()), 201

    @app.post("/peers")
    def add_peers():
        data = request.get_json(silent=True) or {}
        new_peers = [p.rstrip("/") for p in data.get("peers", [])]
        with lock:
            peers.update(new_peers)
            result = sorted(peers)
        if data.get("mutual"):
            # Karşı tarafa "sen de beni ekle" de (kilit dışında, mutual olmadan -> döngü yok)
            me = request.host_url.rstrip("/")
            for p in new_peers:
                try:
                    requests.post(f"{p}/peers", json={"peers": [me]}, timeout=TIMEOUT)
                except requests.RequestException:
                    pass
        return jsonify({"peers": result}), 201

    @app.post("/resolve")
    def resolve():
        """Konsensüs: peer'ların zincirlerini çek, en uzun geçerli olanı benimse."""
        candidates = []
        for peer in list(peers):  # ağ çağrıları kilit dışında
            try:
                r = requests.get(f"{peer}/chain", timeout=TIMEOUT)
                candidates.append(r.json()["chain"])
            except (requests.RequestException, ValueError, KeyError):
                continue
        replaced = False
        with lock:
            # En uzundan başla; geçersizse bir sonrakini dene
            for chain in sorted(candidates, key=len, reverse=True):
                if blockchain.replace_chain(chain):
                    replaced = True
                    persist()
                    break
            length = len(blockchain.chain)
        if replaced:
            wake.set()  # yeni uç: arka planda dış zaman damgası al
        return jsonify({"replaced": replaced, "length": length})

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--difficulty", type=int, default=4)
    parser.add_argument("--data", help="zincir kayıt dosyası (varsayılan: data/zincir_<port>.json)")
    parser.add_argument("--memory", action="store_true", help="diske kaydetme, zincir sadece bellekte")
    parser.add_argument("--tsa", default=DIGICERT_TSA, help=f"RFC 3161 zaman damgası otoritesi (varsayılan {DIGICERT_TSA})")
    parser.add_argument("--no-timestamp", action="store_true", help="dış zaman damgası alma (internetsiz demo)")
    args = parser.parse_args()
    data_file = None if args.memory else Path(
        args.data or Path(__file__).parent / "data" / f"zincir_{args.port}.json")
    try:
        app = create_app(args.difficulty, data_file, None if args.no_timestamp else args.tsa)
    except ChainFileError as e:
        sys.exit(f"HATA: {e}")
    if data_file:
        print(f"Zincir dosyası: {data_file} ({len(app.blockchain.chain)} blok yüklendi)")
    else:
        print("Zincir sadece bellekte (--memory): düğüm kapanınca kayıtlar silinir.")
    print(f"Dış zaman damgası: {'kapalı (--no-timestamp)' if args.no_timestamp else args.tsa} "
          f"({len(app.verified_anchors)} doğrulanmış makbuz yüklendi)")
    app.run(host="127.0.0.1", port=args.port, threaded=True)
