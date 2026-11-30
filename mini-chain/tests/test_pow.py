from block import Block
from blockchain import Blockchain
from helpers import unmined_block
from miner import mine_block, proof_of_work

DIFF = 3


def test_mined_block_meets_difficulty():
    bc = Blockchain(difficulty=DIFF)
    block = mine_block(bc, "miner")
    assert block.hash.startswith("0" * DIFF)
    assert block.hash == block.compute_hash()
    assert bc.is_valid()


def test_block_without_pow_is_rejected():
    # "Bitti" kriteri: geçerli PoW'u olmayan blok reddedilir
    bc = Blockchain(difficulty=DIFF)
    assert bc.add_block(unmined_block(bc)) is False
    assert len(bc.chain) == 1


def test_same_block_accepted_after_mining():
    # Kontrol grubu: aynı blok kazıldıktan sonra kabul ediliyor -> red sebebi gerçekten PoW
    bc = Blockchain(difficulty=DIFF)
    block = unmined_block(bc)
    proof_of_work(block, DIFF)
    assert bc.add_block(block) is True


def test_fake_hash_is_rejected():
    # Hash alanına '000...' yazıp kandırmaya çalışmak işe yaramaz
    bc = Blockchain(difficulty=DIFF)
    block = unmined_block(bc)
    block.hash = "0" * 64
    assert bc.add_block(block) is False


def test_block_with_wrong_previous_hash_is_rejected():
    bc = Blockchain(difficulty=DIFF)
    block = unmined_block(bc)
    block.previous_hash = "f" * 64
    proof_of_work(block, DIFF)
    assert bc.add_block(block) is False


def test_chain_with_unmined_block_is_invalid():
    # add_block'u atlayıp doğrudan listeye eklense bile is_valid yakalar
    bc = Blockchain(difficulty=DIFF)
    mine_block(bc, "miner")
    bc.chain.append(unmined_block(bc))
    assert not bc.is_valid()


def test_tampered_block_remined_still_breaks_next_link():
    bc = Blockchain(difficulty=DIFF)
    mine_block(bc, "miner")
    mine_block(bc, "miner")
    bc.chain[1].transactions[0]["recipient"] = "attacker"
    proof_of_work(bc.chain[1], DIFF)  # saldırgan bu bloğu yeniden kazdı
    assert not bc.is_valid()


def test_rewriting_whole_tail_makes_chain_valid_again():
    # PoW değiştirmeyi imkânsız değil, PAHALI yapar: sonraki tüm blokları yeniden
    # kazan saldırgan geçerli bir zincir elde eder. (Buna karşı savunma Aşama 4:
    # dürüst ağ daha hızlı uzattığı için en uzun zincir kuralı kazanır.)
    bc = Blockchain(difficulty=DIFF)
    mine_block(bc, "miner")
    mine_block(bc, "miner")
    bc.chain[1].transactions[0]["recipient"] = "attacker"
    proof_of_work(bc.chain[1], DIFF)
    bc.chain[2].previous_hash = bc.chain[1].hash
    proof_of_work(bc.chain[2], DIFF)
    assert bc.is_valid()
