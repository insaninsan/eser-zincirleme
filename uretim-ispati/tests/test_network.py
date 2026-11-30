"""Gerçek HTTP sunucularıyla (farklı portlarda thread'ler) ağ testleri."""
import pytest
import requests

from helpers import RunningNode, chained_steps
from wallet import Wallet

DIFF = 2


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
    a.mine()
    a.mine()
    b.mine()
    orphan = hashes(b)[1]
    assert hashes(a)[1] != orphan  # gerçekten çatallanmışlar
    connect(a, b)
    assert b.post("/resolve").json()["replaced"] is True
    assert a.post("/resolve").json()["replaced"] is False
    assert hashes(a) == hashes(b)
    # b'nin kazdığı blok "yetim" kaldı: artık hiçbir zincirde yok
    assert orphan not in hashes(b)


def test_record_flow_across_nodes(nodes):
    a, b, c = nodes
    connect(a, b)
    connect(b, c)
    s1, s2 = chained_steps(Wallet(), "w1", 2)  # istemci tarafında imzalandı
    assert a.post("/transactions", s1.to_dict()).status_code == 201
    assert a.post("/transactions", s2.to_dict()).status_code == 201
    # Kayıtlar a -> b -> c yayıldı (bloğa girmemiş 1. adımın arkasına 2. adım da kabul edildi)
    assert [t["step_no"] for t in c.get("/transactions/pending").json()] == [1, 2]

    c.mine()  # kayıtları c bloğa koyuyor
    a.post("/resolve")
    for n in nodes:
        assert [s["step_no"] for s in n.get("/work/w1").json()["steps"]] == [1, 2]
        assert n.get("/transactions/pending").json() == []
    assert hashes(a) == hashes(b) == hashes(c)


def test_node_rejects_invalid_record(nodes):
    a, b, _ = nodes
    connect(a, b)
    alice, mallory = Wallet(), Wallet()
    s1, s2 = chained_steps(alice, "w1", 2)
    data = s1.to_dict()
    data["snapshot_hash"] = "0" * 64  # imzadan sonra değiştirildi
    assert a.post("/transactions", data).status_code == 400
    assert a.post("/transactions", {"garbage": True}).status_code == 400
    # Ara projeden kalan para transferi artık tanınmıyor
    transfer = {"sender": alice.address, "recipient": mallory.address, "amount": 1,
                "timestamp": 1.0, "public_key": alice.public_key_hex, "signature": "00", "message": ""}
    assert a.post("/transactions", transfer).status_code == 400
    # Öncesi olmayan 2. adım: zincir kuralı reddediyor
    assert a.post("/transactions", s2.to_dict()).status_code == 400
    assert b.get("/transactions/pending").json() == []


def test_honest_node_rejects_longer_tampered_chain_from_peer(nodes):
    honest, evil, _ = nodes
    honest.mine()
    (step,) = chained_steps(Wallet(), "w1", 1)
    evil.post("/transactions", step.to_dict())
    for _ in range(3):
        evil.mine()
    # Kötü niyetli düğüm zincirini kurcalıyor (PoW'u yeniden yapmadan)
    evil.app.blockchain.chain[1].transactions[0]["snapshot_hash"] = "0" * 64
    honest.post("/peers", {"peers": [evil.url]})
    r = honest.post("/resolve").json()
    assert r["replaced"] is False and r["length"] == 2


def test_dead_peer_does_not_break_node(nodes):
    a, b, _ = nodes
    a.post("/peers", {"peers": ["http://127.0.0.1:1"]})  # kimse dinlemiyor
    connect(a, b)
    a.mine()
    assert a.post("/resolve").status_code == 200
    assert len(b.chain()) == 2


def test_web_ui_is_served(nodes):
    a, _, _ = nodes
    # Kök adres: Üretim İspatı giriş sayfası (tuval ve doğrulamaya bağlantılar)
    r = a.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["Content-Type"]
    assert "Üretim İspatı" in r.text and 'href="/canvas"' in r.text and 'href="/verify"' in r.text
    assert "mini-chain" not in r.text
    # Ara projeden kalan teknik düğüm ekranı /dugum'da
    r = a.get("/dugum")
    assert r.status_code == 200 and "Düğüm" in r.text and "Blok kaz" in r.text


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
