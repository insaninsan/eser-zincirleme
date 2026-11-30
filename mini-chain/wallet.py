import hashlib

from ecdsa import BadSignatureError, SECP256k1, SigningKey, VerifyingKey


def address_from_public_key(public_key_hex):
    # Adres = açık anahtarın SHA-256'sının ilk 40 hex karakteri (kısa ve sabit uzunlukta)
    return hashlib.sha256(bytes.fromhex(public_key_hex)).hexdigest()[:40]


def verify_signature(public_key_hex, message, signature_hex):
    try:
        vk = VerifyingKey.from_string(bytes.fromhex(public_key_hex), curve=SECP256k1)
        return vk.verify(bytes.fromhex(signature_hex), message.encode(), hashfunc=hashlib.sha256)
    except (BadSignatureError, ValueError):
        # ValueError: bozuk hex / geçersiz anahtar formatı
        return False


class Wallet:
    def __init__(self):
        self._private_key = SigningKey.generate(curve=SECP256k1)  # sadece cüzdanda kalır
        self.public_key_hex = self._private_key.get_verifying_key().to_string().hex()
        self.address = address_from_public_key(self.public_key_hex)

    def sign(self, message):
        return self._private_key.sign(message.encode(), hashfunc=hashlib.sha256).hex()
