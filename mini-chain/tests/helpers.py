from block import Block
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
