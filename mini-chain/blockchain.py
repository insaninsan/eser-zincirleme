from block import Block
from transaction import Transaction


class Blockchain:
    def __init__(self, difficulty=4):
        # difficulty: hash'in başında olması gereken '0' (hex) sayısı
        self.difficulty = difficulty
        self.chain = [self.create_genesis_block()]
        self.pending_transactions = []  # henüz bloğa girmemiş, doğrulanmış işlemler

    @staticmethod
    def create_genesis_block():
        # Sabit değerler: her düğüm aynı genesis bloğuyla başlasın (Aşama 4'te önemli).
        # Genesis kazılmaz; geçerliliği sabit olmasından gelir.
        return Block(index=0, transactions=[], previous_hash="0" * 64, timestamp=0)

    @property
    def last_block(self):
        return self.chain[-1]

    def has_valid_pow(self, block):
        return block.hash.startswith("0" * self.difficulty)

    # ---------- İşlem kuralları ----------

    @staticmethod
    def _apply_transactions(block, balances, seen_tx_ids):
        """Bloğun işlemlerini sırayla uygular. Kural ihlali varsa False döner.
        balances ve seen_tx_ids yerinde güncellenir (çağıran kopya vermeli)."""
        try:
            txs = [Transaction.from_dict(d) for d in block.transactions]
        except (KeyError, TypeError):
            return False  # bozuk biçimli işlem

        # İlk işlem tam olarak bir coinbase olmalı, başka coinbase olmamalı
        if not txs or not txs[0].is_coinbase:
            return False
        if any(tx.is_coinbase for tx in txs[1:]):
            return False

        for tx in txs:
            if not tx.is_valid():  # biçim + imza
                return False
            if not tx.is_coinbase:
                if tx.tx_id in seen_tx_ids:  # aynı işlem ikinci kez (replay)
                    return False
                if balances.get(tx.sender, 0) < tx.amount:  # yetersiz bakiye
                    return False
                balances[tx.sender] -= tx.amount
                seen_tx_ids.add(tx.tx_id)
            balances[tx.recipient] = balances.get(tx.recipient, 0) + tx.amount
        return True

    def _scan_chain(self):
        """Zinciri baştan tarayıp (bakiyeler, görülmüş işlem id'leri) döndürür."""
        balances, seen = {}, set()
        for block in self.chain[1:]:
            self._apply_transactions(block, balances, seen)
        return balances, seen

    def get_balance(self, address):
        return self._scan_chain()[0].get(address, 0)

    # ---------- Blok kuralları ----------

    def _is_valid_next_block(self, block, previous):
        # 1) Blok içeriği değişmiş mi? (saklanan hash yeniden hesaplananla aynı olmalı)
        if block.hash != block.compute_hash():
            return False
        # 2) Proof of Work şartını sağlıyor mu?
        if not self.has_valid_pow(block):
            return False
        # 3) Bir öncekine doğru bağlanmış mı?
        if block.previous_hash != previous.hash:
            return False
        # 4) Index sırası doğru mu?
        if block.index != previous.index + 1:
            return False
        return True

    def add_block(self, block):
        """Bloğu sadece geçerliyse ekler. Eklendiyse True, reddedildiyse False döner."""
        if not self._is_valid_next_block(block, self.last_block):
            return False
        balances, seen = self._scan_chain()
        if not self._apply_transactions(block, balances, seen):
            return False
        self.chain.append(block)
        # Bloğa giren işlemleri bekleme listesinden çıkar
        included = {Transaction.from_dict(d).tx_id for d in block.transactions}
        self.pending_transactions = [t for t in self.pending_transactions if t.tx_id not in included]
        return True

    def is_valid(self):
        # Genesis bloğu beklenenle aynı mı?
        if self.chain[0].hash != self.create_genesis_block().hash:
            return False
        balances, seen = {}, set()
        for i in range(1, len(self.chain)):
            if not self._is_valid_next_block(self.chain[i], self.chain[i - 1]):
                return False
            if not self._apply_transactions(self.chain[i], balances, seen):
                return False
        return True

    # ---------- Konsensüs ----------

    def to_list(self):
        return [b.to_dict() for b in self.chain]

    def replace_chain(self, chain_dicts):
        """En uzun geçerli zincir kuralı: gelen zincir daha uzun VE geçerliyse onu benimse."""
        if len(chain_dicts) <= len(self.chain):
            return False
        try:
            candidate = Blockchain(self.difficulty)
            candidate.chain = [Block.from_dict(d) for d in chain_dicts]
            if not candidate.is_valid():
                return False
        except Exception:
            return False  # peer'dan gelen bozuk veri: reddet, çökme
        old_pending = self.pending_transactions
        self.chain = candidate.chain
        self.pending_transactions = []
        # Bekleyen işlemleri yeni zincire göre tekrar doğrula
        # (zincire girmiş ya da artık bakiyesi yetmeyen işlemler düşer)
        for tx in old_pending:
            self.add_transaction(tx)
        return True

    # ---------- Bekleyen işlemler ----------

    def add_transaction(self, tx):
        """İmzalı işlemi bekleme listesine ekler. Kabul edildiyse True döner."""
        if tx.is_coinbase or not tx.is_valid():
            return False
        balances, seen = self._scan_chain()
        if tx.tx_id in seen or any(t.tx_id == tx.tx_id for t in self.pending_transactions):
            return False
        # Bekleyen giden işlemler de bakiyeden düşülür; yoksa aynı 50 coin
        # bloğa girmeden önce iki farklı kişiye gönderilebilirdi.
        pending_out = sum(t.amount for t in self.pending_transactions if t.sender == tx.sender)
        if balances.get(tx.sender, 0) - pending_out < tx.amount:
            return False
        self.pending_transactions.append(tx)
        return True
