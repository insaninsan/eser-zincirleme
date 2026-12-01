import hashlib
import json
import time


class Block:
    def __init__(self, index, transactions, previous_hash, timestamp=None, nonce=0):
        self.index = index
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.transactions = transactions  # şimdilik herhangi bir JSON'a çevrilebilir liste
        self.previous_hash = previous_hash
        self.nonce = nonce  # Aşama 2'de (PoW) kullanılacak
        self.hash = self.compute_hash()

    def content_json(self):
        """Hash'i alınan metnin kendisi. Hash'e "hash" alanı dahil edilmez; sadece içerik.
        sort_keys=True: aynı veri her zaman aynı metne -> aynı hash'e dönüşsün.
        (Taşınabilir kanıt bu metni olduğu gibi taşır: kanit.py)"""
        content = {
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }
        return json.dumps(content, sort_keys=True)

    def compute_hash(self):
        return hashlib.sha256(self.content_json().encode()).hexdigest()

    def to_dict(self):
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, d):
        block = cls(d["index"], d["transactions"], d["previous_hash"], d["timestamp"], d["nonce"])
        # Gelen hash'i yeniden hesaplamıyoruz, olduğu gibi alıyoruz:
        # sahte bir hash varsa doğrulama (hash == compute_hash) yakalasın.
        block.hash = d["hash"]
        return block

    def __repr__(self):
        return f"Block(index={self.index}, hash={self.hash[:12]}..., prev={self.previous_hash[:12]}...)"
