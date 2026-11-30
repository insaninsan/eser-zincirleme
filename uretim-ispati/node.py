"""Bir blockchain düğümü (HTTP API). Çalıştır: python node.py --port 5001"""
import argparse
import sys
import threading
from pathlib import Path

import requests
from flask import Flask, jsonify, request, send_from_directory

import embedding
from blockchain import Blockchain
from miner import mine_block
from perceptual import MAX_DISTANCE, phash_hex, phash_variants, similarity
from proof import tx_from_dict  # transfer, step ya da seal
from storage import ChainFileError, load_chain, save_chain
from wallet import address_from_public_key

TIMEOUT = 5  # saniye; cevap vermeyen peer düğümü kilitlemesin


def create_app(difficulty=4, data_file=None):
    """data_file verilirse zincir oradan yüklenir (baştan doğrulanarak) ve her değişiklikte
    oraya kaydedilir. Verilmezse zincir sadece bellekte tutulur (testler, demo betiği)."""
    app = Flask(__name__, static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # /phash için: 20 MB üstü görüntü kabul edilmez
    blockchain = load_chain(data_file, difficulty) if data_file else Blockchain(difficulty)
    peers = set()  # "http://127.0.0.1:5002" gibi
    lock = threading.Lock()  # zincir/peer durumunu değiştiren işlemler için

    # Testlerden erişebilmek için
    app.blockchain = blockchain
    app.peers = peers
    app.data_file = data_file

    def persist():
        """Zincir değişti: diske yaz (kilit içinde çağrılır). Yazılamazsa düğüm çalışmaya
        devam eder ama uyarı basar; kayıtlar bellekte durur."""
        if not data_file:
            return
        try:
            save_chain(data_file, blockchain)
        except OSError as e:
            print(f"UYARI: zincir {data_file} dosyasına yazılamadı: {e}", file=sys.stderr)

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
        # Ara projeden kalan teknik düğüm ekranı: cüzdan, bakiye, kazma, peer, ham zincir
        return send_from_directory(app.static_folder, "dugum.html")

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
        blocks = work["blocks"]
        seal = work["seal"]
        return {
            **match,
            "creator_pubkey": work["creator_pubkey"],
            "creator_address": address_from_public_key(work["creator_pubkey"]),
            "steps": [{**s.to_dict(), "block": blocks[s.tx_id]} for s in work["steps"]],
            "seal": {**seal.to_dict(), "block": blocks[seal.tx_id]} if seal else None,
        }

    @app.get("/lookup/<file_hash>")
    def lookup(file_hash):
        """Bir dosya hash'inin geçtiği eserler ve zaman çizelgeleri (zincire giriş sırasıyla)."""
        file_hash = file_hash.lower()
        with lock:
            results = [work_json(m) for m in blockchain.find_by_hash(file_hash)]
        return jsonify({"hash": file_hash, "results": results})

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

    @app.get("/balance/<address>")
    def get_balance(address):
        with lock:
            return jsonify({"address": address, "balance": blockchain.get_balance(address)})

    @app.get("/transactions/pending")
    def get_pending():
        with lock:
            return jsonify([tx.to_dict() for tx in blockchain.pending_transactions])

    @app.post("/transactions")
    def new_transaction():
        # İstemci işlemi KENDİ imzalayıp gönderir; özel anahtar düğüme hiç gelmez.
        try:
            tx = tx_from_dict(request.get_json(force=True))
        except Exception:
            return jsonify({"error": "bozuk işlem"}), 400
        with lock:
            accepted = blockchain.add_transaction(tx)
        if not accepted:
            # Geçersiz ya da zaten bildiğimiz işlem. Tekrar yaymıyoruz: bu sayede
            # A->B->A->B... şeklinde sonsuz yayılma döngüsü olmuyor.
            return jsonify({"error": "işlem reddedildi"}), 400
        broadcast("/transactions", tx.to_dict())
        return jsonify({"tx_id": tx.tx_id}), 201

    @app.post("/mine")
    def mine():
        data = request.get_json(silent=True) or {}
        miner_address = data.get("miner_address")
        if not miner_address:
            return jsonify({"error": "miner_address gerekli"}), 400
        with lock:
            block = mine_block(blockchain, miner_address)
            persist()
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
        return jsonify({"replaced": replaced, "length": length})

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--difficulty", type=int, default=4)
    parser.add_argument("--data", help="zincir kayıt dosyası (varsayılan: data/zincir_<port>.json)")
    parser.add_argument("--memory", action="store_true", help="diske kaydetme, zincir sadece bellekte")
    args = parser.parse_args()
    data_file = None if args.memory else Path(
        args.data or Path(__file__).parent / "data" / f"zincir_{args.port}.json")
    try:
        app = create_app(args.difficulty, data_file)
    except ChainFileError as e:
        sys.exit(f"HATA: {e}")
    if data_file:
        print(f"Zincir dosyası: {data_file} ({len(app.blockchain.chain)} blok yüklendi)")
    else:
        print("Zincir sadece bellekte (--memory): düğüm kapanınca kayıtlar silinir.")
    app.run(host="127.0.0.1", port=args.port, threaded=True)
