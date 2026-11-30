from blockchain import Blockchain
from helpers import chained_steps
from miner import mine_block
from wallet import Wallet

DIFF = 2


def chain_with(n_blocks, work_id=None):
    """n bloklu zincir. work_id verilirse her blokta o eserin bir adımı olur."""
    bc = Blockchain(DIFF)
    steps = chained_steps(Wallet(), work_id, n_blocks) if work_id else []
    for i in range(n_blocks):
        if steps:
            assert bc.add_transaction(steps[i])
        mine_block(bc)
    return bc


def test_block_dict_roundtrip_keeps_hash():
    bc = chain_with(1)
    other = Blockchain(DIFF)
    assert other.replace_chain(bc.to_list())
    assert other.last_block.hash == bc.last_block.hash


def test_longer_valid_chain_replaces():
    mine, longer = chain_with(1, "a"), chain_with(3, "b")
    assert mine.replace_chain(longer.to_list()) is True
    assert len(mine.chain) == 4
    assert mine.get_work("a") is None and len(mine.get_work("b")["steps"]) == 3


def test_shorter_or_equal_chain_does_not_replace():
    mine = chain_with(2, "a")
    assert mine.replace_chain(chain_with(1, "b").to_list()) is False
    assert mine.replace_chain(chain_with(2, "b").to_list()) is False  # eşitlikte kendi zincirimiz kalır
    assert len(mine.get_work("a")["steps"]) == 2 and mine.get_work("b") is None


def test_longer_but_tampered_chain_rejected():
    mine, attacker = chain_with(1, "a"), chain_with(3, "b")
    data = attacker.to_list()
    data[1]["transactions"][0]["snapshot_hash"] = "0" * 64  # başka bir görüntüymüş gibi
    assert mine.replace_chain(data) is False
    assert len(mine.chain) == 2


def test_longer_chain_without_pow_rejected():
    mine = chain_with(1, "a")
    lazy = Blockchain(difficulty=0)  # zorluk 0: hiç iş yapılmamış zincir
    for _ in range(5):
        mine_block(lazy)
    # Kazara PoW'u sağlayan blok olmasın diye kontrol: en az biri şartı sağlamamalı
    assert not all(b.hash.startswith("0" * DIFF) for b in lazy.chain[1:])
    assert mine.replace_chain(lazy.to_list()) is False


def test_malformed_chain_rejected_without_crash():
    mine = chain_with(1)
    assert mine.replace_chain([{"foo": 1}, {"bar": 2}, {}]) is False
    assert mine.replace_chain([None, None, None]) is False


def test_pending_tx_dropped_if_included_in_new_chain():
    a = Blockchain(DIFF)
    mine_block(a)
    b = Blockchain(DIFF)
    b.replace_chain(a.to_list())

    step = chained_steps(Wallet(), "w1", 1)[0]
    assert a.add_transaction(step) and b.add_transaction(step)
    mine_block(a)  # a kaydı bloğa koydu
    assert b.replace_chain(a.to_list())
    assert b.pending_transactions == []  # artık zincirde; bekleyende kalmamalı
    assert len(b.get_work("w1")["steps"]) == 1


def test_pending_tx_kept_if_still_valid_after_replace():
    a = Blockchain(DIFF)
    mine_block(a)
    b = Blockchain(DIFF)
    b.replace_chain(a.to_list())
    step = chained_steps(Wallet(), "w1", 1)[0]
    assert b.add_transaction(step)
    mine_block(a)  # a kaydı bilmiyor, boş blok kazdı
    assert b.replace_chain(a.to_list())
    assert [t.tx_id for t in b.pending_transactions] == [step.tx_id]
