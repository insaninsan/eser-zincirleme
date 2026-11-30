import threading

import requests
from werkzeug.serving import make_server

from block import Block
from node import create_app
from transaction import Transaction


def unmined_block(bc, miner="miner", extra_txs=()):
    """Coinbase'i doğru, ama henüz kazılmamış (PoW'suz) bir sonraki blok."""
    txs = [Transaction.coinbase(miner).to_dict()] + [t.to_dict() for t in extra_txs]
    block = Block(bc.last_block.index + 1, txs, bc.last_block.hash)
    # Tesadüfen PoW şartını sağlıyorsa bozalım
    while bc.has_valid_pow(block):
        block.nonce += 1
        block.hash = block.compute_hash()
    return block


class RunningNode:
    def __init__(self, difficulty=2, data_file=None):
        self.app = create_app(difficulty, data_file)
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True)  # 0 = boş port
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def get(self, path):
        return requests.get(self.url + path, timeout=10)

    def post(self, path, json=None):
        return requests.post(self.url + path, json=json, timeout=10)

    def post_raw(self, path, data):
        return requests.post(self.url + path, data=data, timeout=10)

    def chain(self):
        return self.get("/chain").json()["chain"]

    def balance(self, address):
        return self.get(f"/balance/{address}").json()["balance"]

    def mine(self, address="miner"):
        r = self.post("/mine", {"miner_address": address})
        assert r.status_code == 201
        return r.json()

    def stop(self):
        self.server.shutdown()
