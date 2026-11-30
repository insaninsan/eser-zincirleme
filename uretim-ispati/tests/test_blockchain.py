from block import Block
from blockchain import Blockchain
from miner import mine_block


def make_chain():
    # Testler hızlı olsun diye düşük zorluk
    bc = Blockchain(difficulty=2)
    mine_block(bc, "miner-a")
    mine_block(bc, "miner-b")
    return bc


def test_genesis_block():
    bc = Blockchain()
    assert len(bc.chain) == 1
    assert bc.chain[0].index == 0
    assert bc.chain[0].previous_hash == "0" * 64


def test_genesis_is_same_on_every_node():
    assert Blockchain().chain[0].hash == Blockchain().chain[0].hash


def test_hash_is_deterministic_and_sensitive():
    b1 = Block(1, [{"a": 1}], "abc", timestamp=123)
    b2 = Block(1, [{"a": 1}], "abc", timestamp=123)
    b3 = Block(1, [{"a": 2}], "abc", timestamp=123)
    assert b1.hash == b2.hash
    assert b1.hash != b3.hash


def test_blocks_are_linked():
    bc = make_chain()
    assert bc.chain[1].previous_hash == bc.chain[0].hash
    assert bc.chain[2].previous_hash == bc.chain[1].hash


def test_valid_chain():
    assert make_chain().is_valid()


def test_tampering_with_data_invalidates_chain():
    # "Bitti" kriteri: blok verisi değişince doğrulama başarısız olmalı
    bc = make_chain()
    bc.chain[1].transactions[0]["recipient"] = "attacker"
    assert not bc.is_valid()


def test_tampering_and_rehashing_still_breaks_link():
    # Saldırgan hash'i de yeniden hesaplasa, sonraki bloğun previous_hash'i tutmaz
    bc = make_chain()
    bc.chain[1].transactions[0]["recipient"] = "attacker"
    bc.chain[1].hash = bc.chain[1].compute_hash()
    assert not bc.is_valid()


def test_tampering_last_block_detected():
    bc = make_chain()
    bc.chain[-1].transactions[0]["recipient"] = "attacker"
    assert not bc.is_valid()
