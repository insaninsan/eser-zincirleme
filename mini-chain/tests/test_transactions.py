import pytest

from blockchain import Blockchain
from helpers import unmined_block
from miner import mine_block, proof_of_work
from transaction import MINING_REWARD, Transaction
from wallet import Wallet, address_from_public_key

DIFF = 2


@pytest.fixture
def setup():
    """Alice bir blok kazmış ve MINING_REWARD (50) coin'e sahip."""
    bc = Blockchain(difficulty=DIFF)
    alice, bob, carol = Wallet(), Wallet(), Wallet()
    mine_block(bc, alice.address)
    return bc, alice, bob, carol


def signed(wallet, recipient, amount):
    tx = Transaction(wallet.address, recipient, amount)
    tx.sign(wallet)
    return tx


def mined_block_with(bc, txs, miner="miner"):
    """add_transaction'ı ATLAYIP işlemleri doğrudan bloğa koyan (kötü niyetli) madenci."""
    return proof_of_work(unmined_block(bc, miner, txs), bc.difficulty)


# ---------- Cüzdan & imza ----------

def test_wallet_address_derived_from_public_key():
    w = Wallet()
    assert w.address == address_from_public_key(w.public_key_hex)
    assert len(w.address) == 40
    assert Wallet().address != w.address


def test_signed_transaction_is_valid():
    alice, bob = Wallet(), Wallet()
    assert signed(alice, bob.address, 10).is_valid()


def test_tampered_amount_breaks_signature():
    alice, bob = Wallet(), Wallet()
    tx = signed(alice, bob.address, 10)
    tx.amount = 40
    assert not tx.is_valid()


def test_tampered_recipient_breaks_signature():
    alice, bob, mallory = Wallet(), Wallet(), Wallet()
    tx = signed(alice, bob.address, 10)
    tx.recipient = mallory.address
    assert not tx.is_valid()


def test_cannot_spend_from_someone_elses_address_with_own_key():
    # Mallory, gönderen olarak Alice'i yazıp kendi anahtarıyla imzalıyor
    alice, mallory = Wallet(), Wallet()
    tx = Transaction(alice.address, mallory.address, 10)
    tx.public_key = mallory.public_key_hex
    tx.signature = mallory.sign(tx.tx_id)
    assert not tx.is_valid()  # açık anahtar Alice'in adresine ait değil


def test_cannot_forge_signature_with_victims_public_key():
    # Mallory, Alice'in açık anahtarını koyuyor ama kendi özel anahtarıyla imzalıyor
    alice, mallory = Wallet(), Wallet()
    tx = Transaction(alice.address, mallory.address, 10)
    tx.public_key = alice.public_key_hex
    tx.signature = mallory.sign(tx.tx_id)
    assert not tx.is_valid()


def test_non_positive_amount_invalid():
    alice, bob = Wallet(), Wallet()
    assert not signed(alice, bob.address, 0).is_valid()
    assert not signed(alice, bob.address, -100).is_valid()  # "Bob'dan 100 çek" hilesi


def test_transaction_roundtrip_dict():
    alice, bob = Wallet(), Wallet()
    tx = signed(alice, bob.address, 10)
    tx2 = Transaction.from_dict(tx.to_dict())
    assert tx2.tx_id == tx.tx_id and tx2.is_valid()


# ---------- Coinbase & bakiye ----------

def test_coinbase_gives_mining_reward(setup):
    bc, alice, bob, _ = setup
    assert bc.get_balance(alice.address) == MINING_REWARD
    assert bc.get_balance(bob.address) == 0


def test_balance_after_transfer(setup):
    bc, alice, bob, carol = setup
    assert bc.add_transaction(signed(alice, bob.address, 20))
    mine_block(bc, carol.address)
    assert bc.get_balance(alice.address) == 30
    assert bc.get_balance(bob.address) == 20
    assert bc.get_balance(carol.address) == MINING_REWARD
    assert bc.pending_transactions == []
    assert bc.is_valid()


def test_block_with_inflated_coinbase_rejected(setup):
    bc, *_ = setup
    block = unmined_block(bc)
    block.transactions[0]["amount"] = 1000
    proof_of_work(block, DIFF)
    assert bc.add_block(block) is False


def test_block_without_coinbase_rejected(setup):
    bc, alice, bob, _ = setup
    block = mined_block_with(bc, [signed(alice, bob.address, 5)])
    block.transactions.pop(0)  # coinbase'i çıkar
    proof_of_work(block, DIFF)
    assert bc.add_block(block) is False


def test_block_with_two_coinbases_rejected(setup):
    bc, *_ = setup
    block = unmined_block(bc, extra_txs=[Transaction.coinbase("greedy")])
    proof_of_work(block, DIFF)
    assert bc.add_block(block) is False


def test_cannot_send_coinbase_via_add_transaction(setup):
    bc, *_ = setup
    assert bc.add_transaction(Transaction.coinbase("free-money")) is False


# ---------- "Bitti" kriterleri ----------

def test_invalid_signature_rejected_by_pool_and_block(setup):
    bc, alice, bob, _ = setup
    tx = signed(alice, bob.address, 10)
    tx.amount = 45  # imzadan sonra değiştirildi
    assert bc.add_transaction(tx) is False
    assert bc.add_block(mined_block_with(bc, [tx])) is False


def test_insufficient_balance_rejected_by_pool_and_block(setup):
    bc, alice, bob, _ = setup
    tx = signed(bob, alice.address, 1)  # Bob'un hiç parası yok
    assert bc.add_transaction(tx) is False
    assert bc.add_block(mined_block_with(bc, [tx])) is False
    tx2 = signed(alice, bob.address, MINING_REWARD + 1)
    assert bc.add_transaction(tx2) is False


def test_double_spend_in_pool_rejected(setup):
    # Alice'in 50'si var: 30 Bob'a, sonra 30 Carol'a -> ikincisi reddedilmeli
    bc, alice, bob, carol = setup
    assert bc.add_transaction(signed(alice, bob.address, 30)) is True
    assert bc.add_transaction(signed(alice, carol.address, 30)) is False


def test_double_spend_in_same_block_rejected(setup):
    # Kötü niyetli madenci ikisini aynı bloğa koyuyor
    bc, alice, bob, carol = setup
    block = mined_block_with(bc, [signed(alice, bob.address, 30), signed(alice, carol.address, 30)])
    assert bc.add_block(block) is False


def test_double_spend_across_blocks_rejected(setup):
    bc, alice, bob, carol = setup
    assert bc.add_transaction(signed(alice, bob.address, 50))
    mine_block(bc, "miner")
    assert bc.add_transaction(signed(alice, carol.address, 50)) is False
    assert bc.add_block(mined_block_with(bc, [signed(alice, carol.address, 50)])) is False


def test_replayed_transaction_rejected(setup):
    # Bob, Alice'in kendisine attığı imzalı işlemi tekrar yayınlıyor
    bc, alice, bob, _ = setup
    tx = signed(alice, bob.address, 10)
    assert bc.add_transaction(tx)
    mine_block(bc, "miner")
    replay = Transaction.from_dict(tx.to_dict())
    assert bc.add_transaction(replay) is False
    assert bc.add_block(mined_block_with(bc, [replay])) is False
    assert bc.get_balance(bob.address) == 10


def test_same_tx_twice_in_pool_rejected(setup):
    bc, alice, bob, _ = setup
    tx = signed(alice, bob.address, 10)
    assert bc.add_transaction(tx)
    assert bc.add_transaction(Transaction.from_dict(tx.to_dict())) is False


def test_tampered_tx_inside_chain_invalidates_chain(setup):
    bc, alice, bob, _ = setup
    bc.add_transaction(signed(alice, bob.address, 10))
    mine_block(bc, "miner")
    assert bc.is_valid()
    bc.chain[2].transactions[1]["amount"] = 50
    proof_of_work(bc.chain[2], DIFF)  # PoW'u da yeniden yapsa, imza tutmaz
    assert not bc.is_valid()


def test_control_valid_tx_via_direct_block_accepted(setup):
    # Kontrol grubu: mined_block_with geçerli işlemle kabul ediliyor -> yukarıdaki
    # redlerin sebebi gerçekten işlem kuralları, yardımcı fonksiyon değil
    bc, alice, bob, _ = setup
    assert bc.add_block(mined_block_with(bc, [signed(alice, bob.address, 10)])) is True
    assert bc.get_balance(bob.address) == 10
