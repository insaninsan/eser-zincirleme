"""Gerçek HTTP sunucularıyla (farklı portlarda thread'ler) ağ testleri."""
import threading

import pytest
import requests
from werkzeug.serving import make_server

from node import create_app
from transaction import Transaction
from wallet import Wallet

DIFF = 2


class RunningNode:
    def __init__(self):
        self.app = create_app(DIFF)
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True)  # 0 = boş port
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def get(self, path):
        return requests.get(self.url + path, timeout=10)

    def post(self, path, json=None):
        return requests.post(self.url + path, json=json, timeout=10)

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


@pytest.fixture
def nodes():
    started = [RunningNode() for _ in range(3)]
    yield started
    for n in started:
        n.stop()


def connect(a, b):
    a.post("/peers", {"peers": [b.url]})
    b.post("/peers", {"peers": [a.url]})


def hashes(node):
    return [b["hash"] for b in node.chain()]


def test_mined_block_propagates_to_peer(nodes):
    a, b, _ = nodes
    connect(a, b)
    a.mine()
    a.mine()
    assert len(b.chain()) == 3
    assert hashes(a) == hashes(b)


def test_lagging_node_catches_up(nodes):
    # "Bitti" kriteri: geride kalan düğüm zinciri yakalıyor
    a, b, c = nodes
    connect(a, b)
    for _ in range(4):
        a.mine()
    b.mine()
    assert len(c.chain()) == 1  # c hiçbir şeyden haberdar değil
    connect(c, a)
    r = c.post("/resolve").json()
    assert r["replaced"] is True and r["length"] == 6
    assert hashes(a) == hashes(b) == hashes(c)


def test_resolve_with_nothing_newer_keeps_chain(nodes):
    a, b, _ = nodes
    connect(a, b)
    a.mine()
    r = b.post("/resolve").json()
    assert r["replaced"] is False and r["length"] == 2


def test_fork_resolved_by_longest_chain(nodes):
    # a ve b birbirinden habersiz kazıyor -> çatal. Bağlanınca uzun olan kazanır.
    a, b, _ = nodes
    a.mine("alice")
    a.mine("alice")
    b.mine("bob")
    assert hashes(a)[1] != hashes(b)[1]  # gerçekten çatallanmışlar
    connect(a, b)
    assert b.post("/resolve").json()["replaced"] is True
    assert a.post("/resolve").json()["replaced"] is False
    assert hashes(a) == hashes(b)
    # b'nin kazdığı blok "yetim" kaldı: ödülü artık hiçbir zincirde yok
    assert b.balance("bob") == 0 and b.balance("alice") == 100


def test_transaction_flow_across_nodes(nodes):
    a, b, c = nodes
    connect(a, b)
    connect(b, c)
    alice, bob = Wallet(), Wallet()
    a.mine(alice.address)  # a -> b'ye yayıldı; c, b'den resolve ile alır
    c.post("/resolve")
    assert c.balance(alice.address) == 50

    tx = Transaction(alice.address, bob.address, 20)
    tx.sign(alice)  # istemci tarafında imzalandı
    assert a.post("/transactions", tx.to_dict()).status_code == 201
    # İşlem a -> b -> c yayıldı
    assert [t["sender"] for t in c.get("/transactions/pending").json()] == [alice.address]

    c.mine("carol")  # işlemi c bloğa koyuyor
    a.post("/resolve")
    for n in nodes:
        assert n.balance(bob.address) == 20
        assert n.balance(alice.address) == 30
        assert n.get("/transactions/pending").json() == []
    assert hashes(a) == hashes(b) == hashes(c)


def test_node_rejects_invalid_transaction(nodes):
    a, b, _ = nodes
    connect(a, b)
    alice, bob = Wallet(), Wallet()
    a.mine(alice.address)
    tx = Transaction(alice.address, bob.address, 20)
    tx.sign(alice)
    data = tx.to_dict()
    data["amount"] = 50  # imzadan sonra değiştirildi
    assert a.post("/transactions", data).status_code == 400
    assert a.post("/transactions", {"garbage": True}).status_code == 400
    # Yetersiz bakiye
    tx2 = Transaction(bob.address, alice.address, 1)
    tx2.sign(bob)
    assert a.post("/transactions", tx2.to_dict()).status_code == 400
    assert b.get("/transactions/pending").json() == []


def test_honest_node_rejects_longer_tampered_chain_from_peer(nodes):
    honest, evil, _ = nodes
    honest.mine("alice")
    for _ in range(3):
        evil.mine("eve")
    # Kötü niyetli düğüm zincirini kurcalıyor (PoW'u yeniden yapmadan)
    evil.app.blockchain.chain[1].transactions[0]["amount"] = 1_000_000
    honest.post("/peers", {"peers": [evil.url]})
    r = honest.post("/resolve").json()
    assert r["replaced"] is False and r["length"] == 2
    assert honest.balance("alice") == 50


def test_dead_peer_does_not_break_node(nodes):
    a, b, _ = nodes
    a.post("/peers", {"peers": ["http://127.0.0.1:1"]})  # kimse dinlemiyor
    connect(a, b)
    a.mine()
    assert a.post("/resolve").status_code == 200
    assert len(b.chain()) == 2


def test_web_ui_is_served(nodes):
    a, _, _ = nodes
    r = a.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["Content-Type"]
    assert "mini-chain" in r.text


def test_chain_reports_difficulty(nodes):
    a, _, _ = nodes
    assert a.get("/chain").json()["difficulty"] == DIFF


def test_mutual_peer_adds_both_sides(nodes):
    a, b, _ = nodes
    a.post("/peers", {"peers": [b.url], "mutual": True})
    assert a.get("/peers").json()["peers"] == [b.url]
    # b, a'yı kendi gördüğü adresle (127.0.0.1:port) eklemiş olmalı
    assert b.get("/peers").json()["peers"] == [a.url]
    # ve bu sayede b'de kazılan blok a'ya ulaşır
    b.mine()
    assert len(a.chain()) == 2
