import hashlib
import json
import time

from wallet import address_from_public_key, verify_signature

COINBASE = "COINBASE"
MINING_REWARD = 50
MAX_MESSAGE_LENGTH = 256  # zincir herkese açık ve kalıcı: küçük tut


class Transaction:
    def __init__(self, sender, recipient, amount, timestamp=None, public_key=None, signature=None, message=""):
        self.sender = sender  # adres (coinbase için "COINBASE")
        self.recipient = recipient
        self.amount = amount
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.public_key = public_key  # gönderenin açık anahtarı (imzayı doğrulamak için)
        self.signature = signature
        self.message = message  # isteğe bağlı, herkese açık, imzaya dahil

    @classmethod
    def coinbase(cls, miner_address):
        return cls(COINBASE, miner_address, MINING_REWARD)

    @property
    def is_coinbase(self):
        return self.sender == COINBASE

    def _payload(self):
        # İmzalanan içerik: imzanın kendisi hariç her şey
        return {
            "sender": self.sender,
            "recipient": self.recipient,
            "amount": self.amount,
            "timestamp": self.timestamp,
            "public_key": self.public_key,
            "message": self.message,  # imzaya dahil: yolda değiştirilemez
        }

    @property
    def tx_id(self):
        return hashlib.sha256(json.dumps(self._payload(), sort_keys=True).encode()).hexdigest()

    def sign(self, wallet):
        if wallet.address != self.sender:
            raise ValueError("Sadece kendi adresinden işlem imzalayabilirsin")
        self.public_key = wallet.public_key_hex
        self.signature = wallet.sign(self.tx_id)

    def is_valid(self):
        """Bakiyeden bağımsız kontroller: biçim ve imza. (Bakiye kontrolü zincirde yapılır.)"""
        if not isinstance(self.message, str) or len(self.message) > MAX_MESSAGE_LENGTH:
            return False
        if not isinstance(self.amount, int) or isinstance(self.amount, bool) or self.amount < 0:
            return False
        # Miktar 0 ancak bir mesaj taşıyorsa anlamlı (sadece mesaj gönderme)
        if self.amount == 0 and not self.message:
            return False
        if self.is_coinbase:
            # Coinbase imzasızdır; geçerliliği bloktaki konumundan ve miktarından gelir
            return self.amount == MINING_REWARD and self.signature is None
        if not self.public_key or not self.signature:
            return False
        # Açık anahtar gerçekten gönderen adrese mi ait?
        try:
            if address_from_public_key(self.public_key) != self.sender:
                return False
        except ValueError:
            return False
        return verify_signature(self.public_key, self.tx_id, self.signature)

    def to_dict(self):
        return {**self._payload(), "signature": self.signature}

    @classmethod
    def from_dict(cls, d):
        return cls(
            sender=d["sender"],
            recipient=d["recipient"],
            amount=d["amount"],
            timestamp=d["timestamp"],
            public_key=d.get("public_key"),
            signature=d.get("signature"),
            message=d.get("message", ""),
        )
