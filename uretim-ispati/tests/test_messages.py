import json

import pytest

from blockchain import Blockchain
from miner import mine_block
from transaction import MAX_MESSAGE_LENGTH, Transaction
from wallet import Wallet

DIFF = 2


def signed(wallet, recipient, amount, message=""):
    tx = Transaction(wallet.address, recipient, amount, message=message)
    tx.sign(wallet)
    return tx


@pytest.fixture
def setup():
    bc = Blockchain(difficulty=DIFF)
    alice, bob = Wallet(), Wallet()
    mine_block(bc, alice.address)
    return bc, alice, bob


def test_message_with_payment_is_valid():
    alice, bob = Wallet(), Wallet()
    assert signed(alice, bob.address, 5, "kira").is_valid()


def test_message_only_with_zero_amount_is_valid():
    alice, bob = Wallet(), Wallet()
    assert signed(alice, bob.address, 0, "merhaba").is_valid()


def test_zero_amount_without_message_is_invalid():
    alice, bob = Wallet(), Wallet()
    assert not signed(alice, bob.address, 0).is_valid()


def test_tampered_message_breaks_signature():
    # Mesaj imzaya dahil: yoldaki bir düğüm değiştiremez
    alice, bob = Wallet(), Wallet()
    tx = signed(alice, bob.address, 5, "5 coin kira")
    tx.message = "borcum yok"
    assert not tx.is_valid()


def test_message_length_limit():
    alice, bob = Wallet(), Wallet()
    assert signed(alice, bob.address, 0, "x" * MAX_MESSAGE_LENGTH).is_valid()
    assert not signed(alice, bob.address, 0, "x" * (MAX_MESSAGE_LENGTH + 1)).is_valid()


def test_non_string_message_invalid():
    alice, bob = Wallet(), Wallet()
    tx = Transaction(alice.address, bob.address, 5)
    tx.message = {"image": "..."}
    tx.public_key = alice.public_key_hex
    tx.signature = alice.sign(tx.tx_id)
    assert not tx.is_valid()


def test_unicode_message_roundtrip():
    # Türkçe karakter + emoji: JSON'a gidip gelince imza hâlâ geçerli olmalı
    alice, bob = Wallet(), Wallet()
    tx = signed(alice, bob.address, 0, "Teşekkürler, ğüşıöç İ 🎉")
    tx2 = Transaction.from_dict(json.loads(json.dumps(tx.to_dict())))
    assert tx2.message == tx.message and tx2.is_valid()


def test_message_survives_in_chain(setup):
    bc, alice, bob = setup
    assert bc.add_transaction(signed(alice, bob.address, 10, "kira ödemesi"))
    assert bc.add_transaction(signed(alice, bob.address, 0, "sadece selam"))
    block = mine_block(bc, "miner")
    assert [t["message"] for t in block.transactions[1:]] == ["kira ödemesi", "sadece selam"]
    assert bc.get_balance(bob.address) == 10
    assert bc.is_valid()


def test_message_only_tx_from_empty_wallet_accepted(setup):
    # 0 coin'lik işlem bakiye gerektirmez -> ücretsiz mesaj (gerçek zincirlerde ücret bunu engeller)
    bc, _, bob = setup
    carol = Wallet()
    assert bc.add_transaction(signed(carol, bob.address, 0, "selam"))


def test_tampered_message_in_chain_invalidates_chain(setup):
    bc, alice, bob = setup
    bc.add_transaction(signed(alice, bob.address, 0, "orijinal"))
    mine_block(bc, "miner")
    bc.chain[2].transactions[1]["message"] = "değiştirildi"
    assert not bc.is_valid()


def test_message_from_empty_wallet_can_be_mined(setup):
    # Hata düzeltmesi: bakiyesi hiç olmamış adresin 0 coin'lik işlemi bloğa girince çökmemeli
    bc, _, bob = setup
    carol = Wallet()
    assert bc.add_transaction(signed(carol, bob.address, 0, "selam"))
    mine_block(bc, "miner")
    assert bc.is_valid()
    assert bc.get_balance(carol.address) == 0
