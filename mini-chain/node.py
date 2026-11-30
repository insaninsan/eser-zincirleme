"""Bir blockchain düğümü (HTTP API). Çalıştır: python node.py --port 5001"""
import argparse
import threading

import requests
from flask import Flask, jsonify, request, send_from_directory

from blockchain import Blockchain
from miner import mine_block
from transaction import Transaction

TIMEOUT = 5  # saniye; cevap vermeyen peer düğümü kilitlemesin


def create_app(difficulty=4):
    app = Flask(__name__, static_folder="static")
    blockchain = Blockchain(difficulty)
    peers = set()  # "http://127.0.0.1:5002" gibi
    lock = threading.Lock()  # zincir/peer durumunu değiştiren işlemler için

    # Testlerden erişebilmek için
    app.blockchain = blockchain
    app.peers = peers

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
        # Web arayüzü: tek sayfa, aynı düğümün API'sini kullanır
        return send_from_directory(app.static_folder, "index.html")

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
            tx = Transaction.from_dict(request.get_json(force=True))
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
                    break
            length = len(blockchain.chain)
        return jsonify({"replaced": replaced, "length": length})

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--difficulty", type=int, default=4)
    args = parser.parse_args()
    create_app(args.difficulty).run(host="127.0.0.1", port=args.port, threaded=True)
