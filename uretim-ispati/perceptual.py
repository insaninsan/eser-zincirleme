"""Algısal hash (pHash): görüntünün görünüşünden 64 bitlik parmak izi.

SHA-256 tek bayt değişince tamamen değişir; pHash ise JPEG sıkıştırma ve yeniden
boyutlandırmada sadece birkaç bit değişir. İki pHash'in farkı = farklı bit sayısı (Hamming).
"""
import io

import imagehash
from PIL import Image, ImageOps, UnidentifiedImageError

PHASH_BITS = 64
MAX_DISTANCE = 10  # bu kadar ya da daha az farklı bit -> "algısal eşleşme"


def phash_hex(data: bytes) -> str:
    """Görüntü baytlarından pHash (16 hex karakter). Görüntü değilse ValueError."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            return str(imagehash.phash(image))
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"görüntü okunamadı: {e}") from e


def _describe(mirror, rotation):
    """Sorgu görüntüsüne uygulanan dönüşümden, KOPYAYA ne yapıldığını anlatan metin.
    PIL'de rotate(r) saat yönünün tersine döndürür; kopya bunun tersiyle döndürülmüş demektir."""
    # Sorgu: (önce ayna, sonra) rotate(r) uygulanınca aslı çıkıyorsa
    # kopya = aslı (360 - r)° döndürülmüş (ve sonra aynalanmış)
    turned = f"{(360 - rotation) % 360}° döndürülmüş" if rotation else ""
    if mirror:
        return f"{turned} ve aynalanmış" if turned else "aynalanmış"
    return turned  # dönüşüm yoksa boş


def phash_variants(data: bytes):
    """Görüntünün 8 yönlü (4 dönüş x ayna) pHash'leri: [(açıklama, hex), ...].
    İlk eleman görüntünün kendisi. Döndürülmüş/aynalanmış bir kopyayı bulmak için,
    doğrulamada bu 8 hash'in her biri mühürdeki pHash ile karşılaştırılır."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            variants = []
            for mirror in (False, True):
                base = ImageOps.mirror(image) if mirror else image
                for rotation in (0, 90, 180, 270):
                    turned = base.rotate(rotation, expand=True) if rotation else base
                    variants.append((_describe(mirror, rotation), str(imagehash.phash(turned))))
            return variants
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"görüntü okunamadı: {e}") from e


def hamming(a: str, b: str) -> int:
    """İki hex pHash arasındaki farklı bit sayısı."""
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def similarity(distance: int) -> float:
    """0..1 arası benzerlik (1 = aynı pHash)."""
    return 1 - distance / PHASH_BITS
