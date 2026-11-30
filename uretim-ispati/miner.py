from block import Block


def proof_of_work(block, difficulty):
    """nonce'u artırarak hash'i '0' * difficulty ile başlayan bir değer bulur."""
    target = "0" * difficulty
    block.nonce = 0
    block.hash = block.compute_hash()
    while not block.hash.startswith(target):
        block.nonce += 1
        block.hash = block.compute_hash()
    return block


def mine_block(blockchain):
    """Bekleyen kayıtlarla (step / seal) yeni blok oluştur, kaz ve zincire ekle.
    Madenci ödülü (coinbase) yok: zincir bir kayıt defteri, para birimi değil.
    Bekleyen kayıt yoksa boş blok kazılır (ağ ve konsensüs testleri bunu kullanır)."""
    block = Block(
        index=blockchain.last_block.index + 1,
        transactions=[tx.to_dict() for tx in blockchain.pending_transactions],
        previous_hash=blockchain.last_block.hash,
    )
    proof_of_work(block, blockchain.difficulty)
    if not blockchain.add_block(block):
        raise ValueError("Kazılan blok zincir tarafından reddedildi")
    return block
