"""Üretim ispatı kayıtları: step (eserin ara hâli) ve seal (bitmiş eser).

Zincirdeki tek kayıt türleri bunlar (ara projedeki para transferi, coinbase ve mesaj
sadeleştirmede kaldırıldı). Bu dosyadaki kontroller DURUMSUZ: biçim + imza. Zincire bağlı
kurallar (sıra, aynı üretici, mühürden sonra adım yok) blockchain.py'deki
_apply_step / _apply_seal'da.
"""
import hashlib
import json
import re

from embedding import is_valid_encoding
from wallet import verify_signature

MAX_WORK_ID_LENGTH = 64
MAX_TOOL_LENGTH = 32
MAX_PHASH_LENGTH = 64
MAX_EMBEDDING_LENGTH = 700  # 512 bayt base64 = 684 karakter
_HEX64 = re.compile(r"^[0-9a-f]{64}$")     # SHA-256 hex
_PUBKEY = re.compile(r"^[0-9a-f]{128}$")   # secp256k1 açık anahtarı (x||y)
_HEXANY = re.compile(r"^[0-9a-f]*$")       # boş ya da hex (pHash)


def sha256_hex(data: bytes) -> str:
    """Bir dosyanın / görüntünün parmak izi. Zincire dosya değil sadece bu girer."""
    return hashlib.sha256(data).hexdigest()


def _is_hex64(v):
    return isinstance(v, str) and bool(_HEX64.match(v))


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_positive_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


def _is_short_str(v, max_len, allow_empty=False):
    return isinstance(v, str) and len(v) <= max_len and (allow_empty or len(v) > 0)


class _SignedRecord:
    """Step ve Seal'in ortak iskeleti: alanlar, tx_id, imza, sözlüğe çevirme."""

    TYPE = None
    FIELDS = ()  # imzalanan alanlar (type ve creator_pubkey hariç)
    DEFAULTS = {}  # verilmezse varsayılan değeri olan alanlar (yine de imzaya dahil)

    def __init__(self, creator_pubkey=None, signature=None, **fields):
        missing = set(self.FIELDS) - set(fields) - set(self.DEFAULTS)
        if missing:
            raise TypeError(f"{self.TYPE} için eksik alan: {sorted(missing)}")
        for name in self.FIELDS:
            setattr(self, name, fields.get(name, self.DEFAULTS.get(name)))
        self.creator_pubkey = creator_pubkey
        self.signature = signature

    def _payload(self):
        # İmzalanan içerik: imza hariç her şey. type da içeride:
        # bir step'in imzası seal olarak yeniden kullanılamasın.
        payload = {name: getattr(self, name) for name in self.FIELDS}
        payload["type"] = self.TYPE
        payload["creator_pubkey"] = self.creator_pubkey
        return payload

    @property
    def tx_id(self):
        # Kaydın kimliği: imza hariç alanların sıralı JSON'unun SHA-256'sı
        return hashlib.sha256(json.dumps(self._payload(), sort_keys=True).encode()).hexdigest()

    def sign(self, wallet):
        self.creator_pubkey = wallet.public_key_hex
        self.signature = wallet.sign(self.tx_id)
        return self

    def _has_valid_signature(self):
        if not isinstance(self.creator_pubkey, str) or not _PUBKEY.match(self.creator_pubkey):
            return False
        if not isinstance(self.signature, str):
            return False
        return verify_signature(self.creator_pubkey, self.tx_id, self.signature)

    def _fields_valid(self):
        raise NotImplementedError

    def is_valid(self):
        return self._fields_valid() and self._has_valid_signature()

    def to_dict(self):
        return {**self._payload(), "signature": self.signature}

    @classmethod
    def from_dict(cls, d):
        return cls(
            creator_pubkey=d.get("creator_pubkey"),
            signature=d.get("signature"),
            **{name: d[name] for name in cls.FIELDS if name in d or name not in cls.DEFAULTS},
        )


class Step(_SignedRecord):
    """Eserin bir ara hâli. İlk adımda prev_step_hash boş; sonrakilerde önceki adımın tx_id'si."""

    TYPE = "step"
    FIELDS = ("work_id", "step_no", "prev_step_hash", "snapshot_hash", "tool", "timestamp")

    def _fields_valid(self):
        if not _is_short_str(self.work_id, MAX_WORK_ID_LENGTH):
            return False
        if not _is_positive_int(self.step_no):
            return False
        # İlk adımın öncesi yok; diğerlerinin öncesi mutlaka olmalı
        if self.step_no == 1:
            if self.prev_step_hash != "":
                return False
        elif not _is_hex64(self.prev_step_hash):
            return False
        if not _is_hex64(self.snapshot_hash):
            return False
        if not _is_short_str(self.tool, MAX_TOOL_LENGTH, allow_empty=True):
            return False
        return _is_number(self.timestamp)


class Seal(_SignedRecord):
    """Bitmiş eser. Son adımı ve adım sayısını sabitler; bundan sonra adım eklenemez."""

    TYPE = "seal"
    FIELDS = ("work_id", "final_hash", "perceptual_hash", "embedding", "step_count",
              "first_step_at", "last_step_hash", "timestamp")
    DEFAULTS = {"embedding": ""}  # model yoksa boş; doğrulama pHash'e düşer

    def _fields_valid(self):
        if not _is_short_str(self.work_id, MAX_WORK_ID_LENGTH):
            return False
        if not _is_hex64(self.final_hash):
            return False
        # imagehash pHash'i (hex metin); hesaplanamadıysa boş olabilir
        if not _is_short_str(self.perceptual_hash, MAX_PHASH_LENGTH, allow_empty=True):
            return False
        if not _HEXANY.match(self.perceptual_hash):
            return False
        # Yapay sinir ağı gömmesi (SSCD, 512 x int8, base64); model yoksa boş
        if not isinstance(self.embedding, str) or len(self.embedding) > MAX_EMBEDDING_LENGTH:
            return False
        if self.embedding and not is_valid_encoding(self.embedding):
            return False
        if not _is_positive_int(self.step_count):
            return False
        if not _is_hex64(self.last_step_hash):
            return False
        if not (_is_number(self.first_step_at) and _is_number(self.timestamp)):
            return False
        return self.timestamp >= self.first_step_at


RECORD_TYPES = {Step.TYPE: Step, Seal.TYPE: Seal}


def tx_from_dict(d):
    """Bloktaki bir sözlüğü doğru kayıt sınıfına (Step ya da Seal) çevirir.
    Başka her şey (eski para transferi, coinbase, bilinmeyen tür) ValueError."""
    record_cls = RECORD_TYPES.get(d.get("type"))
    if record_cls is None:
        raise ValueError(f"bilinmeyen kayıt türü: {d.get('type')!r}")
    return record_cls.from_dict(d)
